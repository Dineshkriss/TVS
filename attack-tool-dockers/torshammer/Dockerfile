FROM python:2.7

RUN useradd -m appuser

WORKDIR /opt/torshammer

COPY src/ .

RUN chmod +x torshammer.py

USER appuser

ENTRYPOINT ["python", "torshammer.py"]
CMD ["--help"]
