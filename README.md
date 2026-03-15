# Threshold & Valve Service (TVS)

> Task 2 – Performance Threshold Identification and Real-Time Feedback Control Mechanism

## What is TVS?

TVS is a closed-loop feedback controller that sits between your monitoring infrastructure (Prometheus) and your DDoS/load tools (k6, Locust, wrk).

Instead of blindly blasting the target until it crashes, TVS:
1. **Watches** Prometheus metrics in real time (latency, error rate, CPU)
2. **Detects** degradation using EWMA and sliding window analysis
3. **Governs** the allowed flood rate (RAMPING → AT_THRESHOLD → REDUCING)
4. **Notifies** tool adapters what rate they are allowed to run at

## Architecture

```
+-----------------+         polls every 1-2s        +------------------+
|   Prometheus    |<------------------------------>  |  TVS Service     |
|  Metrics DB     |                                  |                  |
+-----------------+                                  | MetricsCollector |
                                                      | ThresholdEvaluator|
                                                      | RateGovernor     |
+----------------+   GET /rate    +-----------+       | Control API      |
| Tool Adapters  |<-----------    | FastAPI   |<------|                  |
| (k6/Locust/wrk)|   200 RPS     | :8000     |       +------------------+
+----------------+   RAMPING     +-----------+
        |
        v
+----------------+
| WAF / Target   |
| Web Server     |
+----------------+
```

## Feedback Loop

```
Monitoring → Threshold Detection → Rate Governor → Tool Adapter → Monitoring
```

## Quick Start

```bash
# 1. Activate the virtual environment
source venv/bin/activate

# 2. Edit Prometheus URL and thresholds
nano config.yaml

# 3. Start TVS
python main.py

# 4. In a separate terminal, run a tool adapter
python adapters/locust_adapter.py
```

## States

| State | Meaning |
|-------|---------|
| `RAMPING` | System healthy — rate increases each cycle |
| `AT_THRESHOLD` | Degradation detected — rate frozen |
| `REDUCING` | Severe breach — rate stepped down |

## Modes

- **AUTO**: TVS controls rate automatically based on metrics
- **MANUAL**: Operator sends `POST /override {"rate": 50}` to lock rate

## Project Structure

```
TVS/
├── venv/                   ← Python virtual environment (git-ignored)
├── config.yaml             ← Central configuration
├── main.py                 ← Entry point
├── metrics_collector.py    ← Prometheus poller
├── threshold_evaluator.py  ← EWMA + Sliding Window detection
├── rate_governor.py        ← State machine
├── api.py                  ← FastAPI control server
├── adapters/               ← Tool-specific wrappers
│   ├── k6_adapter.py
│   ├── locust_adapter.py
│   └── wrk_adapter.py
└── docs/                   ← Step-by-step explanations for each module
```
