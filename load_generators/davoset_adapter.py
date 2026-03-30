"""
adapters/davoset_adapter.py — DAVOSET Adapter for TVS

DAVOSET (DDoS Attacks via Other Sites Execution Tool) utilizes abuse of 
other sites' XML entities, SSRF, or open proxies to conduct attacks.
It runs as a perl script.
"""

import argparse
import logging
import subprocess
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [DAVOSET-ADAPTER] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

TVS_API = "http://localhost:8000"
POLL_BETWEEN = 5

def get_tvs_rate() -> tuple[float, str]:
    try:
        resp = requests.get(f"{TVS_API}/rate", timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return float(data["allowed_rate"]), data["state"]
    except Exception as exc:
        logger.error("Cannot reach TVS API: %s", exc)
        return None, "UNKNOWN"

def run_davoset(rate: float, target: str, list_file: str, dry_run: bool):
    """
    DAVOSET doesn't easily rate limit, so we control duration of the onslaught
    much like Xerxes.
    Usage example: perl davoset.pl -u {target} -l {list_file}
    """
    
    max_rate = 200.0
    duty_cycle = min(rate / max_rate, 1.0)
    run_duration = max(duty_cycle * POLL_BETWEEN, 0.5)
    
    cmd = [
        "timeout", str(run_duration), "perl", "davoset.pl", 
        "-u", target, 
        "-l", list_file
    ]
    
    if dry_run:
        logger.info("[DRY-RUN] Would run: %s (Duty Cycle: %.0f%%)", " ".join(cmd), duty_cycle * 100)
        time.sleep(POLL_BETWEEN)
        return

    logger.info("Running DAVOSET burst against %s via list %s (Allowed TVS Rate: %.1f)", target, list_file, rate)
    
    try:
        subprocess.run(cmd, capture_output=True, text=True)
        # Sleep the remainder
        sleep_duration = POLL_BETWEEN - run_duration
        if sleep_duration > 0:
            time.sleep(sleep_duration)
            
    except FileNotFoundError:
        logger.error("davoset.pl or perl not found in PATH/current dir.")
        time.sleep(POLL_BETWEEN)


def run(target: str, list_file: str, dry_run: bool):
    logger.info("DAVOSET adapter started.")
    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            time.sleep(POLL_BETWEEN)
            continue

        if state == "AT_THRESHOLD" or state == "MITIGATING":
             logger.info("[THRESHOLD HIT] DAVOSET intensity reduced (rate limit %.0f)", rate)
        
        if rate < 1.0:
            logger.info("Rate critically low natively freezing tool.")
            time.sleep(POLL_BETWEEN)
            continue
            
        run_davoset(rate, target, list_file, dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS DAVOSET Adapter")
    parser.add_argument("--target", required=True, help="Target URL (e.g., http://target.com)")
    parser.add_argument("--list", required=True, help="File containing zombie URLs/services")
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    args = parser.parse_args()
    
    run(target=args.target, list_file=args.list, dry_run=args.dry_run)
