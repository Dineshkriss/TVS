"""
main.py — TVS Entry Point

Wires all components together and starts the system:

  1. Loads config.yaml
  2. Initialises MetricsCollector, ThresholdEvaluator, RateGovernor
  3. Injects governor + evaluator into api.py (so endpoints are live)
  4. Starts the control loop in a background thread
  5. Starts the FastAPI server (blocking — runs until Ctrl+C)

Control loop cycle (every poll_interval seconds):
    collect metrics → evaluate thresholds → apply to governor → log

Usage:
    source venv/bin/activate
    python main.py
    # Then open http://localhost:8000/docs to explore the API
"""

import logging
import threading
import time

import uvicorn
import yaml

import api as tvs_api
from metrics_collector   import MetricsCollector
from threshold_evaluator import ThresholdEvaluator
from rate_governor       import RateGovernor

# ─────────────────────────────────────────────────────────────────────────────
# Logging setup — shows timestamp + module name
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)-20s] %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")


# ─────────────────────────────────────────────────────────────────────────────
# Config loader
# ─────────────────────────────────────────────────────────────────────────────

def load_config(path: str = "config.yaml") -> dict:
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)
    logger.info("Config loaded from %s", path)
    return cfg


# ─────────────────────────────────────────────────────────────────────────────
# Control loop — runs in a background thread
# ─────────────────────────────────────────────────────────────────────────────

def control_loop(
    collector:  MetricsCollector,
    evaluator:  ThresholdEvaluator,
    governor:   RateGovernor,
    interval:   float,
):
    """
    Continuously collect metrics, evaluate thresholds, and apply the result
    to the governor.

    This is the heart of the closed-loop control system:
        Collect → Evaluate → Govern → (repeat)
    """
    logger.info("Control loop started — polling every %.1fs", interval)

    while True:
        try:
            # Step 1: Collect current metrics from Prometheus (or mock)
            metrics = collector.collect()
            logger.debug("Metrics: %s", metrics)

            # Step 2: Feed into threshold evaluator
            result = evaluator.update(metrics)

            # Step 3: Apply governor state machine
            governor.apply(result)

            # Step 4: Log current state for visibility
            snap = governor.snapshot()
            logger.info(
                "State=%-14s  AllowedRate=%6.0f RPS  %s",
                snap["state"],
                snap["allowed_rate"],
                f"| {result['reason']}" if result["breached"] else "",
            )

        except Exception as exc:
            # Never let the control loop crash — log and continue
            logger.error("Control loop error: %s", exc, exc_info=True)

        time.sleep(interval)


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    # 1. Load configuration
    config = load_config("config.yaml")

    # 2. Build components
    collector  = MetricsCollector(config)
    evaluator  = ThresholdEvaluator(config)
    governor   = RateGovernor(config)

    # 3. Inject into API module so endpoints can read governor state
    tvs_api.governor  = governor
    tvs_api.evaluator = evaluator
    tvs_api.config    = config

    # 4. Start control loop in a daemon background thread
    #    (daemon=True means it will die cleanly when main thread exits)
    poll_interval = config["prometheus"]["poll_interval_seconds"]
    loop_thread   = threading.Thread(
        target=control_loop,
        args=(collector, evaluator, governor, poll_interval),
        daemon=True,
        name="ControlLoop",
    )
    loop_thread.start()
    logger.info("Control loop thread started")

    # 5. Start FastAPI server (blocking — Ctrl+C to stop)
    api_host = config["api"]["host"]
    api_port = config["api"]["port"]
    logger.info(
        "Starting TVS API at http://%s:%d (docs: http://localhost:%d/docs)",
        api_host, api_port, api_port,
    )
    uvicorn.run(
        tvs_api.app,
        host=api_host,
        port=api_port,
        log_level="warning",   # suppress uvicorn's own verbose logs
    )


if __name__ == "__main__":
    main()
