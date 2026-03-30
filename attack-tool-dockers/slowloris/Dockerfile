FROM python:3.12-slim

RUN groupadd --gid 1001 appuser \
    && useradd --uid 1001 --gid 1001 --no-create-home --shell /usr/sbin/nologin appuser

RUN pip install --no-cache-dir slowloris

USER appuser
ENTRYPOINT ["slowloris"]
