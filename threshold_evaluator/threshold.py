"""
Threshold Detection Engine.

Supports two modes:
  1. Static  – fixed thresholds (p95 > 2×baseline, error > 5 %, etc.)
  2. Adaptive – EWMA anomaly detection + sliding-window σ check.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from api_service.config import (
    CALIBRATION_SAMPLES,
    CPU_THRESHOLD,
    DEVIATION_FACTOR,
    ERROR_RATE_THRESHOLD,
    EWMA_ALPHA,
    LATENCY_MULTIPLIER,
    SLIDING_WINDOW_SIZE,
    TIMEOUT_RATE_THRESHOLD,
    MAX_WORKING_LATENCY,
)
from metrics_collector.collector import Metrics

logger = logging.getLogger(__name__)


@dataclass
class ThresholdResult:
    degraded: bool = False
    severity: str = "none"        # "none" | "moderate" | "severe"
    details: dict = field(default_factory=dict)


class ThresholdEngine:
    """Detects performance degradation from incoming metrics."""

    def __init__(self, mode: str = "static"):
        """
        Args:
            mode: 'static' or 'adaptive'
        """
        self.mode = mode

        # ── Calibration (baseline) ───────────────────────────────────
        self._calibration_samples: list[float] = []
        self.baseline_latency: Optional[float] = None

        # ── Adaptive state ───────────────────────────────────────────
        self._ewma: Optional[float] = None
        self._window: deque[float] = deque(maxlen=SLIDING_WINDOW_SIZE)

    # ── public API ───────────────────────────────────────────────────
    def detect(self, metrics: Metrics) -> ThresholdResult:
        """Run threshold detection on the latest metrics snapshot."""
        # Update calibration / baseline
        self._update_baseline(metrics.latency_p95)

        if self.mode == "adaptive":
            return self._detect_adaptive(metrics)
        return self._detect_static(metrics)

    def is_calibrating(self) -> bool:
        return self.baseline_latency is None

    # ── internal ─────────────────────────────────────────────────────
    def _update_baseline(self, latency: float) -> None:
        if self.baseline_latency is not None:
            return
        if latency > 0:
            self._calibration_samples.append(latency)
        if len(self._calibration_samples) >= CALIBRATION_SAMPLES:
            self.baseline_latency = float(np.mean(self._calibration_samples))
            logger.info("Baseline latency calibrated: %.4f s", self.baseline_latency)

    # ── static mode ──────────────────────────────────────────────────
    def _detect_static(self, m: Metrics) -> ThresholdResult:
        reasons: list[str] = []
        severity = "none"

        # Hard stop if latency breaches absolute ceiling
        if m.latency_p95 > MAX_WORKING_LATENCY:
            return ThresholdResult(
                degraded=True,
                severity="critical",
                details={"reasons": [f"CRITICAL: latency_p95 {m.latency_p95:.4f}s > MAX_WORKING_LATENCY ({MAX_WORKING_LATENCY}s)"], "mode": "static"},
            )

        if self.baseline_latency and m.latency_p95 > LATENCY_MULTIPLIER * self.baseline_latency:
            reasons.append(
                f"latency_p95 {m.latency_p95:.4f}s > {LATENCY_MULTIPLIER}× baseline "
                f"({self.baseline_latency:.4f}s)"
            )
        if m.error_rate > ERROR_RATE_THRESHOLD:
            reasons.append(f"error_rate {m.error_rate:.2%} > {ERROR_RATE_THRESHOLD:.0%}")
        if m.timeout_rate > TIMEOUT_RATE_THRESHOLD:
            reasons.append(f"timeout_rate {m.timeout_rate:.2%} > {TIMEOUT_RATE_THRESHOLD:.0%}")
        if m.cpu_usage > CPU_THRESHOLD:
            reasons.append(f"cpu_usage {m.cpu_usage:.1f}% > {CPU_THRESHOLD}%")

        if reasons:
            # Severe: ≥ 2 violations or CPU > 95 %
            if len(reasons) >= 2 or m.cpu_usage > 95:
                severity = "severe"
            else:
                severity = "moderate"

        return ThresholdResult(
            degraded=bool(reasons),
            severity=severity,
            details={"reasons": reasons, "mode": "static"},
        )

    # ── adaptive mode ────────────────────────────────────────────────
    def _detect_adaptive(self, m: Metrics) -> ThresholdResult:
        latency = m.latency_p95
        reasons: list[str] = []
        severity = "none"

        # Hard stop if latency breaches absolute ceiling
        if latency > MAX_WORKING_LATENCY:
            return ThresholdResult(
                degraded=True,
                severity="critical",
                details={"reasons": [f"CRITICAL: latency_p95 {latency:.4f}s > MAX_WORKING_LATENCY ({MAX_WORKING_LATENCY}s)"], "mode": "adaptive"},
            )

        # EWMA check
        if self._ewma is None:
            self._ewma = latency
        else:
            self._ewma = EWMA_ALPHA * latency + (1 - EWMA_ALPHA) * self._ewma
            if latency > self._ewma * DEVIATION_FACTOR:
                reasons.append(
                    f"EWMA breach: latency {latency:.4f}s > "
                    f"EWMA({self._ewma:.4f}) × {DEVIATION_FACTOR}"
                )

        # Sliding-window σ check
        self._window.append(latency)
        if len(self._window) >= 5:
            mean = float(np.mean(self._window))
            std = float(np.std(self._window))
            upper = mean + 2 * std
            if latency > upper and std > 0:
                reasons.append(
                    f"σ breach: latency {latency:.4f}s > mean+2σ ({upper:.4f}s)"
                )

        # Also check hard error / CPU limits
        if m.error_rate > ERROR_RATE_THRESHOLD:
            reasons.append(f"error_rate {m.error_rate:.2%} > {ERROR_RATE_THRESHOLD:.0%}")
        if m.cpu_usage > CPU_THRESHOLD:
            reasons.append(f"cpu_usage {m.cpu_usage:.1f}% > {CPU_THRESHOLD}%")

        if reasons:
            severity = "severe" if len(reasons) >= 2 else "moderate"

        return ThresholdResult(
            degraded=bool(reasons),
            severity=severity,
            details={"reasons": reasons, "mode": "adaptive",
                     "ewma": self._ewma},
        )
