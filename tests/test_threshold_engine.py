"""
Tests for the threshold detection engine.
"""
import numpy as np
import pytest

from metrics_collector.collector import Metrics
from threshold_evaluator.threshold import ThresholdEngine, ThresholdResult


class TestStaticThresholdEngine:
    """Tests for static threshold mode."""

    def _make_engine(self) -> ThresholdEngine:
        engine = ThresholdEngine(mode="static")
        # Force baseline calibration with known values
        engine.baseline_latency = 0.050  # 50 ms
        return engine

    def test_no_degradation(self):
        engine = self._make_engine()
        m = Metrics(latency_p95=0.060, error_rate=0.01, cpu_usage=50.0)
        result = engine.detect(m)
        assert not result.degraded
        assert result.severity == "none"

    def test_latency_threshold(self):
        engine = self._make_engine()
        # p95 > 2× baseline (0.050 × 2 = 0.100)
        m = Metrics(latency_p95=0.150, error_rate=0.01, cpu_usage=50.0)
        result = engine.detect(m)
        assert result.degraded
        assert result.severity in ("moderate", "severe")
        assert any("latency_p95" in r for r in result.details["reasons"])

    def test_error_rate_threshold(self):
        engine = self._make_engine()
        m = Metrics(latency_p95=0.060, error_rate=0.10, cpu_usage=50.0)
        result = engine.detect(m)
        assert result.degraded
        assert any("error_rate" in r for r in result.details["reasons"])

    def test_cpu_threshold(self):
        engine = self._make_engine()
        m = Metrics(latency_p95=0.060, error_rate=0.01, cpu_usage=90.0)
        result = engine.detect(m)
        assert result.degraded
        assert any("cpu_usage" in r for r in result.details["reasons"])

    def test_severe_multiple_violations(self):
        engine = self._make_engine()
        m = Metrics(latency_p95=0.200, error_rate=0.10, cpu_usage=90.0)
        result = engine.detect(m)
        assert result.degraded
        assert result.severity == "severe"

    def test_timeout_threshold(self):
        engine = self._make_engine()
        m = Metrics(latency_p95=0.060, error_rate=0.01, timeout_rate=0.05, cpu_usage=50.0)
        result = engine.detect(m)
        assert result.degraded


class TestAdaptiveThresholdEngine:
    """Tests for adaptive (EWMA) threshold mode."""

    def test_stable_latency_no_trigger(self):
        engine = ThresholdEngine(mode="adaptive")
        engine.baseline_latency = 0.050
        # Feed stable values; should not trigger
        for _ in range(10):
            m = Metrics(latency_p95=0.050, error_rate=0.01, cpu_usage=30.0)
            result = engine.detect(m)
        assert not result.degraded

    def test_spike_triggers_ewma(self):
        engine = ThresholdEngine(mode="adaptive")
        engine.baseline_latency = 0.050
        # Feed stable values first
        for _ in range(10):
            engine.detect(Metrics(latency_p95=0.050, error_rate=0.01, cpu_usage=30.0))
        # Sudden spike
        result = engine.detect(Metrics(latency_p95=0.500, error_rate=0.01, cpu_usage=30.0))
        assert result.degraded
        assert result.details["mode"] == "adaptive"

    def test_calibration(self):
        engine = ThresholdEngine(mode="static")
        assert engine.is_calibrating()
        for i in range(5):
            engine.detect(Metrics(latency_p95=0.040 + i * 0.002))
        assert not engine.is_calibrating()
        assert engine.baseline_latency is not None
