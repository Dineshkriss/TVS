"""
Prometheus metric collector.

Queries Prometheus HTTP API at a configurable URL and returns a
structured Metrics dataclass.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

import requests

from api_service.config import PROMETHEUS_URL

logger = logging.getLogger(__name__)

# ── PromQL templates ──────────────────────────────────────────────────
QUERIES = {
    "latency_p95": 'histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[30s]))',
    "latency_p99": 'histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[30s]))',
    "error_rate":  'rate(http_requests_total{status=~"5.."}[30s])',
    "timeout_rate": 'rate(http_request_timeouts_total[30s])',
    "cpu_usage":   '100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[30s])) * 100)',
    "memory_usage": '(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100',
    "active_connections": 'node_netstat_Tcp_CurrEstab',
}


@dataclass
class Metrics:
    """Container for a single collection cycle."""
    latency_p95: float = 0.0
    latency_p99: float = 0.0
    error_rate: float = 0.0
    timeout_rate: float = 0.0
    cpu_usage: float = 0.0
    memory_usage: float = 0.0
    active_connections: float = 0.0
    # Metrics reported by tool adapters via POST /report
    tool_reports: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "latency_p95": self.latency_p95,
            "latency_p99": self.latency_p99,
            "error_rate": self.error_rate,
            "timeout_rate": self.timeout_rate,
            "cpu_usage": self.cpu_usage,
            "memory_usage": self.memory_usage,
            "active_connections": self.active_connections,
        }


def _query_prom(query: str) -> Optional[float]:
    """Execute an instant query against Prometheus and return the scalar."""
    try:
        resp = requests.get(
            f"{PROMETHEUS_URL}/api/v1/query",
            params={"query": query},
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("data", {}).get("result", [])
        if results:
            # Return the first result's value
            return float(results[0]["value"][1])
    except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
        logger.warning("Prometheus query failed (%s): %s", query[:40], exc)
    return None


def collect() -> Optional[Metrics]:
    """
    Collect all metrics from Prometheus.

    Returns a Metrics dataclass, or None if Prometheus is unreachable.
    Falls back to 0.0 for any individual query that fails.
    """
    values: dict[str, float] = {}
    any_success = False

    for name, query in QUERIES.items():
        val = _query_prom(query)
        if val is not None:
            any_success = True
            values[name] = val
        else:
            values[name] = 0.0

    if not any_success:
        logger.error("Cannot reach Prometheus at %s", PROMETHEUS_URL)
        return None

    return Metrics(**values)
