# Step 7: Integration — Wiring Everything Together (`main.py`)

## How All Pieces Connect

```
main.py
  │
  ├─ loads config.yaml
  │
  ├─ creates MetricsCollector(config)
  ├─ creates ThresholdEvaluator(config)
  ├─ creates RateGovernor(config)
  │
  ├─ injects governor + evaluator → api.py (so /rate endpoint is live)
  │
  ├─ spawns background thread: control_loop()
  │   │
  │   └─ every 2 seconds:
  │       1. collector.collect()      → dict of metric values
  │       2. evaluator.update(dict)   → {breached: bool, ...}
  │       3. governor.apply(result)   → state transitions
  │
  └─ uvicorn.run(app)  [blocks here until Ctrl+C]
       │
       └─ Tool load_generators call GET /rate → governor.allowed_rate
```

---

## Starting TVS

```bash
cd /home/radkriss/Documents/Work/DDoS_Works/TVS
source venv/bin/activate
python main.py
```

You'll see output like:
```
16:30:01 [main]  Config loaded from config.yaml
16:30:01 [GOVERNOR] Initialized — mode=auto initial_rate=10 max=500
16:30:01 [main]  Control loop thread started
16:30:01 [main]  Starting TVS API at http://0.0.0.0:8000
16:30:03 [main]  State=RAMPING         AllowedRate=    20 RPS
16:30:05 [main]  State=RAMPING         AllowedRate=    30 RPS
...
16:30:31 [GOVERNOR] RAMPING → AT_THRESHOLD  rate=150 RPS frozen
16:30:31 [main]  State=AT_THRESHOLD    AllowedRate=   150 RPS  | latency_p99_ms EWMA 323.1 > threshold 300.0
```

---

## Browser API Dashboard

Open http://localhost:8000/docs in your browser for an interactive API explorer where you and your teammates can test every endpoint.

---

## Testing Without Prometheus

Set this in `config.yaml`:
```yaml
prometheus:
  url: "mock"
```

TVS will generate simulated escalating metrics, allowing you to see the full state machine cycle (RAMPING → AT_THRESHOLD → REDUCING) without any real infrastructure.

---

## Running a Complete Test With an Adapter

Open three terminals (all with `source venv/bin/activate`):

**Terminal 1 — TVS:**
```bash
python main.py
```

**Terminal 2 — Adapter (Locust dry-run):**
```bash
python load_generators/locust_adapter.py --dry-run
```

**Terminal 3 — Manual check:**
```bash
curl http://localhost:8000/rate
curl http://localhost:8000/status
```
