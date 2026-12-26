"""Database versions: a copy before every change, all or nothing (B21), results split by language.

Run:  python -m tests.test_migrations
"""
import json
import os
import sqlite3
import tempfile

from tests import helpers as T
from tests.helpers import check, db

from app import languages, results, settings


def fresh(tag):
    """Point the app at an empty folder."""
    if db._conn:
        db._conn.close()
    db._conn = None
    db.CONFIG_DIR = tempfile.mkdtemp(prefix=f"napisync-db-{tag}-")
    db.DB_PATH = os.path.join(db.CONFIG_DIR, "subarr.db")
    return db.DB_PATH


def old_database(path, language="pol"):
    """What 0.1.0 leaves behind: the first tables, the added columns, no version."""
    c = sqlite3.connect(path)
    c.executescript(db.SCHEMA)
    for col in ("ep_ids TEXT", "ep_title TEXT", "tidy_sig TEXT", "tidy_ts REAL", "extras INTEGER", "names TEXT"):
        c.execute(f"ALTER TABLE files ADD COLUMN {col}")
    c.execute("ALTER TABLE items ADD COLUMN words TEXT")
    c.execute("ALTER TABLE items ADD COLUMN anime INTEGER")
    c.execute("INSERT INTO settings VALUES ('subtitle_language', ?)", (json.dumps(language),))
    c.execute("INSERT INTO settings VALUES ('dry_run', 'true')")
    c.execute("INSERT INTO items (app, item_id, title, path, enabled) VALUES ('radarr', 1, 'Zażółć', '/data/x', 1)")
    for n, status, lang in ((1, "in_sync", "pol"), (2, "ignored", None), (3, "unchecked", None), (4, "out_of_sync", "eng")):
        c.execute("INSERT INTO files (app, file_id, item_id, path, sig, status, detail, source) VALUES ('radarr',?,1,?,'s',?,?,?)",
                  (n, f"/data/x/{n}.mkv", status, f"d{n}", json.dumps({"kind": "sidecar", "lang": lang}) if lang else None))
    c.execute("INSERT INTO changes (app, file_id, kind, path) VALUES ('radarr', 1, 'retime', '/data/x/1.srt')")
    c.commit()
    c.close()


def copies():
    d = os.path.join(db.CONFIG_DIR, "backups")
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def dump(path):
    c = sqlite3.connect(path)
    try:
        return list(c.iterdump())
    finally:
        c.close()


# ------------------------------------------------------------------ a new database
fresh("new")
db.q("SELECT 1 FROM results")
check(db.q1("PRAGMA user_version")["user_version"] == len(db.MIGRATIONS), "a new database has the newest version")
check(copies() == [], "nothing to copy yet")

# ------------------------------------------------------------------ one from 0.1.0
p = fresh("old")
old_database(p)
was = dump(p)
rows = {r["file_id"]: r for r in db.q("SELECT * FROM results")}
settings.keep_polish()        # what the start of the program does next
check(len(copies()) == 1 and copies()[0].startswith("przed-migracja-v0-"), f"a copy was made first -> {copies()}")
check(dump(os.path.join(db.CONFIG_DIR, "backups", copies()[0])) == was, "the copy holds exactly the old database")
check({n: (r["lang"], r["status"]) for n, r in rows.items()} == {1: ("pol", "in_sync"), 2: ("pol", "ignored"), 4: ("eng", "out_of_sync")},
      f"old results belong to the language that was checked -> { {n: r['lang'] for n, r in rows.items()} }")
check(all(r["sig"] is None for r in rows.values()), "they are measured again at their next turn: the limits changed")
check(db.q1("SELECT title FROM items")["title"] == "Zażółć" and len(db.q("SELECT * FROM changes")) == 1
      and len(db.q("SELECT * FROM files")) == 4 and settings.get("dry_run") is True, "titles, history and settings are kept")
check(db.q1("SELECT kind, status, undo_of FROM changes") == {"kind": "retime", "status": "active", "undo_of": None}
      and not db.q("SELECT * FROM planned"), "old changes stay in the history")
check(languages.wanted() == ["pol", "eng"], "Polish and English are checked from now on")
check(results.rows("radarr", 1)["eng"]["status"] == "unchecked", "the other language counts as not checked")
db._conn.close()
db._conn = None
db.q("SELECT 1")
check(len(copies()) == 1, "the next start changes nothing and makes no copy")
db.x("DELETE FROM files WHERE file_id=1")
check(not db.q("SELECT * FROM results WHERE file_id=1"), "a file that is gone takes its results with it")
for i in range(9):
    open(os.path.join(db.CONFIG_DIR, "backups", f"subarr-2026010{i}.db"), "w").close()
db.backup()
check(len([f for f in copies() if f.startswith("subarr-")]) == 7 and copies()[0].startswith("przed-migracja"),
      "the nightly copies rotate, the one from before the migration stays")

# ------------------------------------------------------------------ one from 0.2.0
p = fresh("v2")
real = db.MIGRATIONS
db.MIGRATIONS = real[:2]
db.x("INSERT INTO files (app, file_id, item_id, path) VALUES ('radarr', 7, 1, '/data/x/7.mkv')")
results.put("radarr", 7, "pol", status="in_sync", sig="s", detail="zażółć")
db.x("INSERT INTO changes (app, file_id, kind, path) VALUES ('radarr', 7, 'retime', '/data/x/7.pl.srt')")
db._conn.close()
db._conn, db.MIGRATIONS = None, real
r = db.q1("SELECT * FROM results WHERE file_id=7")
check(copies() and copies()[0].startswith("przed-migracja-v2-") and r["sig"] == "s" and r["detail"] == "zażółć"
      and len(db.q("SELECT * FROM changes")) == 1, f"0.2.0 -> 0.3.0: copied first, results stay valid -> {copies()}")
