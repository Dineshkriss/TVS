"""
ApacheBench (ab) adapter.

Queries the feedback controller for the allowed rate, maps it to the
`-c` (concurrency) flag, runs `ab` via Docker, and reports metrics
back to the controller.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import sys
import time

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("adapter.ab")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://target:80/"
DEFAULT_REQUESTS = 10000
DEFAULT_IMAGE = "arjunr2403/ab:latest"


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
                "tool": "ab",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)


def parse_ab_output(output: str) -> dict:
    """Extract key metrics from ab stdout."""
    metrics: dict = {"latency": 0.0, "errors": 0.0, "rps": 0.0}

    # Time per request (mean, across all concurrent requests)
    m = re.search(r"Time per request:\s+([\d.]+)\s+\[ms\].*\(mean\)", output)
    if m:
        metrics["latency"] = float(m.group(1)) / 1000.0  # ms → s

    # Failed requests
    m_failed = re.search(r"Failed requests:\s+(\d+)", output)
    m_total = re.search(r"Complete requests:\s+(\d+)", output)
    if m_failed and m_total:
        total = int(m_total.group(1))
        failed = int(m_failed.group(1))
        metrics["errors"] = failed / total if total > 0 else 0.0

    # Requests per second
    m_rps = re.search(r"Requests per second:\s+([\d.]+)", output)
    if m_rps:
        metrics["rps"] = float(m_rps.group(1))

    return metrics


def run_ab(target: str, concurrency: int, num_requests: int, image: str, use_docker: bool = True) -> str:
    """Execute ab and return its stdout."""
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            "-n", str(num_requests),
            "-c", str(concurrency),
            target,
        ]
    else:
        cmd = ["ab", "-n", str(num_requests), "-c", str(concurrency), target]

    logger.info("Running: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return result.stdout + result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description="ApacheBench adapter for feedback controller")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER, help="Controller URL")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Target URL")
    parser.add_argument("--requests", type=int, default=DEFAULT_REQUESTS, help="Requests per round")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help="Docker image")
    parser.add_argument("--rounds", type=int, default=0, help="Number of rounds (0=infinite)")
    parser.add_argument("--no-docker", action="store_true", help="Run ab directly (no Docker)")
    parser.add_argument("--interval", type=int, default=5, help="Seconds between rounds")
    args = parser.parse_args()

    round_num = 0
    while args.rounds == 0 or round_num < args.rounds:
        round_num += 1

        # 1. Query controller
        rate_info = get_allowed_rate(args.controller)
        concurrency = rate_info["allowed_rate"]
        logger.info(
            "Round %d: allowed_rate=%d  state=%s  mode=%s",
            round_num, concurrency, rate_info["state"], rate_info["mode"],
        )

        # 2. Execute ab
        try:
            output = run_ab(
                args.target, concurrency, args.requests,
                args.image, use_docker=not args.no_docker,
            )
        except subprocess.TimeoutExpired:
            logger.error("ab timed out")
            time.sleep(args.interval)
            continue

        # 3. Parse & report
        metrics = parse_ab_output(output)
        logger.info(
            "Round %d result: latency=%.4fs  errors=%.2f%%  rps=%.1f",
            round_num, metrics["latency"], metrics["errors"] * 100, metrics["rps"],
        )
        report_metrics(args.controller, concurrency, metrics["latency"], metrics["errors"])

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
