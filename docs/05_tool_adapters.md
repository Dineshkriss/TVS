# Step 5: Tool Adapters (`load_generators/`)

## What Are Adapters?

Each flood tool has different ways to control its rate at runtime. An **adapter** is a thin Python wrapper that:
1. Polls `GET /rate` on the TVS API every few seconds
2. Translates the returned `allowed_rate` into the tool's native knobs
3. Adjusts the tool accordingly

---

## Why Not Just Stop and Restart the Tool?

Stopping the tool resets TCP connections and causes a cold-start spike — the WAF sees a burst instead of a controlled ramp. Adapters adjust the running tool **in-place**, keeping the experiment smooth.

---

## Adapter Strategies Per Tool

| Tool | Rate Control Method |
|---|---|
| **Locust** | Locust has a REST API at `:8089`. We `POST /swarm` with updated `spawn_rate` |
| **k6** | k6 doesn't have a live API — we use its `--env` flag to pass rate; adapter restarts k6 only on rate change |
| **wrk** | wrk has no API either — adapter adjusts thread/connection count and restarts when rate changes significantly |

---

## Polling Frequency

Adapters poll `/rate` every **5 seconds** by default. This is deliberately slower than TVS's internal 2-second cycle to avoid hammering the API unnecessarily — TVS does the hard work.

---

## Testing Without TVS Running

All load_generators have a `--dry-run` flag that prints what they *would* send to the tool without actually running it — great for development and demos.
