"""
FastAPI REST endpoints for the feedback controller.

Endpoints:
    GET  /rate           – current allowed rate + state
    POST /report         – tool telemetry ingestion
    POST /override       – manual mode toggle
    GET  /health         – liveness probe
    GET  /metrics        – Prometheus exposition format
    GET  /results        – all tool reports as JSON
    GET  /results/export – write results to disk and return path
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# ── Pydantic models ──────────────────────────────────────────────────

class RateResponse(BaseModel):
    allowed_rate: int
    state: str            # normal | threshold_reached | recovery | manual_override
    mode: str             # auto | manual
    timestamp: str = ""


class ToolReport(BaseModel):
    tool: str
    current_rate: float
    latency: float = 0.0
    errors: float = 0.0


class OverrideRequest(BaseModel):
    mode: str = Field(..., pattern="^(manual|auto)$")
    allowed_rate: Optional[float] = None


class OverrideResponse(BaseModel):
    status: str
    mode: str
    allowed_rate: int


# ── Shared state (injected by main.py at startup) ───────────────────

class ControllerState:
    """Mutable singleton shared between the API and the controller loop."""

    def __init__(self) -> None:
        self.allowed_rate: int = 5
        self.state: str = "normal"          # normal | threshold_reached | recovery | manual_override
        self.mode: str = "auto"             # auto  | manual
        self.tool_reports: list[dict] = []
        self.latest_metrics: dict = {}
        self.manual_rate: Optional[float] = None

    def rate_response(self) -> RateResponse:
        return RateResponse(
            allowed_rate=self.allowed_rate,
            state=self.state,
            mode=self.mode,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def latest_tool_snapshot(self) -> dict[str, dict]:
        """Return the most recent report for each tool."""
        snapshot: dict[str, dict] = {}
        for report in self.tool_reports:
            snapshot[report["tool"]] = report
        return snapshot


# Global instance – set once by main.py
controller_state = ControllerState()

# ── FastAPI app ──────────────────────────────────────────────────────

app = FastAPI(
    title="Feedback Controller",
    description="Real-time performance threshold detection & rate governance",
    version="2.0.0",
)


@app.get("/rate", response_model=RateResponse)
async def get_rate():
    """Return the current allowed rate and controller state."""
    return controller_state.rate_response()


@app.post("/report")
async def report_metrics(report: ToolReport):
    """Accept telemetry from a tool adapter."""
    entry = report.model_dump()
    entry["received_at"] = datetime.now(timezone.utc).isoformat()
    controller_state.tool_reports.append(entry)
    # Keep at most the last 100 reports
    if len(controller_state.tool_reports) > 100:
        controller_state.tool_reports = controller_state.tool_reports[-100:]
    logger.info("Tool report received: %s rate=%.1f", report.tool, report.current_rate)
    return {"status": "accepted"}


@app.post("/override", response_model=OverrideResponse)
async def override(req: OverrideRequest):
    """Switch between manual and auto mode."""
    if req.mode == "manual":
        if req.allowed_rate is None:
            raise HTTPException(status_code=400, detail="allowed_rate required for manual mode")
        controller_state.mode = "manual"
        controller_state.state = "manual_override"
        controller_state.manual_rate = req.allowed_rate
        controller_state.allowed_rate = max(int(req.allowed_rate), 1)
        logger.info("Manual override activated – rate=%d", controller_state.allowed_rate)
    else:
        controller_state.mode = "auto"
        controller_state.state = "normal"
        controller_state.manual_rate = None
        logger.info("Switched back to auto mode")

    return OverrideResponse(
        status="ok",
        mode=controller_state.mode,
        allowed_rate=controller_state.allowed_rate,
    )


@app.get("/health")
async def health():
    return {"status": "healthy", "mode": controller_state.mode}


# ── Results endpoints ────────────────────────────────────────────────

@app.get("/results")
async def get_results():
    """Return all tool reports and per-tool summary as JSON."""
    snapshot = controller_state.latest_tool_snapshot()
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "controller": {
            "allowed_rate": controller_state.allowed_rate,
            "state": controller_state.state,
            "mode": controller_state.mode,
        },
        "per_tool_summary": snapshot,
        "total_reports": len(controller_state.tool_reports),
        "all_reports": controller_state.tool_reports,
    }


@app.get("/results/export")
async def export_results():
    """Write results JSON to disk and return the path."""
    results_dir = Path(os.getenv("RESULTS_DIR", "results"))
    results_dir.mkdir(parents=True, exist_ok=True)
    filepath = results_dir / "experiment_results.json"

    snapshot = controller_state.latest_tool_snapshot()
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "controller": {
            "allowed_rate": controller_state.allowed_rate,
            "state": controller_state.state,
            "mode": controller_state.mode,
        },
        "per_tool_summary": snapshot,
        "total_reports": len(controller_state.tool_reports),
        "all_reports": controller_state.tool_reports,
    }

    filepath.write_text(json.dumps(data, indent=2, default=str))
    logger.info("Results exported to %s", filepath)
    return {"status": "exported", "path": str(filepath)}


# ── Prometheus metrics ───────────────────────────────────────────────

@app.get("/metrics")
async def get_metrics():
    """Return metrics in Prometheus exposition format."""
    lines = [
        "# HELP controller_allowed_rate Current allowed request rate",
        "# TYPE controller_allowed_rate gauge",
        f'controller_allowed_rate {{mode="{controller_state.mode}",state="{controller_state.state}"}} {controller_state.allowed_rate}',
        "",
        "# HELP controller_total_reports Total number of tool reports received",
        "# TYPE controller_total_reports gauge",
        f"controller_total_reports {len(controller_state.tool_reports)}",
    ]

    # Per-tool latest metrics
    snapshot = controller_state.latest_tool_snapshot()
    if snapshot:
        lines.append("")
        lines.append("# HELP controller_tool_report_rate Latest reported rate per tool")
        lines.append("# TYPE controller_tool_report_rate gauge")
        for tool, report in snapshot.items():
            lines.append(f'controller_tool_report_rate{{tool="{tool}"}} {report.get("current_rate", 0)}')

        lines.append("")
        lines.append("# HELP controller_tool_report_latency Latest reported latency per tool")
        lines.append("# TYPE controller_tool_report_latency gauge")
        for tool, report in snapshot.items():
            lines.append(f'controller_tool_report_latency{{tool="{tool}"}} {report.get("latency", 0)}')

        lines.append("")
        lines.append("# HELP controller_tool_report_errors Latest reported error rate per tool")
        lines.append("# TYPE controller_tool_report_errors gauge")
        for tool, report in snapshot.items():
            lines.append(f'controller_tool_report_errors{{tool="{tool}"}} {report.get("errors", 0)}')

    # Remote metrics from Prometheus
    for key, val in controller_state.latest_metrics.items():
        if isinstance(val, (int, float)):
            lines.append(f"")
            lines.append(f"# HELP controller_remote_{key} Remote metric {key} collected from Prometheus")
            lines.append(f"# TYPE controller_remote_{key} gauge")
            lines.append(f"controller_remote_{key} {val}")

    return Response(content="\n".join(lines) + "\n", media_type="text/plain")
