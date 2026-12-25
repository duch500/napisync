"""Orders to Bazarr that couldn't be carried out yet, because the day's downloads are used up or a subtitle provider is resting.

They're kept in the database, so neither the limit nor a restart loses what you clicked. The scheduler (Engine.see_to_awaiting,
see_to_searches) takes them up again. Nothing here asks Bazarr or touches the library.

An order: {"app", "file_id", "lang", "kind": "human" or "search", "clicked", "at", "after": not before this moment, "tries": asked in vain,
"cut": broken off in the middle, "why"}."""
import time
from datetime import timedelta

from . import db, settings

KEY = "_awaiting"
TRIES = 7           # so many times a provider may be resting, or something go wrong, before the order counts as answered
HOUR = 3600


def listed(kind=None, app=None, file_id=None):
    out = [e for e in settings.get(KEY) or [] if isinstance(e, dict)]
    return [e for e in out if kind in (None, e["kind"]) and app in (None, e["app"]) and file_id in (None, e["file_id"])]


def _same(e, app, file_id, lang, kind):
    return (e["app"], e["file_id"], e["kind"]) == (app, file_id, kind) and lang in (None, e["lang"])


def find(app, file_id, lang, kind):
    return next((e for e in listed(kind) if _same(e, app, file_id, lang, kind)), None)


def add(orders, kind):
    """orders: [(app, file id, language)] you have just clicked. One that waits already is taken up at once. Returns how many are new."""
    with db.together():
        there, now, asked = listed(), time.time(), dict.fromkeys(orders)
        rest = [e for e in there if e["kind"] != kind or (e["app"], e["file_id"], e["lang"]) not in asked]
        settings.set(KEY, rest + [{"app": a, "file_id": f, "lang": c, "kind": kind, "clicked": True, "at": now, "after": 0, "tries": 0, "cut": 0, "why": ""} for a, f, c in asked])
        return len(asked) - (len(there) - len(rest))


def begin(app, file_id, lang, kind):
    """It's being carried out. If nothing more is heard of it (an error, a restart), it's its turn again in an hour. False: that has
    happened too often."""
    with db.together():
        e = find(app, file_id, lang, kind)
        if not e:
            return True
        settings.set(KEY, [x if x != e else {**e, "after": time.time() + HOUR, "cut": e["cut"] + 1} for x in listed()])
        return e["cut"] < TRIES


def put_off(app, file_id, lang, kind, why, after, counts):
    """Not now, but from `after` on. counts: it was asked about in vain, which may only happen TRIES times. False: it's enough."""
    with db.together():
        e = find(app, file_id, lang, kind)
        if not e and kind == "human":
            return True         # you took it off the list meanwhile
        e = e or {"app": app, "file_id": file_id, "lang": lang, "kind": kind, "clicked": False, "at": time.time(), "tries": 0}
        e = {**e, "why": why, "after": after, "cut": 0, "tries": e["tries"] + bool(counts)}
        rest = [x for x in listed() if not _same(x, app, file_id, lang, kind)]
        settings.set(KEY, rest + [e] * (e["tries"] < TRIES))
        return e["tries"] < TRIES


def drop(app, file_id, lang=None, kind="human"):
    """Done, or not wanted any more. Returns how many there were."""
    with db.together():
        there = listed()
        rest = [e for e in there if not _same(e, app, file_id, lang, kind)]
        if len(rest) < len(there):
            settings.set(KEY, rest)
        return len(there) - len(rest)


def clear(kind):
    with db.together():
        there = listed()
        settings.set(KEY, [e for e in there if e["kind"] != kind])
        return sum(e["kind"] == kind for e in there)


def tomorrow():
    """When the next day's downloads begin."""
    return (settings.local_now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def clicked_today(e):
    return e["at"] >= settings.local_now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
