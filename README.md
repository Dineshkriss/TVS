# DDOS Pipeline — Monolithic Feedback Controller

A closed-loop feedback controller for controlled DDoS flood testing. It features a **monolithic Docker image** that contains the controller and 8 of 10 attack tools, simplifying both manual and automated testing.

## Overview

The controller monitors target performance via Prometheus and automatically throttles attack tools using an AIMD (Additive Increase Multiplicative Decrease) rate governor.

### Supported Tools

| Tool | Type | Access in Monolith | Adapter |
|------|------|--------|---------|
| ApacheBench (ab) | HTTP Flood | `/usr/local/bin/ab` | `tool_adapters/ab_adapter.py` |
| RUDY | Slow POST | `/usr/local/bin/rudy` | `tool_adapters/rudy_adapter.py` |
| Torshammer | Slow POST | `/usr/local/bin/torshammer` | `tool_adapters/torshammer_adapter.py` |
| HULK (Go) | HTTP Flood | `/usr/local/bin/hulk-go` | `tool_adapters/hulk_go_adapter.py` |
| HULK (Python) | HTTP Flood | `/usr/local/bin/hulk-python` | `tool_adapters/hulk_python_adapter.py` |
| Slowloris | Slow Headers | `/usr/local/bin/slowloris` | `tool_adapters/slowloris_adapter.py` |
| GoldenEye | HTTP Flood | `/usr/local/bin/goldeneye` | `tool_adapters/goldeneye_adapter.py` |
| PyLoris | Slowloris | `/usr/local/bin/pyloris` | `tool_adapters/pyloris_adapter.py` |
| HOIC | HTTP Flood | Docker container only | `tool_adapters/hoic_adapter.py` |
| LOIC | TCP/UDP/HTTP | Docker container only | `tool_adapters/loic_adapter.py` |

## Quick Start

### 1. Start the monolithic stack
```bash
docker compose up -d
```
This starts: Nginx Target (`:8080`), Prometheus (`:9090`), Grafana (`:3000`), and the **Monolithic Controller** (`:8000`).

### 2. Run an automated test of all tools
```bash
# Exec into the controller container
docker exec -it task2-controller bash

# Run the test runner (uses --no-docker for all tools inside)
python3 run_tests.py --simulate
```

### 3. Test a single tool manually
```bash
# From within the controller container:
python3 tool_adapters/ab_adapter.py --no-docker --target http://task2-target/ --rounds 1
```

## Dashboard & Results

- **Grafana**: [http://localhost:3000](http://localhost:3000) (admin/admin)
- **JSON Results**: Generated at `results/experiment_results.json` after tests run.
- **Prometheus Metrics**: Controller exposes `/metrics` with per-tool telemetry.

## API Reference

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/rate` | GET | Current allowed rate + controller state |
| `/report` | POST | Submit tool telemetry |
| `/results` | GET | All tool reports as JSON |
| `/results/export` | GET | Save results to disk |

## Project Structure

```text
├── api_service/              # FastAPI controller core
├── metrics_collector/        # Prometheus polling logic
├── rate_governor/            # AIMD governance
├── threshold_evaluator/      # Degradation detection (Static/Adaptive)
├── tool_adapters/            # Python wrappers for tools (support --no-docker)
├── attack-tool-dockers/      # Build contexts for all 10 tools
├── grafana/                  # Dashboard and provisioning configs
├── results/                  # Auto-generated experiment logs
├── run_tests.py              # Automated test orchestration
├── Dockerfile                # Monolithic build (Bullseye + 8 tools)
└── docker-compose.yml        # Orchestration (Target + Controller + Monitoring)
```

## Testing & Verification

Run the full unit test suite:
```bash
python3 -m pytest tests/ -v
```
All 40 tests cover API reliability, rate logic, and threshold accuracy.
