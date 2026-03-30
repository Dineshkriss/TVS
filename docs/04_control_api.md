# Step 4: Control API (`api.py`)

## What is it?

The **Control API** is the interface that **flood tool load_generators** talk to. Instead of hard-coding a rate into each tool, the load_generators make a simple HTTP GET request before every burst of traffic and ask: *"What rate am I allowed right now?"*

---

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/rate` | Returns the current allowed rate + state (what load_generators call) |
| `GET` | `/status` | Full system snapshot — EWMA values, streak counters, thresholds |
| `POST` | `/override` | Lock the rate manually: `{"rate": 50}` |
| `DELETE` | `/override` | Release manual override → back to auto mode |

---

## Example Responses

**`GET /rate`** (what the adapter needs):
```json
{
  "allowed_rate": 240,
  "state": "RAMPING"
}
```

**`GET /status`** (full debug snapshot):
```json
{
  "allowed_rate": 240,
  "state": "RAMPING",
  "mode": "auto",
  "breach_streak": 0,
  "recovery_streak": 0,
  "ewma": {
    "latency_p99_ms": 187.3,
    "error_rate_rps": 0.4,
    "cpu_usage_pct": 51.2
  },
  "thresholds": {
    "latency_p99_ms": 300.0,
    "error_rate_rps": 5.0,
    "cpu_usage_pct": 80.0
  }
}
```

---

## Why REST?

REST is language-agnostic — any adapter (Python, JS, shell script) can query it with a single `curl` or HTTP GET. We don't need gRPC or Redis for this simple use case.

---

## Why FastAPI?

FastAPI automatically generates OpenAPI docs at `http://localhost:8000/docs` — your team can browse and test all endpoints from the browser without writing a single test script.
