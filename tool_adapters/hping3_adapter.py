"""
hping3 adapter.

Queries the feedback controller for the allowed rate (concurrency), runs `hping3`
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
logger = logging.getLogger("adapter.hping3")

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://target:80/"
DEFAULT_IMAGE = "arjunr2403/hping3:latest"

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
                "tool": "hping3",
                "current_rate": rate,
                "latency": latency,
                "errors": errors,
            },
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("Failed to report metrics: %s", exc)

def run_hping3(target: str, concurrency: int, image: str, duration: int = 5, use_docker: bool = True) -> tuple[str, float]:
    """Execute hping3 and return its output and elapsed time."""
    parsed = urllib.parse.urlparse(target)
    hostname = parsed.hostname if parsed.hostname else target.replace("http://", "").replace("https://", "").split("/")[0]
    port = str(parsed.port) if parsed.port else "80"
    
    # We use -S (SYN), -p (port), and -c (count based on concurrency)
    # -u means faster rate
    count = max(5, concurrency * 5)
    
    if use_docker:
        cmd = [
            "docker", "run", "--rm", "--network", "host",
            image,
            "-S", "-p", port, "-c", str(count), hostname
        ]
    else:
        cmd = ["hping3", "-S", "-p", port, "-c", str(count), hostname]

    logger.info("Running: %s", " ".join(cmd))
    
    start_time = time.time()
    result = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - start_time
    
    return result.stdout + result.stderr, elapsed

def main() -> None:
    parser = argparse.ArgumentParser(description="hping3 adapter for feedback controller")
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

        output, elapsed = run_hping3(
            args.target, concurrency,
            args.image, duration=args.interval, use_docker=not args.no_docker,
        )

        # hping3 outputs packet loss percentage nicely
        # Example: 10 packets transmitted, 10 packets received, 0% packet loss
        import re
        metrics = {"latency": 0.0, "errors": 0.0}
        
        loss_match = re.search(r"(\d+)%\s+packet\s+loss", output)
        if loss_match:
            metrics["errors"] = float(loss_match.group(1)) / 100.0
            
        rtt_match = re.search(r"round-trip min/avg/max = [\d.]+/([\d.]+)", output)
        if rtt_match:
            metrics["latency"] = float(rtt_match.group(1)) / 1000.0 # ms -> s
        else:
            # Estimate
            metrics["latency"] = elapsed / max(1, concurrency)

        logger.info(
            "Round %d result: latency=%.4fs  errors=%.2f%%",
            round_num, metrics["latency"], metrics["errors"] * 100,
        )
        report_metrics(args.controller, concurrency, metrics["latency"], metrics["errors"])

        time.sleep(args.interval)

if __name__ == "__main__":
    main()
