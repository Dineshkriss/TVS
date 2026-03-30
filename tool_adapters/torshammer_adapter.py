"""
Torshammer adapter.

Queries the feedback controller for the allowed rate, maps it to
`-r` (thread count), runs Torshammer via Docker, and reports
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
logger = logging.getLogger("adapter.torshammer")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "target"
DEFAULT_PORT = 80
DEFAULT_IMAGE = "arjunr2403/torshammer:latest"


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
                "tool": "torshammer",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)


def run_torshammer(
    target: str,
    port: int,
    threads: int,
    image: str,
    use_docker: bool = True,
    duration: int = 10,
) -> str:
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            "-t", target,
            "-p", str(port),
            "-r", str(threads),
        ]
    else:
        cmd = [
            "python", "torshammer.py",
            "-t", target,
            "-p", str(port),
            "-r", str(threads),
        ]

    logger.info("Running: %s", " ".join(cmd))
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 30)
        return result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        logger.warning("Torshammer run exceeded timeout, continuing")
        return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Torshammer adapter for feedback controller")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER)
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Target hostname/IP")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--rounds", type=int, default=0, help="0 = infinite")
    parser.add_argument("--no-docker", action="store_true")
    parser.add_argument("--interval", type=int, default=5)
    parser.add_argument("--duration", type=int, default=10, help="Seconds per run")
    args = parser.parse_args()

    round_num = 0
    while args.rounds == 0 or round_num < args.rounds:
        round_num += 1

        rate_info = get_allowed_rate(args.controller)
        threads = rate_info["allowed_rate"]
        logger.info(
            "Round %d: allowed_rate=%d  state=%s",
            round_num, threads, rate_info["state"],
        )

        output = run_torshammer(
            args.target, args.port, threads,
            args.image, use_docker=not args.no_docker,
            duration=args.duration,
        )
        logger.debug("Torshammer output: %s", output[:500])

        report_metrics(args.controller, threads, 0.0, 0.0)

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
