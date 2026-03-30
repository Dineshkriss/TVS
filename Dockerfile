# ── Builder Stage ─────────────────────────────────────────────────────
FROM golang:1.22-bullseye AS builder

RUN apt-get update && apt-get install -y git

# Build RUDY
RUN go install github.com/darkweak/rudy/cmd/rudy@latest

# Build HULK-GO
RUN git clone --depth=1 https://github.com/grafov/hulk.git /src/hulk && \
    cd /src/hulk && go build -o /hulk hulk.go

# ── Runtime Stage ─────────────────────────────────────────────────────
FROM python:3.11-slim-bullseye

# Install system dependencies
# - apache2-utils: for 'ab'
# - python2: for legacy tools (torshammer, pyloris)
RUN apt-get update && apt-get install -y --no-install-recommends \
    apache2-utils \
    git \
    curl \
    procps \
    python2 \
    python3-pycurl \
    perl \
    libwww-perl \
    build-essential \
    libpcap-dev \
    wget \
    hping3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir slowloris

# Copy binaries from builder
COPY --from=builder /go/bin/rudy /usr/local/bin/rudy
COPY --from=builder /hulk /usr/local/bin/hulk-go

# ── Install Tools ────────────────────────────────────────────────────
RUN mkdir -p /app/tools

# GoldenEye
RUN git clone --depth=1 https://github.com/jseidl/GoldenEye.git /app/tools/goldeneye \
    && echo '#!/bin/bash\npython3 /app/tools/goldeneye/goldeneye.py "$@"' > /usr/local/bin/goldeneye \
    && chmod +x /usr/local/bin/goldeneye

# HULK (Python)
RUN git clone --depth=1 https://github.com/iamaamir/ihulk.py.git /app/tools/hulk-python \
    && echo '#!/bin/bash\npython3 /app/tools/hulk-python/src/ihulk.py "$@"' > /usr/local/bin/hulk-python \
    && chmod +x /usr/local/bin/hulk-python

# Torshammer
COPY attack-tool-dockers/torshammer/src /app/tools/torshammer
RUN echo '#!/bin/bash\npython2 /app/tools/torshammer/torshammer.py "$@"' > /usr/local/bin/torshammer \
    && chmod +x /usr/local/bin/torshammer

# PyLoris
COPY attack-tool-dockers/pyloris/pyloris-3.2.zip /tmp/
RUN apt-get update && apt-get install -y unzip && \
    unzip -q /tmp/pyloris-3.2.zip -d /app/tools/ && \
    rm /tmp/pyloris-3.2.zip && \
    echo '#!/bin/bash\npython2 /app/tools/pyloris-3.2/httploris.py "$@"' > /usr/local/bin/pyloris \
    && chmod +x /usr/local/bin/pyloris \
    && apt-get purge -y unzip && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# DAVOSET
COPY attack-tool-dockers/davoset/DAVOSET /app/tools/davoset
RUN echo '#!/bin/bash\nperl /app/tools/davoset/davoset.pl "$@"' > /usr/local/bin/davoset \
    && chmod +x /usr/local/bin/davoset \
    && chmod +x /app/tools/davoset/davoset.pl

# Hyenae
RUN wget https://master.dl.sourceforge.net/project/hyenae/hyenae/Hyenae%200.36-1/hyenae-0.36-1_src.tar.gz -O /tmp/hyenae.tar.gz && \
    mkdir -p /app/tools/hyenae-src && tar -xzf /tmp/hyenae.tar.gz -C /app/tools/hyenae-src --strip-components=1 && \
    cd /app/tools/hyenae-src && ./configure && make && make install && \
    rm /tmp/hyenae.tar.gz

# XERXES
COPY attack-tool-dockers/xerxes/XERXES /app/tools/xerxes
RUN cd /app/tools/xerxes && gcc xerxes.c -o xerxes && \
    echo '#!/bin/bash\n/app/tools/xerxes/xerxes "$@"' > /usr/local/bin/xerxes \
    && chmod +x /usr/local/bin/xerxes

# ── Application Code ────────────────────────────────────────────────
COPY api_service/ api_service/
COPY metrics_collector/ metrics_collector/
COPY rate_governor/ rate_governor/
COPY threshold_evaluator/ threshold_evaluator/
COPY tool_adapters/ tool_adapters/

# Create results directory
RUN mkdir -p /app/results

# Expose controller port
EXPOSE 8000

# Default command
CMD ["uvicorn", "api_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
