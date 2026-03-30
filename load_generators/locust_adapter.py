"""
adapters/locust_adapter.py — Locust Adapter for TVS

Locust exposes a management REST API on port 8089 by default.
This adapter polls TVS /rate and updates Locust's spawn rate in place
via POST /swarm — no need to restart the Locust process.

Usage:
    # With venv active, in TVS directory:
    python adapters/locust_adapter.py [--dry-run]

    --dry-run   Print what would be sent without actually contacting Locust

Requirements:
    - Locust running: locust -f locustfile.py --master --headless
    - TVS API running: python main.py
"""

import argparse
import logging
import time
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [LOCUST-ADAPTER] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

TVS_API     = "http://localhost:8000"
LOCUST_API  = "http://localhost:8089"
POLL_EVERY  = 5   # seconds between TVS rate checks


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


def set_locust_rate(spawn_rate: int, user_count: int, dry_run: bool):
    """Update Locust spawn rate via its REST API."""
    payload = {"spawn_rate": spawn_rate, "user_count": user_count}
    if dry_run:
        logger.info("[DRY-RUN] Would POST to Locust /swarm: %s", payload)
        return

    try:
        resp = requests.post(f"{LOCUST_API}/swarm", data=payload, timeout=5)
        resp.raise_for_status()
        logger.info(
            "Locust updated → spawn_rate=%d  user_count=%d", spawn_rate, user_count
        )
    except Exception as exc:
        logger.error("Failed to update Locust: %s", exc)


def run(dry_run: bool):
    logger.info("Locust adapter started — polling TVS every %ds", POLL_EVERY)
    last_rate = None

    while True:
        rate, state = get_tvs_rate()
        if rate is None:
            logger.warning("TVS unreachable — skipping this cycle")
            time.sleep(POLL_EVERY)
            continue

        # Only update Locust if rate changed (avoid unnecessary API chatter)
        if rate != last_rate:
            spawn_rate = max(1, int(rate))
            user_count = max(1, int(rate))  # 1 user ≈ 1 RPS in simplest case
            logger.info(
                "Rate changed: %.0f → %.0f RPS  (state=%s)",
                last_rate or 0, rate, state,
            )
            set_locust_rate(spawn_rate, user_count, dry_run)
            last_rate = rate
        else:
            logger.debug("Rate unchanged at %.0f RPS (state=%s)", rate, state)

        if state == "AT_THRESHOLD":
            logger.info("[THRESHOLD HIT] Locust rate frozen at %.0f RPS", rate)

        time.sleep(POLL_EVERY)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TVS Locust Adapter")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print actions without actually calling Locust API",
    )
    args = parser.parse_args()
    run(dry_run=args.dry_run)
