# ---- Builder Stage ----
FROM alpine:3.19 AS builder

RUN apk add --no-cache curl unzip

# Download the ZIP asset for version 2.9.9.99
RUN curl -L -o /tmp/LOIC.zip -f https://github.com/NewEraCracker/LOIC/releases/download/2.9.9.99/LOIC_2.9.9.99.zip

# Extract the ZIP
WORKDIR /tmp/extract
RUN unzip /tmp/LOIC.zip

# Find LOIC.exe and copy it to a predictable location
RUN find . -name "LOIC.exe" -exec cp {} /tmp/LOIC.exe \;

# ---- Runtime Stage ----
FROM mono:latest

# Create the appuser
RUN useradd -m appuser

# Copy the executable with correct ownership
COPY --from=builder --chown=appuser:appuser /tmp/LOIC.exe /app/LOIC.exe

# Ensure the /app directory is writable by appuser
USER appuser
WORKDIR /app

ENTRYPOINT ["mono", "/app/LOIC.exe"]
CMD ["--help"]
