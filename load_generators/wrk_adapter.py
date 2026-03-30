"""
adapters/wrk_adapter.py — wrk Adapter for TVS

wrk is a single-shot CLI tool — it runs a fixed benchmark and exits.
Strategy: run wrk in a loop, check TVS rate before each iteration,
and pass the rate as -t (threads) and -c (connections).

A rough mapping from RPS to wrk parameters:
    threads    = max(1, rate // 50)
    connections = max(1, rate // 10)

This is approximate — tuning depends on your target latency.

Usage:
    python adapters/wrk_adapter.py --target http://target [--dry-run]
"""

import argparse
import logging
import subprocess
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WRK-ADAPTER] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

TVS_API          = "http://localhost:8000"
WRK_DURATION     = "10s"    # duration of each wrk run
POLL_BETWEEN     = 5        # seconds to wait between runs


def get_tvs_rate() -> tuple[float, str]:
    """Fetch allowed_rate and state from TVS Control API."""
    try:
        resp = requests.get(f"{TVS_API}/rate", timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return float(data["allowed_rate"]), data["state"]
    except Exception as exc:
        logger.error("Cannot reach TVS API: %s", exc)
        return None, "UNKNOWN"


def run_wrk(threads: int, connections: int, target: str, dry_run: bool):
    """Run a single wrk benchmark iteration."""
    cmd = [
        "wrk",
        f"-t{threads}",
        f"-c{connections}",
        f"-d{WRK_DURATION}",
        target,
    ]
    if dry_run:
        logger.info("[DRY-RUN] Would run: %s", " ".join(cmd))
        return

    logger.info(
        "Running wrk → threads=%d  connections=%d  duration=%s",
        threads, connections, WRK_DURATION,
    )
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        # Print summary line from wrk output
        for line in result.stdout.splitlines():
            if "Requests/sec" in line or "Transfer/sec" in line:
                logger.info("[wrk] %s", line.strip())
    except subprocess.TimeoutExpired:
        logger.error("wrk run timed out")
    except FileNotFoundError:
        logger.error("wrk not found — install it: sudo pacman -S wrk")


def rate_to_wrk_params(rate: float) -> tuple[int, int]:
    """
    Convert a target RPS into wrk thread/connection counts.

    Rule of thumb (adjust based on actual target performance):
      threads     = rate / 50   (each thread handles ~50 RPS)
      connections = rate / 10   (each connection handles ~10 RPS)
    """
    threads     = max(1, int(rate // 50))
    connections = max(1, int(rate // 10))
    return threads, connections


def run(target: str, dry_run: bool):
    logger.info("wrk adapter started — polling TVS before each run")

    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            logger.warning("TVS unreachable — pausing wrk")
            time.sleep(POLL_BETWEEN)
            continue

        if state == "AT_THRESHOLD":
            logger.info("[THRESHOLD HIT] wrk frozen at %.0f RPS — not escalating", rate)
        else:
            logger.info("Running wrk at %.0f RPS (state=%s)", rate, state)

        threads, connections = rate_to_wrk_params(rate)
        run_wrk(threads, connections, target, dry_run)
        time.sleep(POLL_BETWEEN)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS wrk Adapter")
    parser.add_argument("--target",  default="http://localhost:80", help="Target URL")
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    args = parser.parse_args()
    run(target=args.target, dry_run=args.dry_run)
