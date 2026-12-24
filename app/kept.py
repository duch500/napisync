"""Texts of embedded subtitles that were already read from a film, in the app's own folder (cache/subs).

Only a cache: anything here may be deleted at any time. A film that changed (size or time) gets new names."""
import hashlib
import logging
import os
import shutil
import time

from . import db, subs

log = logging.getLogger("subarr.kept")
MAX_BYTES = 200 * 1024 * 1024
FREE = 300 * 1024 * 1024       # what copies for convenience leave free: the database and the originals need it more


def room():
    """May something that can be made again be kept on the disk with Napisync's own data?"""
    try:
        return shutil.disk_usage(db.CONFIG_DIR).free > FREE
    except OSError:
        return False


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
    if not data or len(data) > subs.MAX_BYTES or not room():
        return
    try:
        os.makedirs(root(), exist_ok=True)
        p = _name(path, n, fmt)
        with open(p + ".tmp", "wb") as f:
            f.write(data)
        os.replace(p + ".tmp", p)
    except OSError as e:        # a full disk must not stop a check
        log.warning("couldn't keep a subtitle: %s", e)


def forget_covers(app, item_id):
    """The pictures of a title whose number means another one now."""
    for picture in ("poster", "fanart"):
        try:
            os.remove(os.path.join(db.CONFIG_DIR, "cache", "posters", f"{app}-{int(item_id)}-{picture}.jpg"))
        except OSError:
            pass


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
