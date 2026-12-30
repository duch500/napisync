# Pinned; Dependabot moves it on. The packages of Debian itself are brought up to date below.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
LABEL org.opencontainers.image.authors="duch500, Jetring1992 (Subarr)" \
      org.opencontainers.image.vendor="duch500" \
      org.opencontainers.image.title="Napisync" \
      org.opencontainers.image.source="https://github.com/duch500/napisync" \
      org.opencontainers.image.licenses="GPL-3.0"

# Whisper model baked into the image so it works without internet. Others download once on first use.
ARG WHISPER_MODEL=small

ENV PYTHONDONTWRITEBYTECODE=1 \
    MALLOC_ARENA_MAX=2 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SUBARR_CONFIG=/config \
    WHISPER_MODEL_DIR=/opt/whisper \
    HF_HOME=/tmp/hf \
    XDG_CACHE_HOME=/tmp/.cache \
    HF_HUB_DISABLE_TELEMETRY=1 \
    PUID=99 \
    PGID=100 \
    PORT=6464

RUN apt-get update \
 && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends ffmpeg tini \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --require-hashes -r requirements.txt

COPY app/models.py /tmp/models.py
# "base" listens to whole films (app/heard.py)
RUN python /tmp/models.py "${WHISPER_MODEL}" /opt/whisper \
 && python /tmp/models.py base /opt/whisper \
 && chmod -R a+rX /opt/whisper

COPY LICENSE THIRD-PARTY.md ./
COPY app ./app
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

VOLUME /config
EXPOSE 6464

HEALTHCHECK --interval=60s --timeout=5s --start-period=30s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','6464'), timeout=4)" || exit 1

ENTRYPOINT ["/usr/bin/tini", "--", "/entrypoint.sh"]
