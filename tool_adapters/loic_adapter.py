"""
LOIC adapter.

Queries the feedback controller for the allowed rate, runs LOIC via
Docker, and reports metrics back to the controller.
"""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import time

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("adapter.loic")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_IMAGE = "loic"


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
                "tool": "loic",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)


def run_loic(image: str) -> str:
    """Execute LOIC via Docker and return its stdout."""
    display = os.environ.get("DISPLAY", ":0")
    cmd = [
        "docker", "run", "--rm",
        "-e", f"DISPLAY={display}",
        "-v", "/tmp/.X11-unix:/tmp/.X11-unix",
        image,
    ]

    logger.info("Running: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return result.stdout + result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description="LOIC adapter for feedback controller")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER, help="Controller URL")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help="Docker image")
    parser.add_argument("--rounds", type=int, default=0, help="Number of rounds (0=infinite)")
    parser.add_argument("--interval", type=int, default=5, help="Seconds between rounds")
    args = parser.parse_args()

    round_num = 0
    while args.rounds == 0 or round_num < args.rounds:
        round_num += 1

        # 1. Query controller
        rate_info = get_allowed_rate(args.controller)
        rate = rate_info["allowed_rate"]
        state = rate_info.get("state", "unknown")
        mode = rate_info.get("mode", "auto")
        logger.info(
            "Round %d: allowed_rate=%d  state=%s  mode=%s",
            round_num, rate, state, mode,
        )

        # If threshold reached → freeze
        if state == "threshold_reached":
            logger.warning("Threshold reached – pausing this round")
            time.sleep(args.interval)
            continue

        # 2. Execute LOIC
        try:
            output = run_loic(args.image)
        except subprocess.TimeoutExpired:
            logger.error("LOIC timed out")
            time.sleep(args.interval)
            continue

        # 3. Report back
        report_metrics(args.controller, rate, 0.0, 0.0)

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
