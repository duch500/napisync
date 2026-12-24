"""Keys, tokens and passwords never reach a log, whoever writes the line."""
import logging
import re
import sqlite3

from . import db, settings
from .words import say

HIDDEN = "[***]"
_PARAM = re.compile(r"(?i)\b(api_?key|x-[a-z-]*(?:key|token)|token|password)(\"?'?\s*[=:]\s*\"?'?)[^&\s\"',;}]+")
_URL_KEY = re.compile(r"(?i)([?&](?:key|access_token|sig)=)[^&\s\"'\\,;}]+")      # what others call it in an address
_IN_ADDRESS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{0,20}://)[^/\s@\"'<>]{1,300}@")      # http://user:password@server
_GOOGLE = re.compile(r"\b(?:AIza|AQ\.)[\w-]{20,}")
OLD = (("activity", "message"), ("results", "detail"), ("results", "verdict"), ("results", "source"), ("files", "detail"),
       ("files", "verdict"), ("files", "source"), ("changes", "extra"), ("planned", "extra"))


def _keys(text):
    return _GOOGLE.sub(HIDDEN, _IN_ADDRESS.sub(lambda m: f"{m.group(1)}{HIDDEN}@", _URL_KEY.sub(lambda m: m.group(1) + HIDDEN, text)))


def clean_database():
    """Once: up to 0.7.0 a key in an address could get into the database, from a message of Bazarr's."""
    if settings.get("_keys_cleaned"):
        return
    try:
        n = _clean()
    except sqlite3.Error as e:         # Napisync starts all the same, and tries again next time
        logging.getLogger("subarr").warning("couldn't clean old entries: %s", e)
        return
    settings.set("_keys_cleaned", True)
    if n:
        db.log("info", say("API keys removed from old entries"), say("Entries: {x}. The key was in a message from Bazarr. Create a new key, enter it in Bazarr and delete the old one.", x=n))


def _clean():
    n = 0
    db.x("PRAGMA secure_delete=ON")       # the old text is overwritten, not only let go of
    for table, col in OLD:
        if not db.q1("SELECT 1 FROM pragma_table_info(?) WHERE name=?", (table, col)):
            continue
        for r in db.q(f"SELECT rowid AS n, {col} AS text FROM {table} WHERE {col} LIKE '%key=%' OR {col} LIKE '%token=%' OR "
                      f"{col} LIKE '%AIza%' OR {col} LIKE '%AQ.%'"):
            new = _keys(r["text"])
            if new != r["text"]:
                db.x(f"UPDATE {table} SET {col}=? WHERE rowid=?", (new, r["n"]))
                n += 1
    db.x("PRAGMA wal_checkpoint(TRUNCATE)")
    return n


def redact(text):
    text = str(text)
    for value in settings.secret_values():
        text = text.replace(value, HIDDEN)
    text = _keys(text)
    return _PARAM.sub(lambda m: m.group(1) + m.group(2) + HIDDEN, text)


class Filter(logging.Filter):
    def filter(self, record):
        if record.name == "uvicorn.access" and isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)   # its formatter needs the parts
            return True
        record.msg, record.args = redact(record.getMessage()), None
        if record.exc_info and not record.exc_text:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True


def install():
    """On every log output there is: the app's own and uvicorn's."""
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            if not any(isinstance(f, Filter) for f in handler.filters):
                handler.addFilter(Filter())
