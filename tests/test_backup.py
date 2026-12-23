"""The nightly copy of the database (B45): checked before it counts, and good enough to go back to.

Run:  python -m tests.test_backup
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

from tests import helpers as T
from tests.helpers import check, db, engine, settings

FOLDER = os.path.join(T.CFG, "backups")


def copies():
    return sorted(os.listdir(FOLDER)) if os.path.isdir(FOLDER) else []


def readable(path):
    """The number of films in this copy, or None when it's no use."""
    c = sqlite3.connect(path)
    try:
        if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            return None
        return c.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    except sqlite3.Error:
        return None
    finally:
        c.close()


class Broken:
    """The database, but copying it goes wrong halfway."""

    def __init__(self, real, how):
        self.real, self.how = real, how

    def __getattr__(self, name):
        return getattr(self.real, name)

    def backup(self, dest, **_kw):
        if self.how == "damaged":
            self.real.backup(dest)
            dest.execute("PRAGMA writable_schema=ON")
            dest.execute("UPDATE sqlite_master SET rootpage=999999 WHERE name='files_status'")
            dest.commit()
            return
        dest.execute("CREATE TABLE half (x)")
        dest.commit()
        raise sqlite3.OperationalError("disk I/O error")


for n in (1, 2, 3):
    T.movie(n, f"{T.MEDIA}/m{n}/F.mkv", status="in_sync")
db.x("INSERT INTO changes (app, item_id, file_id, kind, path, ts, status, lang) VALUES ('radarr',1,1,'retime','x.srt',?,'active','pol')", (time.time(),))
settings.set("subtitle_language", "pol")
os.makedirs(FOLDER, exist_ok=True)
for day in range(10, 18):
    db.backup()
    shutil.copy(os.path.join(FOLDER, time.strftime("subarr-%Y%m%d.db")), os.path.join(FOLDER, f"subarr-202001{day}.db"))
today = os.path.join(FOLDER, time.strftime("subarr-%Y%m%d.db"))
check(readable(today) == 3, "a copy is made, and it can be read")
db.backup()
check(len([n for n in copies() if n.startswith("subarr-")]) == 7, f"the last seven stay -> {copies()}")

before, real = copies(), db.conn
for how in ("interrupted", "damaged"):
    db.conn = lambda how=how: Broken(real(), how)
    failed = None
    try:
        db.backup()
    except Exception as e:  # noqa: BLE001
        failed = e
    db.conn = real
    check(failed is not None, f"{how}: said so -> {failed}")
    check(readable(today) == 3, f"{how}: today's good copy wasn't spoilt")
    check(copies() == before, f"{how}: nothing that looks like a copy is left, no old one is gone")

# ------------------------------------------------------------------ the scheduler
if hasattr(engine, "look_after_copy"):
    settings.set("last_backup", 0)
    db.conn = lambda: Broken(real(), "interrupted")
    for _ in range(3):
        engine.look_after_copy()
    db.conn = real
    said = db.q("SELECT * FROM activity WHERE title LIKE '%database copy%'")
    check(len(said) == 1 and not settings.get("last_backup"), f"a failed copy is in Activity, once and not every minute -> {[r['title'] for r in said]}")
    engine.next_copy = 0
    engine.look_after_copy()
    check(settings.get("last_backup") > time.time() - 60, "the next try works and counts")
else:
    check(False, "a failed copy is reported")

# ------------------------------------------------------------------ going back to a copy
data = tempfile.mkdtemp(prefix="napisync-restored-")
shutil.copy(today, os.path.join(data, "subarr.db"))
code = ("import json; from fastapi.testclient import TestClient; from app import db, results; from app.main import app; c = TestClient(app); "
        "print(json.dumps([c.get('/api/health').status_code, results.tally(), len(db.q('SELECT * FROM changes'))]))")
r = subprocess.run([sys.executable, "-c", code], env={**os.environ, "SUBARR_CONFIG": data}, capture_output=True, text=True)
check(r.returncode == 0 and json.loads(r.stdout.splitlines()[-1]) == [200, {"in_sync": 3}, 1],
      f"Napisync starts from the copy with the same results and history -> {r.stdout.splitlines()[-1:]} {r.stderr[-200:] if r.returncode else ''}")
T.done()
