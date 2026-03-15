# Step 1: Metrics Collector (`metrics_collector.py`)

## What is it?

The **Metrics Collector** is the _eyes_ of the TVS system. Its only job is to reach out to Prometheus every 1–2 seconds and fetch the current values of the three performance indicators we care about:

| Metric | Why we care |
|---|---|
| **P99 Latency** | If 99% of requests take >300 ms, the server is visibly slow to end users |
| **Error Rate** | A sudden jump in HTTP 5xx responses means the WAF or server is rejecting/failing requests |
| **CPU Usage** | Approaching 100% CPU means the server is about to drop requests |

---

## Why Prometheus?

Prometheus is a **time-series database**. It stores scrape snapshots of your server's metrics every few seconds and exposes them via a simple HTTP API at:

```
GET http://localhost:9090/api/v1/query?query=<PromQL expression>
```

TVS just calls that URL with a Python `requests.get()` — no special library needed.

---

## How Does the Code Work?

```
config.yaml
    │  (reads Prometheus URL + PromQL queries)
    ▼
MetricsCollector.__init__()
    │
    ▼  every poll_interval seconds
collect()
    ├── query Prometheus for latency_p99  → float (ms)
    ├── query Prometheus for error_rate   → float (req/s)
    └── query Prometheus for cpu_usage    → float (%)
    │
    ▼
returns dict: { "latency_p99_ms": 213.4, "error_rate_rps": 1.2, "cpu_usage_pct": 42.1 }
```

---

## Key Design Decisions

1. **Returns `None` values on failure** — If Prometheus is down or the metric doesn't exist yet (e.g., no traffic flowing), the function returns `None` for that metric instead of crashing. The downstream evaluator handles `None` gracefully.

2. **Converts milliseconds** — Prometheus typically stores durations in seconds. We multiply by 1000 to get milliseconds, which is more intuitive in config.

3. **Stateless** — The collector doesn't store history. That's the Threshold Evaluator's job. Separation of concerns.

---

## Mock mode

If you don't have Prometheus running yet, set `url: "mock"` in `config.yaml`. The collector will return slowly increasing latency values so you can test the rest of the system.
