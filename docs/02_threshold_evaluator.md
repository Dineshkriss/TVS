# Step 2: Threshold Evaluator (`threshold_evaluator.py`)

## What is it?

The **Threshold Evaluator** is the _brain_ of TVS. It takes the raw metric values from the Metrics Collector and decides: **"Is the target system starting to degrade?"**

---

## The Problem With Raw Values

If you just compared raw metric values directly to a threshold, a single network jitter spike would trigger a false alarm — one bad reading out of hundreds shouldn't stop your experiment.

The solution: **smooth the signal first, then compare.**

---

## Two Techniques Used

### 1. Sliding Window

We keep a **fixed-size queue** (e.g., last 10 readings) for each metric. This is a rolling buffer — when a new value arrives, the oldest falls off the back.

```
Readings (latency ms): [150, 160, 170, 165, 180, 175, 170, 200, 210, 320]
                                                                        ↑
                                                            new spike added, oldest dropped
```

Why? So that the evaluator only considers **recent** history. An old spike from 5 minutes ago shouldn't affect today's experiment.

### 2. EWMA (Exponential Weighted Moving Average)

EWMA is a "smart" average that gives more weight to recent values:

```
EWMA_new = alpha × current_value  +  (1 - alpha) × EWMA_old
```

- **High alpha (e.g., 0.7)** → Reacts fast to changes, more noisy
- **Low alpha (e.g., 0.2)** → Smoother, slower to react
- **Recommended: 0.3** → Balanced response for 2-second polling cycles

**Example** with alpha=0.3, threshold=300 ms:

| Cycle | Raw Latency | EWMA | Breached? |
|-------|------------|------|-----------|
| 1 | 100 ms | 100 ms | No |
| 2 | 350 ms (spike!) | 175 ms | No ← spike absorbed |
| 3 | 100 ms | 152 ms | No |
| 4 | 320 ms | 202 ms | No |
| 5 | 350 ms | 246 ms | No |
| 6 | 380 ms | 290 ms | No |
| 7 | 400 ms | **323 ms** | **Yes** ← consistent degradation |

The EWMA only breaches after sustained degradation, not a one-off spike.

---

## What Does it Return?

```python
{
    "breached": True,
    "reason": "latency_p99_ms EWMA 323.1 > threshold 300.0",
    "metric": "latency_p99_ms",
    "ewma_value": 323.1,
    "threshold": 300.0
}
```

If no threshold is breached:
```python
{"breached": False, "reason": "all metrics within limits"}
```

---

## Why This Matters (From Task 1C Research)

The ARL-D²F paper from Hridya's research uses Brown's second-order smoothing for anomaly prediction — EWMA is essentially the first-order version of that. The trust-value paper uses sliding windows of 0.042-second detection intervals. We're applying the same mathematical principles but adjusted for our 1–2 second polling cycle.
