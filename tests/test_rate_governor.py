"""
Tests for the AIMD rate governor.
"""
import pytest

from rate_governor.governor import RateGovernor


class TestRateGovernor:

    def test_initial_rate(self):
        g = RateGovernor()
        assert g.allowed_rate == 5  # START_RATE

    def test_additive_increase(self):
        g = RateGovernor()
        # First call: increase
        new = g.adjust(degraded=False, severity="none")
        assert new == 7  # 5 + 2

    def test_multiple_increases(self):
        g = RateGovernor()
        for _ in range(5):
            g.adjust(degraded=False, severity="none")
        # 5 + 5×2 = 15
        assert g.allowed_rate == 15

    def test_freeze_on_threshold(self):
        g = RateGovernor()
        # Increase a few times
        for _ in range(5):
            g.adjust(degraded=False, severity="none")
        rate_before = g.allowed_rate

        # Threshold reached → freeze
        g.adjust(degraded=True, severity="moderate")
        assert g.allowed_rate == rate_before

    def test_multiplicative_decrease_on_severe(self):
        g = RateGovernor()
        # Increase to 15
        for _ in range(5):
            g.adjust(degraded=False, severity="none")
        assert g.allowed_rate == 15

        # Severe → rate × 0.5
        g.adjust(degraded=True, severity="severe")
        assert g.allowed_rate == 7  # int(15 × 0.5) = 7

    def test_min_rate_clamp(self):
        g = RateGovernor()
        # Force severe repeatedly
        for _ in range(20):
            g.adjust(degraded=True, severity="severe")
        assert g.allowed_rate >= 1

    def test_max_rate_clamp(self):
        g = RateGovernor()
        for _ in range(200):
            g.adjust(degraded=False, severity="none")
        assert g.allowed_rate <= 200

    def test_override(self):
        g = RateGovernor()
        g.override(42)
        assert g.allowed_rate == 42

    def test_recovery_cooldown(self):
        g = RateGovernor()
        # Get to a rate, then trigger degradation
        for _ in range(3):
            g.adjust(degraded=False, severity="none")
        g.adjust(degraded=True, severity="moderate")
        rate_frozen = g.allowed_rate

        # First normal cycle after freeze → cooldown (no increase)
        g.adjust(degraded=False, severity="none")
        assert g.allowed_rate == rate_frozen

        # Second normal cycle → increase resumes
        g.adjust(degraded=False, severity="none")
        assert g.allowed_rate > rate_frozen
