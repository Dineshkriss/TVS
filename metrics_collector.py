"""
metrics_collector.py — The Eyes of TVS

Polls Prometheus every N seconds and returns the current values of:
  - P99 request latency (ms)
  - HTTP error rate (requests/s)
  - CPU usage (%)

Why Prometheus?
  Prometheus exposes a simple HTTP query API at /api/v1/query.
  We call it with PromQL expressions defined in config.yaml.
  No special client library needed — plain requests.get() is enough.

Why separate this from the evaluator?
  Single Responsibility Principle. This module only FETCHES data.
  The ThresholdEvaluator module decides what it MEANS.
"""

import time
import logging
import requests

logger = logging.getLogger(__name__)


class MetricsCollector:
    """
    Polls Prometheus via its HTTP query API.

    If url is set to 'mock' in config, returns simulated slowly-increasing
    latency values — useful for testing without a running Prometheus.
    """

    def __init__(self, config: dict):
        self.prometheus_url = config["prometheus"]["url"]
        self.poll_interval = config["prometheus"]["poll_interval_seconds"]
        self.queries = config["metrics"]

        # Mock mode: simulates escalating latency for testing
        self._mock_tick = 0

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    def collect(self) -> dict:
        """
        Fetch all configured metrics from Prometheus (or mock).

        Returns a dict like:
            {
                "latency_p99_ms":  213.4,   # float or None
                "error_rate_rps":  1.2,      # float or None
                "cpu_usage_pct":   42.1,     # float or None
                "timestamp":       1710000000.0
            }
        None means the metric could not be fetched this cycle (e.g.,
        Prometheus is temporarily unreachable). Downstream code must
        handle None gracefully.
        """
        if self.prometheus_url == "mock":
            return self._mock_collect()

        return {
            "latency_p99_ms": self._query_scalar(
                self.queries["latency_p99_query"],
                scale=1000.0,   # Prometheus returns seconds → convert to ms
            ),
            "error_rate_rps": self._query_scalar(
                self.queries["error_rate_query"],
            ),
            "cpu_usage_pct": self._query_scalar(
                self.queries["cpu_usage_query"],
            ),
            "timestamp": time.time(),
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _query_scalar(self, promql: str, scale: float = 1.0):
        """
        Execute a PromQL instant query against Prometheus.

        Prometheus returns JSON like:
            {
              "status": "success",
              "data": {
                "resultType": "vector",
                "result": [
                  {"metric": {...}, "value": [<timestamp>, "<value>"]}
                ]
              }
            }

        We extract the first result's value as a float and optionally
        multiply by `scale` (e.g., seconds → milliseconds).

        Returns None on any error so the system stays resilient.
        """
        url = f"{self.prometheus_url}/api/v1/query"
        try:
            response = requests.get(
                url, params={"query": promql}, timeout=5
            )
            response.raise_for_status()
            data = response.json()

            if data.get("status") != "success":
                logger.warning("Prometheus query returned non-success: %s", data)
                return None

            results = data.get("data", {}).get("result", [])
            if not results:
                # No series matched — metric may not exist yet (no traffic)
                return None

            # Take the first matching time series
            raw_value = float(results[0]["value"][1])
            return raw_value * scale

        except requests.exceptions.ConnectionError:
            logger.error("Cannot reach Prometheus at %s", self.prometheus_url)
            return None
        except requests.exceptions.Timeout:
            logger.error("Prometheus query timed out")
            return None
        except (KeyError, ValueError, IndexError) as exc:
            logger.error("Unexpected Prometheus response format: %s", exc)
            return None

    def _mock_collect(self) -> dict:
        """
        Returns fake metrics that slowly escalate over time.

        Cycle 0-14:  latency 50-190 ms   → healthy, RAMPING expected
        Cycle 15-24: latency 200-390 ms  → approaching threshold
        Cycle 25+:   latency 400+ ms     → threshold breached
        """
        self._mock_tick += 1
        tick = self._mock_tick

        # Latency climbs by ~15 ms per tick, starting at 50 ms
        latency = 50.0 + (tick * 15.0)

        # Error rate stays near 0 until latency is very high
        error_rate = max(0.0, (tick - 20) * 0.5)

        # CPU climbs slowly
        cpu = min(95.0, 20.0 + (tick * 2.5))

        logger.debug(
            "[MOCK] tick=%d latency=%.1f ms  errors=%.2f rps  cpu=%.1f%%",
            tick, latency, error_rate, cpu,
        )

        return {
            "latency_p99_ms": latency,
            "error_rate_rps": error_rate,
            "cpu_usage_pct": cpu,
            "timestamp": time.time(),
        }
