FROM python:3.12-slim

RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends git \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth=1 https://github.com/iamaamir/ihulk.py.git /opt/ihulk

RUN groupadd --gid 1001 appuser \
    && useradd --uid 1001 --gid 1001 --no-create-home --shell /usr/sbin/nologin appuser
RUN chmod -R 555 /opt/ihulk

USER appuser
ENTRYPOINT ["python3", "/opt/ihulk/src/ihulk.py"]
