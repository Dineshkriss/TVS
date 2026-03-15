# Step 6: Configuration & Manual Override

## The `config.yaml` File

Every tunable knob in TVS lives in `config.yaml`. You should **never** hardcode values in Python files — always read from config. This lets your team change thresholds between experiments without touching code.

### Key Settings to Tune

| Setting | Default | What to change it to |
|---|---|---|
| `prometheus.url` | `http://localhost:9090` | Your actual Prometheus URL |
| `prometheus.poll_interval_seconds` | `2` | Lower = more reactive, higher = smoother |
| `thresholds.latency_p99_ms` | `300.0` | Baseline healthy P99 for your target site |
| `thresholds.error_rate_rps` | `5.0` | How many 5xx/s is acceptable |
| `ewma.alpha` | `0.3` | Increase for faster reaction |
| `rate.step_up` | `10` | Larger = faster ramp-up |
| `rate.step_down` | `20` | Larger = faster recovery |
| `mode` | `"auto"` | Change to `"manual"` for manual-override experiments |

---

## Manual Override Mode

### Via API (runtime)

Lock the rate at any point during an experiment:
```bash
curl -X POST http://localhost:8000/override \
     -H "Content-Type: application/json" \
     -d '{"rate": 50}'
```

Unlock and resume auto:
```bash
curl -X DELETE http://localhost:8000/override
```

### Via config.yaml (before startup)

Start TVS permanently in manual mode at a fixed rate:
```yaml
mode: "manual"
manual_rate_rps: 50
```

---

## Finding Your Threshold

Before a real experiment, do a **baseline run**:

1. Set `mode: "mock"` in prometheus URL (use mock mode)
2. Start TVS and watch the `/status` endpoint
3. Note the EWMA latency at which your target starts returning 5xx errors
4. Set that latency as `thresholds.latency_p99_ms`