db.x("INSERT INTO planned (app, file_id, lang) VALUES ('radarr', 7, 'pol')")
db.x("DELETE FROM files WHERE file_id=7")
check(not db.q("SELECT * FROM planned"), "a file that is gone takes its planned fix with it")

# ------------------------------------------------------------------ one from 0.3.x
p = fresh("v3")
db.MIGRATIONS = real[:3]
db.x("INSERT INTO files (app, file_id, item_id, path) VALUES ('radarr', 7, 1, '/data/x/7.mkv')")
results.put("radarr", 7, "pol", status="in_sync", sig="s", detail="zażółć")
db.x("INSERT INTO changes (app, file_id, kind, path) VALUES ('radarr', 7, 'retime', '/data/x/7.pl.srt')")
db.x("INSERT INTO planned (app, file_id, lang, detail) VALUES ('radarr', 7, 'pol', 'x')")
db._conn.close()
db._conn = None
was = dump(p)
db.MIGRATIONS = real
r = db.q1("SELECT * FROM results WHERE file_id=7")
check(len(copies()) == 1 and copies()[0].startswith("przed-migracja-v3-") and dump(os.path.join(db.CONFIG_DIR, "backups", copies()[0])) == was,
      f"0.3.x -> 0.4.0: an exact copy first -> {copies()}")
check(r["sig"] == "s" and r["detail"] == "zażółć" and db.q1("SELECT kind, seen FROM changes") == {"kind": "retime", "seen": 0}
      and db.q1("SELECT detail, args FROM planned") == {"detail": "x", "args": None}, "results, history and planned fixes stay")

# ------------------------------------------------------------------ one from 1.0.x: captions get a language and can be ignored
p = fresh("v6")
db.MIGRATIONS = real[:6]
db.x("INSERT INTO files (app, file_id, item_id, path) VALUES ('radarr', 7, 1, '/data/x/7.mkv')")
results.put("radarr", 7, "pol", status="in_sync", sig="s")
db._conn.close()
db._conn, db.MIGRATIONS = None, real
db.x("INSERT INTO guarded (app, file_id, lang, sha) VALUES ('radarr', 7, 'pol', 'x')")
check(copies() and copies()[0].startswith("przed-migracja-v6-") and db.q1("SELECT sig FROM results WHERE file_id=7")["sig"] == "s", "1.1.0 -> 1.1.1: copied first, results stay valid")
db.x("DELETE FROM files WHERE file_id=7")
check(not db.q("SELECT * FROM guarded"), "a file that is gone isn't guarded any more")

p = fresh("v5")
db.MIGRATIONS = real[:5]
db.x("INSERT INTO files (app, file_id, item_id, path, cc, cc_sig) VALUES ('radarr', 7, 1, '/data/x/7.mkv', 1, '5:6')")
db._conn.close()
db._conn = None
was = dump(p)
db.MIGRATIONS = real
r = db.q1("SELECT * FROM files WHERE file_id=7")
check(copies()[0].startswith("przed-migracja-v5-") and dump(os.path.join(db.CONFIG_DIR, "backups", copies()[0])) == was, f"1.0.x -> 1.1: an exact copy first -> {copies()}")
check((r["cc"], r["cc_sig"], r["cc_langs"], r["cc_ignored"]) == (1, "5:6", None, None) and len(db.q("SELECT 1 FROM files WHERE " + db.CC_SHOWN)) == 1,
      "captions found before are still there, not ignored, their language not known yet")

p = fresh("eng")
old_database(p, "eng")
settings.keep_polish()
check(languages.wanted() == ["pol", "eng"], "English was the single choice: now it's Polish and English too")

# ------------------------------------------------------------------ something goes wrong
p = fresh("broken")
old_database(p)
was, real = dump(p), db.MIGRATIONS


def half_way(c):
    real[1](c)
    raise sqlite3.OperationalError("disk full")


db.MIGRATIONS = (real[0], half_way)
try:
    db.q("SELECT 1")
    check(False, "a failed migration went unnoticed")
except db.MigrationError as e:
    check("copy from before the migration" in str(e), f"a failed migration stops the start -> {e}")
c = sqlite3.connect(p)
check(not c.execute("SELECT 1 FROM sqlite_master WHERE name='results'").fetchone() and
      c.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 4, "...and leaves nothing half done")
c.close()
folder, last = os.path.join(db.CONFIG_DIR, "backups"), ""
old = os.path.join(folder, "przed-migracja-v1-20200101-000000.db")
with open(old, "w") as fh:
    fh.write("months ago")
os.utime(old, (1e9, 1e9))
for _ in range(5):          # a container that starts over and over
    db._conn = None
    try:
        db.q("SELECT 1")
    except db.MigrationError as e:
        last = str(e)
mine = [f for f in copies() if f.startswith("przed-migracja-")]
named = last.rsplit(": ", 1)[1].strip()
check(len(mine) <= 4 and os.path.exists(named) and os.path.exists(old) and os.path.getmtime(named) > 1e9 + 1, f"failing again and again doesn't fill the disk, and the copy it names is today's -> {mine}, {os.path.basename(named)}")
db.MIGRATIONS = real
check(len(db.q("SELECT * FROM results")) == 3, "the next start tries again and succeeds")

p = fresh("newer")
c = sqlite3.connect(p)
c.executescript(db.SCHEMA + "PRAGMA user_version=99;")
c.close()
try:
    db.q("SELECT 1")
    check(False, "a newer database was opened")
except db.MigrationError as e:
    check("newer version" in str(e), f"a database from a newer version isn't touched -> {e}")

T.done()
