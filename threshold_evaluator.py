"""
threshold_evaluator.py — The Brain of TVS

Takes raw metric readings from MetricsCollector and decides whether the
target system is degrading past acceptable limits.

Techniques used (from Task 1C research):
  1. Sliding Window — rolling buffer of last N readings per metric
  2. EWMA (Exponential Weighted Moving Average) — smoothed signal to
     absorb single-cycle spikes and only trigger on sustained degradation

EWMA formula:
    ewma_new = alpha * current_value + (1 - alpha) * ewma_old

    High alpha (0.7+) = reacts fast, noisier
    Low alpha  (0.2)  = smoother, slower reaction
    Recommended: 0.3  for 1-2s polling intervals
"""

import logging
from collections import deque
from typing import Optional

logger = logging.getLogger(__name__)


class ThresholdEvaluator:
    """
    Evaluates whether any monitored metric has crossed its configured
    performance threshold, using EWMA smoothing with a sliding window.

    Each metric has its own EWMA state and sliding window queue.
    A threshold breach is declared when the EWMA (not raw value)
    crosses its configured limit — this prevents false positives from
    lone spikes.
    """

    # The three metrics we track, mapped to config threshold keys
    METRIC_THRESHOLD_MAP = {
        "latency_p99_ms": "latency_p99_ms",
        "error_rate_rps": "error_rate_rps",
        "cpu_usage_pct":  "cpu_usage_pct",
    }

    def __init__(self, config: dict):
        threshold_cfg = config["thresholds"]
        ewma_cfg      = config["ewma"]
        window_cfg    = config["sliding_window"]

        self.alpha          = ewma_cfg["alpha"]
        self.window_size    = window_cfg["size"]
        self.thresholds     = {
            "latency_p99_ms": threshold_cfg["latency_p99_ms"],
            "error_rate_rps": threshold_cfg["error_rate_rps"],
            "cpu_usage_pct":  threshold_cfg["cpu_usage_pct"],
        }

        # EWMA state — one float per metric, initialised on first reading
        self._ewma: dict[str, Optional[float]] = {
            "latency_p99_ms": None,
            "error_rate_rps": None,
            "cpu_usage_pct":  None,
        }

        # Sliding window — rolling deque of last N raw readings
        self._window: dict[str, deque] = {
            key: deque(maxlen=self.window_size)
            for key in self._ewma
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    def update(self, metrics: dict) -> dict:
        """
        Ingest a new metrics snapshot and return a breach decision.

        Args:
            metrics: dict returned by MetricsCollector.collect()

        Returns:
            {
                "breached": bool,
                "reason":   str,
                "metric":   str | None,        # which metric triggered
                "ewma_value": float | None,    # smoothed value that triggered
                "threshold":  float | None,    # configured limit
            }
        """
        # Update EWMA + window for each tracked metric
        for metric_key in self._ewma:
            raw_value = metrics.get(metric_key)
            if raw_value is None:
                # Missing metric this cycle — skip; don't corrupt EWMA state
                continue
            self._ingest(metric_key, raw_value)

        # Check for breaches
        return self._evaluate()

    def get_ewma_snapshot(self) -> dict:
        """Returns current EWMA values for all metrics (useful for /status API)."""
        return dict(self._ewma)

    # ─────────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _ingest(self, key: str, value: float):
        """
        Push a new raw value into the sliding window and update EWMA.

        On the very first reading, EWMA is initialised to that reading
        (cold start — avoids a spurious 0-based lerp).
        """
        # Sliding window
        self._window[key].append(value)

        # EWMA update
        if self._ewma[key] is None:
            # Cold start: seed EWMA with the first live value
            self._ewma[key] = value
        else:
            self._ewma[key] = (
                self.alpha * value
                + (1.0 - self.alpha) * self._ewma[key]
            )

        logger.debug(
            "[EVALUATOR] %s  raw=%.2f  ewma=%.2f  threshold=%.2f",
            key, value, self._ewma[key], self.thresholds[key],
        )

    def _evaluate(self) -> dict:
        """
        Check each metric's EWMA against its threshold.

        Returns on the FIRST breach found (latency > errors > cpu priority).
        If all healthy, returns breached=False.
        """
        check_order = ["latency_p99_ms", "error_rate_rps", "cpu_usage_pct"]

        for key in check_order:
            ewma_val = self._ewma[key]
            if ewma_val is None:
                # No readings yet — skip
                continue

            limit = self.thresholds[key]
            if ewma_val > limit:
                reason = (
                    f"{key} EWMA {ewma_val:.1f} > threshold {limit:.1f}"
                )
                logger.warning("[EVALUATOR] THRESHOLD BREACHED: %s", reason)
                return {
                    "breached":   True,
                    "reason":     reason,
                    "metric":     key,
                    "ewma_value": ewma_val,
                    "threshold":  limit,
                }

        return {
            "breached":   False,
            "reason":     "all metrics within limits",
            "metric":     None,
            "ewma_value": None,
            "threshold":  None,
        }
