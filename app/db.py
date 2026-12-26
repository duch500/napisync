"""SQLite storage. One connection shared across threads, guarded by a lock."""
import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

from .words import say

CONFIG_DIR = os.environ.get("SUBARR_CONFIG", "/config")
DB_PATH = os.path.join(CONFIG_DIR, "subarr.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw_hash TEXT);
CREATE TABLE IF NOT EXISTS items (
  app TEXT, item_id INTEGER, title TEXT, sort_title TEXT, year INTEGER, path TEXT,
  meta TEXT, enabled INTEGER DEFAULT 0, file_count INTEGER DEFAULT 0,
  summary TEXT DEFAULT '{}', state TEXT DEFAULT 'none', last_sync REAL,
  PRIMARY KEY (app, item_id));
CREATE TABLE IF NOT EXISTS files (
  app TEXT, file_id INTEGER, item_id INTEGER, label TEXT, season INTEGER, episode INTEGER,
  path TEXT, size INTEGER, audio TEXT, arr_subs TEXT,
  sig TEXT, status TEXT DEFAULT 'unchecked', detail TEXT, verdict TEXT, source TEXT,
  last_check REAL, updated_at REAL,
  PRIMARY KEY (app, file_id));
CREATE INDEX IF NOT EXISTS files_item ON files(app, item_id);
CREATE INDEX IF NOT EXISTS files_status ON files(status);
CREATE TABLE IF NOT EXISTS changes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, app TEXT, item_id INTEGER, file_id INTEGER,
  kind TEXT, path TEXT, backup_path TEXT, extra TEXT, status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS activity (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, app TEXT, item_id INTEGER,
  file_id INTEGER, kind TEXT, title TEXT, message TEXT);
CREATE INDEX IF NOT EXISTS activity_item ON activity(app, item_id);
CREATE TABLE IF NOT EXISTS bazarr_tried (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, app TEXT, file_id INTEGER, key TEXT, what TEXT);
CREATE INDEX IF NOT EXISTS bazarr_tried_file ON bazarr_tried(app, file_id);
"""


class MigrationError(RuntimeError):
    """The database couldn't be brought up to date. Nothing was changed."""


class BackupError(RuntimeError):
    """The copy that was just made is no good. The older ones are still there."""


def _columns(c, table):
    return {r[1] for r in c.execute(f"PRAGMA table_info({table})")}


def _subarr_columns(c):
    """Columns Subarr added over time, up to 0.18.1. Its databases have no version, so look at what's there."""
    for table, col, kind in (("files", "ep_ids", "TEXT"), ("files", "ep_title", "TEXT"), ("items", "words", "TEXT"),
                             ("items", "anime", "INTEGER"), ("files", "tidy_sig", "TEXT"), ("files", "tidy_ts", "REAL"),
                             ("files", "extras", "INTEGER"), ("files", "names", "TEXT")):
        if col not in _columns(c, table):
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")


def _result_per_language(c):
    """One result per file and language. The columns in `files` stay: they show the file's worst result."""
    c.execute("CREATE TABLE results (app TEXT, file_id INTEGER, lang TEXT, sig TEXT, status TEXT DEFAULT 'unchecked', "
              "detail TEXT, verdict TEXT, source TEXT, last_check REAL, updated_at REAL, PRIMARY KEY (app, file_id, lang))")
    c.execute("CREATE INDEX results_status ON results(status)")
    c.execute("CREATE TRIGGER files_gone AFTER DELETE ON files BEGIN "
              "DELETE FROM results WHERE app=OLD.app AND file_id=OLD.file_id; END")
    old = {k: jload(v) for k, v in c.execute("SELECT key, value FROM settings WHERE key='subtitle_language'")}
    lang = old.get("subtitle_language") or "eng"
    # no signature: the limits changed too, so everything is measured again at its next turn
    c.execute("INSERT INTO results (app, file_id, lang, status, detail, verdict, source, last_check, updated_at) "
              "SELECT app, file_id, COALESCE(CASE WHEN json_valid(source) THEN json_extract(source, '$.lang') END, ?), "
              "status, detail, verdict, source, last_check, updated_at FROM files WHERE status!='unchecked'", (lang,))
    c.execute("UPDATE files SET sig=NULL")
    if lang == "eng":   # the old single choice; Napisync checks Polish and English
        c.execute("UPDATE settings SET value=? WHERE key='subtitle_language'", (json.dumps("pol"),))


def _undo_and_plans(c):
    """Changes that can be undone together, undoing an undo, a list of fixes worked out in dry run, settings history."""
    for col, kind in (("lang", "TEXT"), ("batch", "TEXT"), ("undo_of", "INTEGER")):
        c.execute(f"ALTER TABLE changes ADD COLUMN {col} {kind}")
    c.execute("CREATE INDEX changes_status ON changes(status)")
    c.execute("CREATE TABLE planned (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, app TEXT, file_id INTEGER, lang TEXT, "
              "path TEXT, detail TEXT, sha TEXT, preview TEXT, UNIQUE (app, file_id, lang))")
    c.execute("CREATE TRIGGER files_gone_planned AFTER DELETE ON files BEGIN "
              "DELETE FROM planned WHERE app=OLD.app AND file_id=OLD.file_id; END")
    c.execute("CREATE TABLE setting_changes (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, before TEXT, after TEXT, "
              "secrets TEXT, status TEXT DEFAULT 'active')")


def _files_and_clips(c):
    """A result for every other subtitle file in the same language; which fixes you've looked at; shifts set by hand."""
    c.execute("CREATE TABLE other_files (id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT, file_id INTEGER, lang TEXT, path TEXT, "
              "status TEXT, detail TEXT, verdict TEXT, last_check REAL, UNIQUE (app, file_id, lang, path))")
    c.execute("CREATE TRIGGER files_gone_other AFTER DELETE ON files BEGIN "
              "DELETE FROM other_files WHERE app=OLD.app AND file_id=OLD.file_id; END")
    c.execute("ALTER TABLE changes ADD COLUMN seen INTEGER DEFAULT 0")
    c.execute("ALTER TABLE planned ADD COLUMN args TEXT")


def _captions(c):
    """Closed captions in the picture: 1 there, 2 there but not to be taken out, 0 none, NULL not looked at yet.
    cc_sig: the video this was said of; cc_note: why not, or what went wrong."""
    for col, kind in (("cc", "INTEGER"), ("cc_sig", "TEXT"), ("cc_note", "TEXT")):
        c.execute(f"ALTER TABLE files ADD COLUMN {col} {kind}")


def _captions_more(c):
    """cc_langs: the languages of the captions, a JSON list, "" for one that can't be told; NULL: nobody has looked yet.
    cc_ignored: the video (cc_sig) whose captions you don't want to hear about; another video in its place is looked at anew."""
    for col in ("cc_langs", "cc_ignored"):
        c.execute(f"ALTER TABLE files ADD COLUMN {col} TEXT")


def _guarded(c):
    """Good subtitles that are watched over (guarded.py). film: the size of the video; seen: size and time of the file when it was looked at
    last; result: what was known about the good version; swapped: since when another program's version is there, other: its checksum."""
    c.execute("CREATE TABLE guarded (app TEXT, file_id INTEGER, lang TEXT, path TEXT, sha TEXT, film INTEGER, seen TEXT, result TEXT, "
              "rated INTEGER DEFAULT 0, since REAL, swapped REAL, other TEXT, PRIMARY KEY (app, file_id, lang))")
    c.execute("CREATE TRIGGER files_gone_guarded AFTER DELETE ON files BEGIN "
              "DELETE FROM guarded WHERE app=OLD.app AND file_id=OLD.file_id; END")


CC_SHOWN = "cc>0 AND (cc_ignored IS NULL OR cc_ignored IS NOT cc_sig)"      # captions that are there and that you haven't told Napisync to ignore


# In order; the number of the last one done is kept in the database itself (PRAGMA user_version). Never change or
# reorder one that has been released: add another.
MIGRATIONS = (_subarr_columns, _result_per_language, _undo_and_plans, _files_and_clips, _captions, _captions_more, _guarded)

_lock = threading.RLock()
_conn = None
_together = False


def _remove(path):
    for end in ("", "-journal", "-wal", "-shm"):
        try:
            os.remove(path + end)
        except OSError:
            pass


def _copy_before_migration(c, version):
    """A checked copy of the whole database. Not one of the nightly ones: the last KEEP_COPIES stay."""
    folder = os.path.join(CONFIG_DIR, "backups")
    os.makedirs(folder, exist_ok=True)
    name = f"przed-migracja-v{version}-{time.strftime('%Y%m%d-%H%M%S')}"
    dest = os.path.join(folder, name + ".db")
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(folder, f"{name}-{n}.db")
    b, ok = sqlite3.connect(dest), None
    try:
        c.backup(b)
        ok = b.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        b.close()
        if ok is None:         # half a copy: a container that starts over and over would fill the disk with them
            _remove(dest)
    if ok != "ok":
        raise MigrationError(say("The database copy {dest} is damaged ({ok}).", dest=dest, ok=ok))
    return dest


def _migrate(c):
    version = c.execute("PRAGMA user_version").fetchone()[0]
    if version > len(MIGRATIONS):
        raise MigrationError(say("The database has version {version}, but this Napisync knows only up to {x}. Start a newer version, or bring back the copy of the database from before the update.", version=version, x=len(MIGRATIONS)))
    if version == len(MIGRATIONS):
        return
    used = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'").fetchone()
    copy = _copy_before_migration(c, version) if used else None
    c.executescript(SCHEMA)
    for n, step in enumerate(MIGRATIONS[version:], version + 1):
        c.execute("BEGIN IMMEDIATE")
        try:
            step(c)
            c.execute(f"PRAGMA user_version={n}")
            c.execute("COMMIT")
        except Exception as e:
            c.execute("ROLLBACK")
            if copy:        # started over and over, it fails each time and changes nothing: today's first copy and the newest are enough
                folder, name = os.path.split(copy)
                today = sorted((os.path.getmtime(p), p) for p in (os.path.join(folder, x) for x in os.listdir(folder)
                               if x.startswith(f"przed-migracja-v{version}-") and x.endswith(".db")) if p != copy and time.time() - os.path.getmtime(p) < 86400)
                for _, p in today[1:]:
                    _remove(p)
            raise MigrationError(say("Database migration {x} failed and was rolled back: {x2}. ", x=n, x2=e)
                                 + (say("The copy from before the migration: {copy}", copy=copy) if copy else "")) from e


def conn():
    global _conn
    if _conn is None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        try:
            os.chmod(CONFIG_DIR, 0o700)       # the database holds the API keys of the other programs
        except OSError as e:
            logging.getLogger("subarr").warning("can't close the data folder to other accounts: %s", e.__class__.__name__)
        c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA journal_mode=WAL")
            _migrate(c)
        except BaseException:
            c.close()
            raise
        _conn = c
    return _conn


def q(sql, args=()):
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql, args=()):
    with _lock:
        c = conn()
        cur = c.execute(sql, args)
        if not _together:
            c.commit()
        return cur.lastrowid


