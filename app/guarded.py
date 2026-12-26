"""Subtitles that are good, by your word: Napisync keeps a copy and notices when another program changes them ("Guard").

Bazarr looks for better subtitles for up to 30 days and may shift what it downloads, without asking whether somebody has corrected the
file. Nothing is brought back by itself: the page and a notification say what happened, and one click restores the good version.

The copies lie in the app's own folder (guarded/<checksum>.gz). Nothing here touches the library: see Engine.watch and writer.put_back."""
import gzip
import hashlib
import json
import logging
import os
import re
import time

from . import db

log = logging.getLogger("subarr.guarded")
GONE = "gone"           # as `seen`: the file isn't there any more
_NAME = re.compile(r"[0-9a-f]{64}\.gz")


def root():
    return os.path.join(db.CONFIG_DIR, "guarded")


def _place(checksum):
    return os.path.join(root(), f"{checksum}.gz")


def rows(app, file_id):
    return db.q("SELECT * FROM guarded WHERE app=? AND file_id=?", (app, file_id))


def get(app, file_id, lang):
    return db.q1("SELECT * FROM guarded WHERE app=? AND file_id=? AND lang=?", (app, file_id, lang))


def files():
    """[(app, file id)] of all that is guarded"""
    return [(r["app"], r["file_id"]) for r in db.q("SELECT DISTINCT app, file_id FROM guarded ORDER BY app, file_id")]


def keep(app, file_id, lang, path, data, film, seen, result=None, rated=False):
    """These bytes are the good version. film: the size of the video they belong to; result: what is known about them; rated: guarded
    because you said they fit, not by a click of its own."""
    checksum = hashlib.sha256(data).hexdigest()
    os.makedirs(root(), exist_ok=True)
    place = _place(checksum)
    if copy_of({"sha": checksum}) is None:
        with open(place + ".tmp", "wb") as f:
            f.write(gzip.compress(data, mtime=0))
            f.flush()
            os.fsync(f.fileno())
        os.replace(place + ".tmp", place)
    db.x("INSERT OR REPLACE INTO guarded (app, file_id, lang, path, sha, film, seen, result, rated, since) VALUES (?,?,?,?,?,?,?,?,?,?)",
         (app, file_id, lang, path, checksum, film, seen, json.dumps(result) if result else None, int(rated), time.time()))


def copy_of(row):
    """The good version, byte for byte, or None if the copy is gone or damaged."""
    try:
        with gzip.open(_place(row["sha"]), "rb") as f:
            data = f.read()
    except (OSError, EOFError, ValueError):
        return None
    return data if hashlib.sha256(data).hexdigest() == row["sha"] else None


def note(row, **kw):
    """Store part of a row."""
    db.x(f"UPDATE guarded SET {', '.join(f'{k}=?' for k in kw)} WHERE app=? AND file_id=? AND lang=?", (*kw.values(), row["app"], row["file_id"], row["lang"]))


def forget(app, file_ids, lang=None, rated=None):
    """Not guarded any more. rated: only those that are guarded because of your rating. Returns how many."""
    n = 0
    for fid in file_ids:
        for r in rows(app, fid):
            if lang in (None, r["lang"]) and (rated is None or bool(r["rated"]) == rated):
                db.x("DELETE FROM guarded WHERE app=? AND file_id=? AND lang=?", (app, fid, r["lang"]))
                n += 1
    return n


def swapped(app):
    """{title: how many of its guarded subtitles were changed by another program}"""
    return {r["item_id"]: r["n"] for r in db.q("SELECT f.item_id, COUNT(*) n FROM guarded g JOIN files f ON f.app=g.app AND f.file_id=g.file_id "
                                               "WHERE g.app=? AND g.swapped IS NOT NULL GROUP BY f.item_id", (app,))}


def prune():
    """Copies nobody needs. A young one may belong to a row that is just being written."""
    wanted = {f"{r['sha']}.gz" for r in db.q("SELECT sha FROM guarded")}
    try:
        there = [e for e in os.scandir(root()) if e.is_file(follow_symlinks=False)]
    except OSError:
        return
    for e in there:
        try:
            if e.name not in wanted and _NAME.fullmatch(e.name.removesuffix(".tmp")) and time.time() - e.stat().st_mtime > 3600:
                os.remove(e.path)
        except OSError as x:
            log.warning("couldn't delete a copy: %s", x)
