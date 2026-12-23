"""Texts of embedded subtitles that were already read from a film, in the app's own folder (cache/subs).

Only a cache: anything here may be deleted at any time. A film that changed (size or time) gets new names."""
import hashlib
import logging
import os
import time

from . import db

log = logging.getLogger("subarr.kept")
MAX_BYTES = 200 * 1024 * 1024


def root():
    return os.path.join(db.CONFIG_DIR, "cache", "subs")


def _name(path, n, fmt):
    st = os.stat(path)
    return os.path.join(root(), hashlib.sha256(f"{path}|{st.st_size}|{st.st_mtime_ns}|{n}|{fmt}".encode(errors="surrogateescape")).hexdigest())


def get(path, n, fmt):
    try:
        with open(_name(path, n, fmt), "rb") as f:
            return f.read()
    except OSError:
        return None


def put(path, n, fmt, data):
    if not data:
        return
    try:
        os.makedirs(root(), exist_ok=True)
        p = _name(path, n, fmt)
        with open(p + ".tmp", "wb") as f:
            f.write(data)
        os.replace(p + ".tmp", p)
    except OSError as e:        # a full disk must not stop a check
        log.warning("couldn't keep a subtitle: %s", e)


def prune(days):
    """Drop what's older than that, and the oldest beyond MAX_BYTES."""
    try:
        there = sorted(((e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(root())), reverse=True)
    except OSError:
        return
    room = MAX_BYTES
    for when, size, p in there:
        room -= size
        if room < 0 or time.time() - when > 86400 * days:
            try:
                os.remove(p)
            except OSError:
                pass
