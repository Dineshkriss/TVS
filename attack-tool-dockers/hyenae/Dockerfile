FROM ubuntu:20.04

ENV DEBIAN_FRONTEND=noninteractive

# Install dependencies for building hyenae
RUN apt-get update && apt-get install -y \
    build-essential \
    libpcap-dev \
    git \
    wget \
    && rm -rf /var/lib/apt/lists/*

# The source code for hyenae-ng from github
RUN git clone https://github.com/r-richter/hyenae-ng.git /app/hyenae-ng && \
    cd /app/hyenae-ng && \
    make all && \
    cp hyenae-ng /usr/local/bin/hyenae

WORKDIR /app

ENTRYPOINT ["hyenae"]
CMD ["-h"]
