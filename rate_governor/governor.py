"""
Rate Governor – AIMD (Additive Increase / Multiplicative Decrease).

Controls the allowed request rate that tool adapters must respect.
"""

from __future__ import annotations

import logging

from api_service.config import (
    INCREASE_STEP,
    MAX_RATE,
    MIN_RATE,
    MULTIPLICATIVE_DECREASE,
    START_RATE,
)

logger = logging.getLogger(__name__)


class RateGovernor:
    """Manages the allowed rate using an AIMD strategy."""

    def __init__(self) -> None:
        self.rate: float = START_RATE
        self._frozen = False

    def adjust(self, degraded: bool, severity: str) -> float:
        """
        Adjust the rate based on the latest threshold result.

        Args:
            degraded: True if degradation was detected.
            severity: 'none', 'moderate', or 'severe'.

        Returns:
            The new allowed rate (clamped to [MIN_RATE, MAX_RATE] or 0 if critical).
        """
        if severity == "critical":
            self.rate = 0.0
            self._frozen = True
            logger.critical("CRITICAL degradation (Max Latency Reached) – HALTING ALL ATTACKS")

        elif severity == "severe":
            # Multiplicative decrease
            old = self.rate
            if self.rate == 0.0:
                self.rate = MIN_RATE # recover slightly if we were critical
            self.rate = max(self.rate * MULTIPLICATIVE_DECREASE, MIN_RATE)
            self._frozen = True
            logger.warning("SEVERE degradation – rate %.1f → %.1f", old, self.rate)

        elif degraded:
            # Freeze – do not increase
            self._frozen = True
            logger.info("Threshold reached – rate frozen at %.1f", self.rate)

        else:
            # Additive increase
            if self._frozen:
                # First normal cycle after degradation – stay frozen one more
                # cycle as a cooldown.
                self._frozen = False
                logger.info("Recovery detected – cooldown, rate stays at %.1f", self.rate)
            else:
                self.rate = min(self.rate + INCREASE_STEP, MAX_RATE)
                logger.debug("Normal – rate increased to %.1f", self.rate)

        return self.rate

    def override(self, rate: float) -> None:
        """Manually set the rate (used by POST /override)."""
        self.rate = max(min(rate, MAX_RATE), 0) # Allow 0 for manual stop
        self._frozen = True
        logger.info("Manual override – rate set to %.1f", self.rate)

    @property
    def allowed_rate(self) -> int:
        """Return the current allowed rate as an integer."""
        if self.rate == 0.0:
            return 0
        return max(int(self.rate), MIN_RATE)
