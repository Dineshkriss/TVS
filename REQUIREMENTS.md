# Requirements — Threshold & Valve Service (TVS)

This document lists everything you need installed before running TVS.

---

## 1. System Requirements

| Requirement | Version | Notes |
|---|---|---|
| **OS** | Linux (Arch, Ubuntu, Debian) | Tested on Arch |
| **Python** | 3.10 or higher | Check: `python3 --version` |
| **pip** | Latest | Check: `pip --version` |

---

## 2. Python Dependencies

All Python packages are installed inside a **virtual environment** (`venv/`).  
This is required on Arch Linux since global pip installs are restricted.

```bash
# From inside the TVS/ directory:
python3 -m venv venv
source venv/bin/activate
pip install fastapi uvicorn requests pyyaml
```

| Package | Version | Purpose |
|---|---|---|
| `fastapi` | ≥ 0.100 | Builds the control REST API |
| `uvicorn` | ≥ 0.22 | ASGI server to run FastAPI |
| `requests` | ≥ 2.28 | HTTP calls to Prometheus query API |
| `pyyaml` | ≥ 6.0 | Reads `config.yaml` |

---

## 3. External Services

### Prometheus

TVS queries metrics from a running Prometheus instance.

**Option A — Docker (recommended):**

```bash
docker run -d \
  -p 9090:9090 \
  --name prometheus \
  -v /path/to/prometheus.yml:/etc/prometheus/prometheus.yml \
  prom/prometheus
```

**Option B — Native (Arch):**

```bash
sudo pacman -S prometheus
sudo systemctl enable --now prometheus
```

Prometheus UI: http://localhost:9090

---

### Optional: Flood Tools (for load_generators)

Install only the tools you plan to use:

| Tool | Install |
|---|---|
| **Locust** | `pip install locust` (inside venv) |
| **k6** | `sudo pacman -S k6` or download from https://k6.io |
| **wrk** | `sudo pacman -S wrk` |

---

## 4. Activate the venv Before Every Session

```bash
cd /home/radkriss/Documents/Work/DDoS_Works/TVS
source venv/bin/activate
```

Your terminal prompt will show `(venv)` to confirm it is active.

To deactivate: `deactivate`

---

## 5. Verify Everything Works

```bash
# With venv active:
python -c "import fastapi, uvicorn, requests, yaml; print('All OK')"
```

Expected output: `All OK`
