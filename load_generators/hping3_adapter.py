"""
adapters/hping3_adapter.py — hping3 Adapter for TVS

hping3 is a command-line oriented TCP/IP packet assembler/analyzer.
We control hping3 by passing the `--interval` parameter or `-i uX` (microsecond interval).
By querying TVS, we map an allowed rate (packets per second) to an interval.
"""

import argparse
import logging
import subprocess
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [HPING3-ADAPTER] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

TVS_API = "http://localhost:8000"
POLL_BETWEEN = 5
HPING3_DURATION = "10s" # Note: hping3 runs endlessly by default, so we limit with `timeout`


def get_tvs_rate() -> tuple[float, str]:
    try:
        resp = requests.get(f"{TVS_API}/rate", timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return float(data["allowed_rate"]), data["state"]
    except Exception as exc:
        logger.error("Cannot reach TVS API: %s", exc)
        return None, "UNKNOWN"

def rate_to_interval(rate: float) -> int:
    """
    Convert packets per second to microsecond interval.
    If rate is 100 pps, interval is 1,000,000 / 100 = 10,000 microseconds (u10000)
    """
    if rate <= 0:
        return 1000000 # 1 packet per second minimum
    return int(1000000 / rate)

def run_hping3(rate: float, target: str, port: int, dry_run: bool):
    us_interval = rate_to_interval(rate)
    
    # We use `timeout` to run hping3 for a few seconds before fetching new rates
    cmd = [
        "timeout", "5", "hping3", 
        "-S", "-p", str(port), 
        f"-i", f"u{us_interval}", 
        target
    ]
    
    if dry_run:
        logger.info("[DRY-RUN] Would run: %s", " ".join(cmd))
        return

    logger.info("Running hping3 (%.1f PPS) → interval u%d on %s:%d", rate, us_interval, target, port)
    
    try:
        # We don't necessarily capture output because hping3 outputs a lot to stderr
        subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        logger.error("hping3 not found. Or timeout command not found.")


def run(target: str, port: int, dry_run: bool):
    logger.info("hping3 adapter started")
    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            time.sleep(POLL_BETWEEN)
            continue

        if state == "AT_THRESHOLD" or state == "MITIGATING":
            logger.info("[THRESHOLD HIT] hping3 frozen at %.0f PPS", rate)
        
        run_hping3(rate, target, port, dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS hping3 Adapter")
    parser.add_argument("--target", required=True, help="Target IP or Domain")
    parser.add_argument("--port", type=int, default=80, help="Target Port")
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    args = parser.parse_args()
    
    # Strip http:// if provided by accident
    target_clean = args.target.replace("http://", "").replace("https://", "").split("/")[0]
    run(target=target_clean, port=args.port, dry_run=args.dry_run)
