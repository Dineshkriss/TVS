FROM debian:wheezy

# Wheezy is EOL; point to archive and bypass expired GPG
RUN printf 'deb http://archive.debian.org/debian wheezy main contrib non-free\n' \
    > /etc/apt/sources.list \
    && printf 'Acquire::Check-Valid-Until "false";\nAcquire::AllowInsecureRepositories "true";\nAcquire::AllowDowngradeToInsecureRepositories "true";\n' \
    > /etc/apt/apt.conf.d/99no-check-valid

RUN apt-get --force-yes update -qq \
    && apt-get --force-yes install -y --no-install-recommends python2.6 unzip \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/pyloris
COPY pyloris-3.2.zip .
RUN unzip -q pyloris-3.2.zip && rm pyloris-3.2.zip

RUN groupadd --gid 1001 appuser \
    && useradd --uid 1001 --gid 1001 --no-create-home --shell /bin/false appuser \
    && chown -R appuser:appuser /opt/pyloris \
    && chmod -R 550 /opt/pyloris

USER appuser
ENTRYPOINT ["python2.6", "/opt/pyloris/pyloris-3.2/httploris.py"]