@contextmanager
def together():
    """Everything written inside is saved at once, or none of it. Nobody else writes meanwhile, so keep it short."""
    global _together
    with _lock:
        if _together:       # part of a bigger one
            yield
            return
        c = conn()
        _together = True
        try:
            yield
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            _together = False


def log(kind, title, message="", app=None, item_id=None, file_id=None):
    from .redact import redact   # here: it needs settings, which need this module
    message = redact(message)
    x("INSERT INTO activity (ts, app, item_id, file_id, kind, title, message) VALUES (?,?,?,?,?,?,?)",
      (time.time(), app, item_id, file_id, kind, title, message))
    x("DELETE FROM activity WHERE id < (SELECT COALESCE(MAX(id),0) - 20000 FROM activity)")


def jload(s, default=None):
    if not s:
        return default
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return default


KEEP_COPIES = 3          # made before a change of the database's structure
KEEP_SETTING_CHANGES = 1000


def prune():
    """What would grow for ever and is of no use any more. Subtitle originals aren't: only you delete those."""
    x("DELETE FROM bazarr_tried WHERE ts<? AND NOT EXISTS (SELECT 1 FROM files f WHERE f.app=bazarr_tried.app "
      "AND f.file_id=bazarr_tried.file_id)", (time.time() - 2 * 86400,))      # today's still count towards the daily limit
    x("DELETE FROM setting_changes WHERE id <= (SELECT MAX(id) FROM setting_changes) - ?", (KEEP_SETTING_CHANGES,))
    folder = os.path.join(CONFIG_DIR, "backups")
    if os.path.isdir(folder):
        copies = [os.path.join(folder, n) for n in os.listdir(folder) if n.startswith("przed-migracja-") and n.endswith(".db")]
        for old in sorted(copies, key=os.path.getmtime)[:-KEEP_COPIES]:
            os.remove(old)


