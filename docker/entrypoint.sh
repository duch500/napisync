#!/bin/sh
# Start as root only long enough to fix /config ownership, then drop to PUID:PGID.
# If the container is already started as a normal user (compose `user:`), just run.
set -e

CMD="python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-6464} --no-server-header --http app.serve:Patient --backlog 100 --timeout-graceful-shutdown 5"

# caches (Whisper/onnx/etc.) go to the tmpfs, never into /config
export XDG_CACHE_HOME=/tmp/.cache HF_HOME=/tmp/hf
mkdir -p /tmp/.cache /tmp/hf 2>/dev/null || true

if [ "$(id -u)" = "0" ]; then
  mkdir -p /config
  # Fix ownership where needed, but never refuse to start over it: with all capabilities dropped,
  # root can't read folders it doesn't own (e.g. an old /config/.cache).
  chown -h "${PUID}:${PGID}" /config 2>/dev/null || true
  find /config -xdev \( ! -user "${PUID}" -o ! -group "${PGID}" \) -exec chown -h "${PUID}:${PGID}" {} + 2>/dev/null || true
  chown "${PUID}:${PGID}" /tmp/.cache /tmp/hf 2>/dev/null || true
  export HOME=/tmp      # nothing that lies in /config is ever taken for somebody's settings
  exec setpriv --reuid="${PUID}" --regid="${PGID}" --clear-groups --no-new-privs $CMD
fi

exec $CMD
