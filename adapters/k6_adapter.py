"""
adapters/k6_adapter.py — k6 Adapter for TVS

k6 does not expose a live REST API for rate control.
Strategy: run k6 as a subprocess, watch TVS for rate changes,
and restart k6 with an updated --env RATE=<n> when the rate
changes by more than a configurable threshold.

k6 script (your_script.js) should read the env var:
    const rate = __ENV.RATE ? parseInt(__ENV.RATE) : 10;

Usage:
    python adapters/k6_adapter.py --script your_script.js [--target http://target] [--dry-run]
"""

import argparse
import logging
import subprocess
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [K6-ADAPTER] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

TVS_API       = "http://localhost:8000"
POLL_EVERY    = 5          # seconds between TVS rate checks
RATE_CHANGE_THRESHOLD = 10  # Only restart k6 if rate changed by more than this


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


def start_k6(script: str, rate: int, target: str, dry_run: bool):
    """Launch k6 subprocess with the given rate."""
    cmd = [
        "k6", "run",
        "--env", f"RATE={rate}",
        "--env", f"TARGET={target}",
        script,
    ]
    if dry_run:
        logger.info("[DRY-RUN] Would run: %s", " ".join(cmd))
        return None

    logger.info("Launching k6 → rate=%d RPS | cmd: %s", rate, " ".join(cmd))
    proc = subprocess.Popen(cmd)
    return proc


def run(script: str, target: str, dry_run: bool):
    logger.info("k6 adapter started — polling TVS every %ds", POLL_EVERY)
    current_proc = None
    last_rate    = None

    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            logger.warning("TVS unreachable — keeping current k6 rate")
            time.sleep(POLL_EVERY)
            continue

        rate_int = max(1, int(rate))

        should_restart = (
            last_rate is None
            or abs(rate_int - (last_rate or 0)) >= RATE_CHANGE_THRESHOLD
        )

        if should_restart:
            # Kill existing k6 process
            if current_proc and not dry_run:
                logger.info("Stopping previous k6 process (pid=%d)", current_proc.pid)
                current_proc.terminate()
                current_proc.wait()

            current_proc = start_k6(script, rate_int, target, dry_run)
            last_rate = rate_int

        if state == "AT_THRESHOLD":
            logger.info("[THRESHOLD HIT] k6 rate frozen at %d RPS", rate_int)
        else:
            logger.debug("k6 running at %d RPS (state=%s)", rate_int, state)

        time.sleep(POLL_EVERY)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS k6 Adapter")
    parser.add_argument("--script",  default="k6_script.js", help="Path to k6 script")
    parser.add_argument("--target",  default="http://localhost:80", help="Target URL")
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    args = parser.parse_args()
    run(script=args.script, target=args.target, dry_run=args.dry_run)
