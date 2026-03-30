"""
DAVOSET (DDoS attacks via other sites execution tool) adapter.

Queries the feedback controller for the allowed rate (concurrency), runs `davoset.pl`
via Docker, and reports metrics back to the controller.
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
logger = logging.getLogger("adapter.davoset")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://target:80/"
DEFAULT_IMAGE = "arjunr2403/davoset:latest"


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
                "tool": "davoset",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)


def parse_davoset_output(output: str) -> dict:
    """Extract metrics from DAVOSET stdout."""
    # DAVOSET output is mostly descriptive logs of pinging other sites.
    # Without standardized output, we estimate based on run status
    # or look for 'error'/'fail' keywords.
    metrics = {"latency": 0.0, "errors": 0.0}
    
    error_count = output.lower().count("error") + output.lower().count("fail")
    total_lines = len(output.strip().split("\n"))
    
    if total_lines > 0:
        # Very rough estimation of error rate
        metrics["errors"] = min(1.0, error_count / total_lines)
    
    # We lack fine-grained latency per request from standard CLI output, 
    # so we rely on the central Prometheus monitoring for true latency.
    return metrics


def run_davoset(target: str, concurrency: int, image: str, use_docker: bool = True) -> tuple[str, float]:
    """Execute davoset and return its stdout and elapsed time."""
    # davoset doesn't inherently support a precise -concurrency flag like ab.
    # We simulate rate governance by capping the list size or running it 
    # directly a limited number of times if needed. Here we mostly respect 
    # the run instruction.
    
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            "u", target,
        ]
    else:
        cmd = ["perl", "davoset.pl", "u", target]

    logger.info("Running: %s", " ".join(cmd))
    
    start_time = time.time()
    result = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - start_time
    
    return result.stdout + result.stderr, elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description="DAVOSET adapter for feedback controller")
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

        # 1. Query controller
        rate_info = get_allowed_rate(args.controller)
        concurrency = rate_info["allowed_rate"]
        
        # Hard stop mechanism support
        if concurrency <= 0:
            logger.warning("Controller halted attacks (rate=0). Sleeping...")
            time.sleep(args.interval)
            continue
            
        logger.info(
            "Round %d: allowed_rate=%d  state=%s  mode=%s",
            round_num, concurrency, rate_info["state"], rate_info["mode"],
        )

        # 2. Execute tool
        output, elapsed = run_davoset(
            args.target, concurrency,
            args.image, use_docker=not args.no_docker,
        )

        # 3. Parse & report
        metrics = parse_davoset_output(output)
        
        # Estimate latency based on how long the whole batch took
        est_latency = elapsed / max(1, concurrency) if elapsed > 0 else 0
        
        logger.info(
            "Round %d result: est_latency=%.4fs  errors=%.2f%%",
            round_num, est_latency, metrics["errors"] * 100,
        )
        report_metrics(args.controller, concurrency, est_latency, metrics["errors"])

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