def backup():
    """Nightly copy of the database next to it (keeps 7). It gets its name only once it's complete and checked."""
    dest_dir = os.path.join(CONFIG_DIR, "backups")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, time.strftime("subarr-%Y%m%d.db"))
    tmp = dest_dir + os.sep + "kopia.tmp"
    leftovers = [tmp, tmp + "-journal", tmp + "-wal", tmp + "-shm"]
    try:
        _drop(leftovers)       # from one that was cut short
        b = sqlite3.connect(tmp)
        try:
            with _lock:
                conn().backup(b)
        finally:
            b.close()
        b = sqlite3.connect(tmp)       # opened again: what counts is what's on the disk
        try:
            ok = b.execute("PRAGMA integrity_check").fetchone()[0]
        except sqlite3.DatabaseError as e:
            ok = e
        finally:
            b.close()
        if ok != "ok":
            raise BackupError(say("the copy is damaged ({ok})", ok=str(ok)[:200]))
        os.replace(tmp, dest)
    finally:
        _drop(leftovers)
    files = sorted(f for f in os.listdir(dest_dir) if f.startswith("subarr-") and f.endswith(".db"))
    _drop(os.path.join(dest_dir, old) for old in files[:-7])


def _drop(paths):
    for p in paths:
        if os.path.exists(p):
            os.remove(p)
