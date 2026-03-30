FROM ubuntu:20.04

ENV DEBIAN_FRONTEND=noninteractive

# Install dependencies for building hyenae
RUN apt-get update && apt-get install -y \
    build-essential \
    libpcap-dev \
    git \
    wget \
    && rm -rf /var/lib/apt/lists/*

# The source code for hyenae seems to only be available via source/git in most user environments
# We will download and compile a common version
RUN wget https://master.dl.sourceforge.net/project/hyenae/hyenae/Hyenae%200.36-1/hyenae-0.36-1_src.tar.gz && \
    tar -xzf hyenae-0.36-1_src.tar.gz && \
    cd hyenae-0.36-1_src && \
    ./configure && \
    make && \
    make install

WORKDIR /app

ENTRYPOINT ["hyenae"]
CMD ["-h"]
