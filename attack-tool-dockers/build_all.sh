#!/bin/bash
# Build all 10 attack tool Docker images
set -e

cd "$(dirname "$0")"

TOOLS=(ab rudy torshammer hulk-go hulk-python pyloris slowloris goldeneye hoic loic)

for tool in "${TOOLS[@]}"; do
    echo "Building ${tool}..."
    docker build -t "arjunr2403/${tool}:latest" "${tool}/"
    echo ""
done

echo "All 10 images built successfully!"
