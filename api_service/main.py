"""
Feedback Controller – main entry point.

Starts the FastAPI server and runs the background control loop:
  1. Collect metrics from Prometheus
  2. Run threshold detection
  3. Adjust rate via AIMD governor
  4. Update shared controller state
"""

from __future__ import annotations

import asyncio
import logging
import sys

import uvicorn

from api_service.app import app, controller_state
from api_service.config import API_HOST, API_PORT, POLL_INTERVAL
from metrics_collector.collector import Metrics, collect
from rate_governor.governor import RateGovernor
from threshold_evaluator.threshold import ThresholdEngine

# ── Logging ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("controller")


# ── Background control loop ──────────────────────────────────────────

async def control_loop(
    engine: ThresholdEngine,
    governor: RateGovernor,
) -> None:
    """Runs forever, polling Prometheus and adjusting rate."""

    logger.info(
        "Control loop started  (mode=%s, poll=%ds, prometheus=%s)",
        engine.mode,
        POLL_INTERVAL,
        "configured",
    )

    while True:
        try:
            # 1. Skip adjustment in manual-override mode
            if controller_state.mode == "manual":
                await asyncio.sleep(POLL_INTERVAL)
                continue

            # 2. Collect metrics
            metrics: Metrics | None = collect()

            if metrics is None:
                logger.warning("Prometheus unreachable – keeping current rate")
                await asyncio.sleep(POLL_INTERVAL)
                continue

            controller_state.latest_metrics = metrics.as_dict()

            # 3. Threshold detection
            result = engine.detect(metrics)

            if engine.is_calibrating():
                controller_state.state = "calibrating"
                logger.info("Calibrating baseline… (%d/%d samples)",
                            len(engine._calibration_samples),
                            engine._calibration_samples.__class__.__len__
                            if hasattr(engine._calibration_samples, '__len__') else '?')
                await asyncio.sleep(POLL_INTERVAL)
                continue

            # 4. Rate adjustment
            new_rate = governor.adjust(result.degraded, result.severity)
            controller_state.allowed_rate = governor.allowed_rate

            # 5. Update state label
            if result.severity == "severe":
                controller_state.state = "threshold_reached"
            elif result.degraded:
                controller_state.state = "threshold_reached"
            elif governor._frozen:
                controller_state.state = "recovery"
            else:
                controller_state.state = "normal"

            logger.info(
                "cycle  rate=%d  state=%s  degraded=%s  severity=%s  p95=%.4f  cpu=%.1f%%",
                controller_state.allowed_rate,
                controller_state.state,
                result.degraded,
                result.severity,
                metrics.latency_p95,
                metrics.cpu_usage,
            )

            if result.degraded:
                for reason in result.details.get("reasons", []):
                    logger.warning("  ⚠ %s", reason)

        except Exception:
            logger.exception("Unhandled error in control loop")

        await asyncio.sleep(POLL_INTERVAL)


# ── Startup hook ─────────────────────────────────────────────────────

@app.on_event("startup")
async def on_startup() -> None:
    import os
    mode = os.getenv("THRESHOLD_MODE", "static")
    engine = ThresholdEngine(mode=mode)
    governor = RateGovernor()
    controller_state.allowed_rate = governor.allowed_rate
    logger.info("Controller starting  (threshold_mode=%s)", mode)
    asyncio.create_task(control_loop(engine, governor))


# ── CLI entry point ──────────────────────────────────────────────────

def main() -> None:
    uvicorn.run(
        "controller.main:app",
        host=API_HOST,
        port=API_PORT,
        log_level="info",
    )


if __name__ == "__main__":
    main()
