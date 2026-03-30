# ---- Builder Stage ----
FROM alpine:3.19 AS builder

RUN apk add --no-cache unzip file

# Copy the manually downloaded ZIP from the host
COPY HOIC.zip /tmp/HOIC.zip

# Verify it's really a ZIP archive
RUN file /tmp/HOIC.zip | grep -i "Zip archive" || (echo "ERROR: HOIC.zip is not a valid ZIP file" && exit 1)

# Extract the archive
RUN mkdir -p /tmp/extract && \
    unzip /tmp/HOIC.zip -d /tmp/extract

# Copy all extracted contents to /app (including hoic2.1.exe and support files)
RUN mkdir -p /tmp/hoic_app && \
    cp -r /tmp/extract/* /tmp/hoic_app/

# ---- Runtime Stage ----
FROM ubuntu:20.04

# Enable i386 architecture for wine32
RUN dpkg --add-architecture i386 && \
    apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        wine \
        wine32 \
        wine64 \
        x11-utils \
        && rm -rf /var/lib/apt/lists/*

# Create a non-root user
RUN useradd -m appuser
USER appuser

# Copy the entire HOIC application folder
COPY --from=builder --chown=appuser:appuser /tmp/hoic_app /app

WORKDIR /app
ENTRYPOINT ["wine", "hoic2.1.exe"]
CMD ["--help"]
