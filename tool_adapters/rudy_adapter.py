"""
RUDY adapter.

Queries the feedback controller for the allowed rate, maps it to
`-c` (concurrent requests), runs RUDY via Docker, and reports
metrics back to the controller.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("adapter.rudy")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://target:80/"
DEFAULT_IMAGE = "arjunr2403/rudy:latest"
DEFAULT_DURATION = "10s"


def get_allowed_rate(controller_url: str) -> dict:
    try:
        resp = requests.get(f"{controller_url}/rate", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        logger.warning("Controller unreachable: %s", exc)
        return {"allowed_rate": 1, "state": "unknown", "mode": "auto"}


def report_metrics(controller_url: str, rate: int, latency: float, errors: float) -> None:
    try:
        requests.post(
            f"{controller_url}/report",
            json={
                "tool": "rudy",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)


def run_rudy(
    target: str,
    concurrency: int,
    duration: str,
    image: str,
    use_docker: bool = True,
) -> str:
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            "run",
            "-u", target,
            "-c", str(concurrency),
            "-i", duration,
        ]
    else:
        cmd = ["rudy", "run", "-u", target, "-c", str(concurrency), "-i", duration]

    logger.info("Running: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return result.stdout + result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description="RUDY adapter for feedback controller")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER)
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--duration", default=DEFAULT_DURATION, help="Duration per round")
    parser.add_argument("--rounds", type=int, default=0, help="0 = infinite")
    parser.add_argument("--no-docker", action="store_true")
    parser.add_argument("--interval", type=int, default=5)
    args = parser.parse_args()

    round_num = 0
    while args.rounds == 0 or round_num < args.rounds:
        round_num += 1

        rate_info = get_allowed_rate(args.controller)
        concurrency = rate_info["allowed_rate"]
        logger.info(
            "Round %d: allowed_rate=%d  state=%s",
            round_num, concurrency, rate_info["state"],
        )

        try:
            output = run_rudy(
                args.target, concurrency, args.duration,
                args.image, use_docker=not args.no_docker,
            )
            logger.debug("RUDY output: %s", output[:500])
        except subprocess.TimeoutExpired:
            logger.error("RUDY timed out")

        # RUDY doesn't produce structured metrics; report the concurrency used.
        report_metrics(args.controller, concurrency, 0.0, 0.0)

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
