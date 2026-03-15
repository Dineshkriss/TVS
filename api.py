"""
api.py — Control API for TVS

FastAPI server that exposes the current governor state to tool adapters.

Endpoints:
  GET  /rate      → {"allowed_rate": 240, "state": "RAMPING"}
  GET  /status    → full system snapshot (for dashboards / debugging)
  POST /override  → {"rate": 50} → manual rate lock
  DELETE /override → release manual override, return to auto mode

Why FastAPI?
  - Auto-generates interactive API docs at http://localhost:8000/docs
  - Async-native (no blocking I/O concerns)
  - Pydantic validation on POST body

The governor and evaluator instances are injected via module-level globals
set by main.py before uvicorn starts. This avoids circular imports.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(
    title="Threshold & Valve Service",
    description="Real-time flood rate governor for DDoS experiments",
    version="1.0.0",
)

# These are set by main.py before the server starts
governor  = None   # RateGovernor instance
evaluator = None   # ThresholdEvaluator instance
config    = None   # full config dict


# ─────────────────────────────────────────────────────────────────────────────
# Request / Response models
# ─────────────────────────────────────────────────────────────────────────────

class OverrideRequest(BaseModel):
    rate: float


class RateResponse(BaseModel):
    allowed_rate: float
    state: str


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/rate", response_model=RateResponse, summary="Get current allowed rate")
def get_rate():
    """
    Primary endpoint for tool adapters.

    Returns the current allowed requests-per-second and governor state.
    Adapters should poll this endpoint before each traffic burst and
    respect the returned rate.

    Example response:
        {"allowed_rate": 240, "state": "RAMPING"}
    """
    if governor is None:
        raise HTTPException(status_code=503, detail="Governor not initialised")
    return RateResponse(
        allowed_rate=governor.allowed_rate,
        state=governor.state.value,
    )


@app.get("/status", summary="Full system status snapshot")
def get_status():
    """
    Full diagnostic snapshot.

    Includes EWMA values, streak counters, thresholds, and operating mode.
    Useful for dashboards, debugging, and experiment logging.
    """
    if governor is None or evaluator is None:
        raise HTTPException(status_code=503, detail="TVS not initialised")

    snap = governor.snapshot()
    snap["ewma"] = evaluator.get_ewma_snapshot()
    snap["thresholds"] = config.get("thresholds", {}) if config else {}
    return snap


@app.post("/override", summary="Manually lock the flood rate")
def post_override(body: OverrideRequest):
    """
    Lock the allowed rate to a fixed value (manual mode).

    The governor's EWMA/state machine stops running; the adapter will
    receive only the manually set rate until DELETE /override is called.

    Body: {"rate": <float>}

    Example:
        curl -X POST http://localhost:8000/override \\
             -H "Content-Type: application/json" \\
             -d '{"rate": 50}'
    """
    if governor is None:
        raise HTTPException(status_code=503, detail="Governor not initialised")
    if body.rate < 0:
        raise HTTPException(status_code=422, detail="Rate must be >= 0")

    governor.set_manual_rate(body.rate)
    return {"message": f"Manual override set — rate locked to {body.rate} RPS"}


@app.delete("/override", summary="Release manual override (return to auto)")
def delete_override():
    """
    Release a previously set manual rate override.

    Restores automatic EWMA-driven rate control.
    """
    if governor is None:
        raise HTTPException(status_code=503, detail="Governor not initialised")
    governor.release_manual()
    return {"message": "Manual override released — auto mode resumed"}


@app.get("/health", summary="Health check")
def health():
    """Simple liveness probe."""
    return {"status": "ok"}
