# Step 3: Rate Governor (`rate_governor.py`)

## What is it?

The **Rate Governor** is the _valve_ of TVS. It decides **how many requests per second the flood tools are currently allowed to send**. It's a state machine with three states.

---

## The State Machine

```
            System healthy            Threshold breached
  ┌──────────────┐          ┌─────────────────────┐
  │   RAMPING    ├─────────►│   AT_THRESHOLD      │
  │  rate += 10  │          │  rate = frozen       │◄──── manual override
  └──────────────┘          └─────────┬───────────┘
         ▲                            │
         │  system recovers           │ sustained breach
         │                           ▼
         │              ┌─────────────────────┐
         └──────────────┤      REDUCING       │
                        │  rate -= 20         │
                        └─────────────────────┘
```

### RAMPING
- Default state at startup
- Every cycle: `allowed_rate += step_up` (e.g., +10 RPS)
- Capped at `max_rps` from config
- Means: "target is healthy, keep increasing load"

### AT_THRESHOLD
- Entered when ThresholdEvaluator returns `breached: True`
- `allowed_rate` is **frozen** — not increased, not decreased
- Means: "we found the degradation boundary, hover here"

### REDUCING
- Entered after 3 consecutive `AT_THRESHOLD` cycles (sustained breach)
- `allowed_rate -= step_down` (e.g., -20 RPS)
- Allows the target to recover
- After 5 cycles below threshold, transitions back to RAMPING

---

## Why a State Machine?

From the Task 1C research on ARL-D²F and the closed-loop adaptive controller paper:
- The closed-loop adaptive controller paper showed that **open-loop rate limiting produces steady-state error** — you need explicit states to eliminate that error.
- A simple `if breached: stop` approach is fragile. A state machine gives clear, documented behaviour for every condition.

---

## Thread Safety

The `allowed_rate` and `state` properties are read by the API server (from the HTTP handler thread) and written by the control loop (from the main thread). We use a `threading.Lock()` to prevent race conditions.
