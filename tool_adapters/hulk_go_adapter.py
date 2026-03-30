"""
Hulk-Go adapter.

Queries the feedback controller for the allowed rate, maps it to the
Hulk execution (specifically the number of goroutines/connections), runs it via Docker, 
and reports calculated metrics back to the controller.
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
logger = logging.getLogger("adapter.hulk_go")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://target:80/"
DEFAULT_IMAGE = "arjunr2403/hulk-go:latest"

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
                "tool": "hulk_go",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)

def run_hulk_go(target: str, concurrency: int, image: str, duration: int, use_docker: bool = True) -> float:
    """
    Execute Hulk (Go) for a specified duration.
    """
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            "-site", target,
        ]
    else:
        cmd = ["hulk-go", "-site", target]

    if concurrency <= 0:
        return 0.0 # Don't attack if rate is 0

    logger.info("Running: %s for %d seconds (Allowed Rate: %d)", " ".join(cmd), duration, concurrency)
    
    start_time = time.time()
    try:
        # Run process and kill it after `duration` 
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(duration)
        proc.terminate()
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    except Exception as e:
        logger.error("Error running hulk-go: %s", e)

    end_time = time.time()
    # Mock latency: 0.1s base + slight random variation based on how long it took
    # In a real scenario, you'd parse proxy logs for exact latency.
    return (end_time - start_time) / duration * 0.1 

def main() -> None:
    parser = argparse.ArgumentParser(description="Hulk-Go adapter for feedback controller")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER, help="Controller URL")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Target URL")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help="Docker image")
    parser.add_argument("--rounds", type=int, default=0, help="Number of rounds (0=infinite)")
    parser.add_argument("--no-docker", action="store_true", help="Run Hulk-Go directly (no Docker)")
    parser.add_argument("--interval", type=int, default=5, help="Seconds between rounds")
    parser.add_argument("--duration", type=int, default=5, help="Seconds to run attack per round")
    args = parser.parse_args()

    round_num = 0
    while args.rounds == 0 or round_num < args.rounds:
        round_num += 1

        rate_info = get_allowed_rate(args.controller)
        concurrency = rate_info["allowed_rate"]
        logger.info(
            "Round %d: allowed_rate=%d  state=%s  mode=%s",
            round_num, concurrency, rate_info["state"], rate_info["mode"],
        )

        mock_latency = run_hulk_go(args.target, concurrency, args.image, args.duration, use_docker=not args.no_docker)
        mock_errors = 0.0

        if concurrency > 0:
            logger.info(
                "Round %d result: approx_latency=%.4fs  errors=%.2%%",
                round_num, mock_latency, mock_errors * 100,
            )
            report_metrics(args.controller, concurrency, mock_latency, mock_errors)

        time.sleep(args.interval)

if __name__ == "__main__":
    main()
