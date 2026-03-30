"""
Configuration parameters for the feedback controller.

All tunable constants are centralised here so they can be adjusted
without touching application logic.
"""

import os

# ── Prometheus ────────────────────────────────────────────────────────
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "5"))          # seconds

# ── AIMD Rate Governor ───────────────────────────────────────────────
START_RATE   = int(os.getenv("START_RATE", "5"))
INCREASE_STEP = int(os.getenv("INCREASE_STEP", "2"))
MAX_RATE     = int(os.getenv("MAX_RATE", "200"))
MIN_RATE     = int(os.getenv("MIN_RATE", "1"))
MULTIPLICATIVE_DECREASE = float(os.getenv("MULT_DECREASE", "0.5"))

# ── Static Thresholds ────────────────────────────────────────────────
LATENCY_MULTIPLIER = float(os.getenv("LATENCY_MULT", "2.0"))  # p95 > 2× baseline
ERROR_RATE_THRESHOLD = float(os.getenv("ERROR_THRESH", "0.05"))  # 5 %
TIMEOUT_RATE_THRESHOLD = float(os.getenv("TIMEOUT_THRESH", "0.02"))  # 2 %
CPU_THRESHOLD = float(os.getenv("CPU_THRESH", "85.0"))           # 85 %
MAX_WORKING_LATENCY = float(os.getenv("MAX_WORKING_LATENCY", "2.0")) # Absolute maximum p95 latency in seconds

# ── Adaptive / EWMA ─────────────────────────────────────────────────
EWMA_ALPHA = float(os.getenv("EWMA_ALPHA", "0.3"))
DEVIATION_FACTOR = float(os.getenv("DEVIATION_FACTOR", "1.5"))
SLIDING_WINDOW_SIZE = int(os.getenv("SLIDING_WINDOW", "20"))

# ── Calibration ──────────────────────────────────────────────────────
CALIBRATION_SAMPLES = int(os.getenv("CALIBRATION_SAMPLES", "5"))

# ── Controller API ───────────────────────────────────────────────────
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))
