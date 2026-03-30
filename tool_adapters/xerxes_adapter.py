"""
XERXES adapter.

Queries the feedback controller for the allowed rate (concurrency), runs `xerxes`
via Docker, and reports metrics back to the controller.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time
import urllib.parse

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("adapter.xerxes")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://target:80/"
DEFAULT_IMAGE = "arjunr2403/xerxes:latest"


def get_allowed_rate(controller_url: str) -> dict:
    """Query the controller for current rate and state."""
    try:
        resp = requests.get(f"{controller_url}/rate", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        logger.warning("Controller unreachable: %s", exc)
        return {"allowed_rate": 1, "state": "unknown", "mode": "auto"}


def report_metrics(controller_url: str, rate: int, latency: float, errors: float) -> None:
    """Report telemetry back to the controller."""
    try:
        requests.post(
            f"{controller_url}/report",
            json={
                "tool": "xerxes",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)


def run_xerxes(target: str, concurrency: int, image: str, duration: int = 5, use_docker: bool = True) -> tuple[str, float]:
    """Execute xerxes and return its output and elapsed time."""
    parsed = urllib.parse.urlparse(target)
    hostname = parsed.hostname if parsed.hostname else target.replace("http://", "").replace("https://", "").split("/")[0]
    port = str(parsed.port) if parsed.port else "80"

    # XERXES expects: ./xerxes www.target.com 80
    
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            hostname, port
        ]
    else:
        cmd = ["./attack-tool-dockers/xerxes/XERXES/xerxes", hostname, port]

    logger.info("Running: %s", " ".join(cmd))
    
    # xerxes runs forever typically, so we use timeout to control the round duration
    start_time = time.time()
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration)
        output = result.stdout + result.stderr
    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout.decode() if exc.stdout else "") + (exc.stderr.decode() if exc.stderr else "")

    elapsed = time.time() - start_time
    
    return output, elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description="XERXES adapter for feedback controller")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER, help="Controller URL")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Target URL")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help="Docker image")
    parser.add_argument("--rounds", type=int, default=0, help="Number of rounds (0=infinite)")
    parser.add_argument("--no-docker", action="store_true", help="Run tool directly (no Docker)")
    parser.add_argument("--interval", type=int, default=5, help="Seconds between rounds")
    args = parser.parse_args()

    round_num = 0
    while args.rounds == 0 or round_num < args.rounds:
        round_num += 1

        rate_info = get_allowed_rate(args.controller)
        concurrency = rate_info["allowed_rate"]
        
        if concurrency <= 0:
            logger.warning("Controller halted attacks (rate=0). Sleeping...")
            time.sleep(args.interval)
            continue
            
        logger.info(
            "Round %d: allowed_rate=%d  state=%s  mode=%s",
            round_num, concurrency, rate_info["state"], rate_info["mode"],
        )

        # XERXES doesn't take a concurrency parameter natively. We simulate lower output 
        # by potentially pausing or just running it normally for a cycle.
        output, elapsed = run_xerxes(
            args.target, concurrency,
            args.image, duration=args.interval, use_docker=not args.no_docker,
        )

        errors = 0.0 if "error" not in output.lower() else 1.0
        est_latency = elapsed / max(1, concurrency)

        logger.info(
            "Round %d result: est_latency=%.4fs  errors=%.2f%%",
            round_num, est_latency, errors * 100,
        )
        report_metrics(args.controller, concurrency, est_latency, errors)

        time.sleep(1) # Interval already handled by subprocess timeout


if __name__ == "__main__":
    main()
