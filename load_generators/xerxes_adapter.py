"""
adapters/xerxes_adapter.py — Xerxes Adapter for TVS

Xerxes is a C-based DoS tool. It takes the target and port as CLI arguments.
Because Xerxes relies fiercely on infinite loops internally without rate limiting,
the adapter uses Linux `timeout` coupled with sleeping patterns to emulate rate control.
"""

import argparse
import logging
import subprocess
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [XERXES-ADAPTER] %(message)s",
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

def run_xerxes(rate: float, target: str, port: int, dry_run: bool):
    """
    Since Xerxes blasts at maximum capacity, we control 'rate' by governing
    the execution duration vs sleep duration (Duty Cycle).
    Higher allowed TVS rate = higher duty cycle.
    """
    
    # Calculate a simple duty cycle. E.g., max rate = 200.
    # If rate is 100, we run it for 2.5s and sleep for 2.5s during our 5s poll window.
    max_rate = 200.0
    duty_cycle = min(rate / max_rate, 1.0)
    run_duration = max(duty_cycle * POLL_BETWEEN, 0.5) # Run for at least 0.5s if not completely frozen
    
    cmd = [
        "timeout", str(run_duration), "./xerxes", target, str(port)
    ]
    
    if dry_run:
        logger.info("[DRY-RUN] Would run: %s (Duty Cycle: %.0f%%)", " ".join(cmd), duty_cycle * 100)
        time.sleep(POLL_BETWEEN)
        return

    logger.info("Running xerxes burst → %s:%d for %.1fs (Allowed TVS Rate: %.1f)", target, port, run_duration, rate)
    
    try:
        subprocess.run(cmd, capture_output=True, text=True)
        # Sleep the remainder of the polling window
        sleep_duration = POLL_BETWEEN - run_duration
        if sleep_duration > 0:
            time.sleep(sleep_duration)
            
    except FileNotFoundError:
        logger.error("xerxes binary not found in current directory. Make sure it's compiled as './xerxes'.")
        time.sleep(POLL_BETWEEN)


def run(target: str, port: int, dry_run: bool):
    logger.info("Xerxes adapter started. Controlling intensity via duty cycle.")
    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            time.sleep(POLL_BETWEEN)
            continue

        if state == "AT_THRESHOLD" or state == "MITIGATING":
             logger.info("[THRESHOLD HIT] xerxes duty cycle reduced by rate limit %.0f", rate)
        
        # If rate gets crushed to near 0, just sleep to prevent attack.
        if rate < 1.0:
            logger.info("Rate critically low natively freezing tool.")
            time.sleep(POLL_BETWEEN)
            continue
            
        run_xerxes(rate, target, port, dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS Xerxes Adapter")
    parser.add_argument("--target", required=True, help="Target Domain (e.g., example.com)")
    parser.add_argument("--port", type=int, default=80, help="Target Port")
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    args = parser.parse_args()
    
    # Clean target string (Xerxes generally takes bare domains)
    target_clean = args.target.replace("http://", "").replace("https://", "").split("/")[0]
    run(target=target_clean, port=args.port, dry_run=args.dry_run)
