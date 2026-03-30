# ---- Builder Stage ----
FROM alpine:3.19 AS builder

RUN apk add --no-cache git

# Clone the GoldenEye repository
RUN git clone https://github.com/jseidl/GoldenEye.git /tmp/goldeneye

# ---- Runtime Stage ----
FROM python:3.11-slim

# Install pycurl via apt (pre‑compiled, no build tools needed)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        python3-pycurl \
        && rm -rf /var/lib/apt/lists/*

# Create a non‑root user
RUN useradd -m appuser
USER appuser

# Copy the GoldenEye source from builder
COPY --from=builder --chown=appuser:appuser /tmp/goldeneye /app

WORKDIR /app
ENTRYPOINT ["python", "goldeneye.py"]
CMD ["--help"]
