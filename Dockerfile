# TinyASR (Telegram, Apache-2.0): a second, small speech recognizer for checking (Settings > Whisper > Engine).
# Built from a pinned commit; every model file is checked against its SHA-256. The library picks AVX2 etc. at run time.
FROM rust:1.101-slim-trixie@sha256:80ef3a39857119e38e07dec5b547e64e0834a0454a94786fd3b4addf82d18f97 AS tinyasr
ARG TINYASR_COMMIT=82df8aaa266baacd80f54f80459028dd24e55b31
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git init -q . \
 && git remote add origin https://github.com/dkaraush/tinyasr.git \
 && git fetch -q --depth 1 --filter=blob:none origin "${TINYASR_COMMIT}" \
 && git sparse-checkout set --no-cone '/*' '!/models/*' '!/web/*' '/models/en-es-it-pt.tzf.gz' '/models/pl-cs-sk.tzf.gz' \
      '/models/tinylid.bin.gz' '/models/silero_vad.onnx.gz' \
 && git checkout -q FETCH_HEAD \
 && printf '%s\n' \
      '7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20  models/en-es-it-pt.tzf.gz' \
      '571550b959e5214de3d8426db75cf108eda63bb532795200c32f0838fbb91849  models/pl-cs-sk.tzf.gz' \
      '3c5a84e8ef21c8245f07a9fe1f3ea2c0bf1366b2a2db7ecc26668d491ecf8e79  models/tinylid.bin.gz' \
      '4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13  models/silero_vad.onnx.gz' \
    | sha256sum -c - \
 && cargo rustc --release --offline --features c-api --lib --crate-type cdylib \
 && mkdir -p /out/models \
 && cp target/release/libtinyasr.so LICENSE /out/ \
 && for f in models/*.gz; do gunzip -c "$f" > "/out/models/$(basename "$f" .gz)"; done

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
    TINYASR_DIR=/opt/tinyasr \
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

COPY --from=tinyasr /out /opt/tinyasr
RUN chmod -R a+rX /opt/tinyasr

COPY LICENSE THIRD-PARTY.md ./
COPY app ./app
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

VOLUME /config
EXPOSE 6464

HEALTHCHECK --interval=60s --timeout=5s --start-period=30s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','6464'), timeout=4)" || exit 1

ENTRYPOINT ["/usr/bin/tini", "--", "/entrypoint.sh"]
