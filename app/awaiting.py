"""Orders to Bazarr that couldn't be carried out yet, because the day's downloads are used up or a subtitle provider is resting.

They're kept in the database, so neither the limit nor a restart loses what you clicked. The scheduler (Engine.see_to_awaiting,
see_to_searches) takes them up again. Nothing here asks Bazarr or touches the library.

An order: {"app", "file_id", "lang", "kind": "human" or "search", "clicked", "at", "after": not before this moment, "tries": days it was asked
in vain, "cut": broken off in the middle, "why", "away": {provider that rests: when it may be asked again, says Bazarr}, "seen": when Bazarr
said so, "was": the state of the subtitles
when it had to wait, "again": you want it asked about sooner: {"left", "of", "every": minutes, "next"}, "now": to be taken up whatever the hour}."""
import time
from datetime import timedelta

from . import db, settings

KEY = "_awaiting"
TRIES = 7           # so many times a provider may be resting, or something go wrong, before the order counts as answered
HOUR = 3600
MOST_TIMES, EVERY = 15, (5, 10, 15, 20, 30, 60, 120)      # what you may choose for "again"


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


def put_off(app, file_id, lang, kind, why, after, counts, away=None):
    """Not now, but from `after` on. counts: it was asked about in vain, which may only happen on TRIES days. False: it's enough.
    away: the providers that rest."""
    with db.together():
        e = find(app, file_id, lang, kind)
        if not e and kind == "human":
            return True         # you took it off the list meanwhile
        e = e or {"app": app, "file_id": file_id, "lang": lang, "kind": kind, "clicked": False, "at": time.time(), "tries": 0}
        counts = counts and e.get("counted", 0) < today()       # you may have it asked about many times a day
        e = {**e, "why": why, "after": after, "cut": 0, "tries": e["tries"] + bool(counts), "away": dict(away or {}), "seen": time.time(), "now": False}
        if counts:
            e["counted"] = time.time()
        rest = [x for x in listed() if not _same(x, app, file_id, lang, kind)]
        settings.set(KEY, rest + [e] * (e["tries"] < TRIES))
        return e["tries"] < TRIES


def note_state(app, file_id, lang, kind, status):
    with db.together():
        there = listed()
        if any(_same(e, app, file_id, lang, kind) for e in there):
            settings.set(KEY, [{**e, "was": status} if _same(e, app, file_id, lang, kind) else e for e in there])


def drop(app, file_id, lang=None, kind="human"):
    """Done, or not wanted any more. Returns how many there were."""
    with db.together():
        there = listed()
        rest = [e for e in there if not _same(e, app, file_id, lang, kind)]
        if len(rest) < len(there):
            settings.set(KEY, rest)
        return len(there) - len(rest)


def ask_again(orders, times, every):
    """You want these [(app, file id, language, kind)] asked about sooner: so many times, every so many minutes, the first time at once.
    Returns how many of them do wait."""
    with db.together():
        now, these, n = time.time(), set(orders), 0
        out = []
        for e in listed():
            if (e["app"], e["file_id"], e["lang"], e["kind"]) in these and e["after"] > now:
                e, n = {**e, "again": {"left": times, "of": times, "every": every, "next": now}}, n + 1
            out.append(e)
        if n:
            settings.set(KEY, out)
        return n


def stop_asking(app, file_ids, lang=None):
    """They wait for the next day again."""
    with db.together():
        there = listed()
        hit = [e for e in there if e.get("again") and e["app"] == app and e["file_id"] in file_ids and lang in (None, e["lang"])]
        if hit:
            settings.set(KEY, [{k: x for k, x in e.items() if k != "again"} if e in hit else e for e in there])
        return len(hit)


def due():
    return [e for e in listed() if e.get("again") and e["again"]["next"] <= time.time() and e["after"] > time.time()]


def asked(away, answers=True):
    """Bazarr has just said which providers rest (away; answers False: it didn't answer at all). The orders whose turn it was are taken up
    if one of theirs is back, the others wait on. Returns (taken up, waiting on)."""
    with db.together():
        now, turn, back, on, out = time.time(), due(), [], [], []
        for e in listed():
            if e in turn:
                a = {**e["again"], "left": e["again"]["left"] - 1, "next": now + e["again"]["every"] * 60}
                free = answers and (not e.get("away") or bool(e["away"].keys() - away.keys()))
                e = {**e, "seen": now}
                if answers:
                    e["away"] = {k: away.get(k, x) for k, x in (e.get("away") or {}).items()}
                if a["left"] > 0:
                    e["again"] = a
                else:
                    e.pop("again")
                if free:
                    e.update(after=0, now=True)
                (back if free else on).append(e)
            out.append(e)
        if turn:
            settings.set(KEY, out)
        return back, on


def clear(kind):
    with db.together():
        there = listed()
        settings.set(KEY, [e for e in there if e["kind"] != kind])
        return sum(e["kind"] == kind for e in there)


def tomorrow():
    """When the next day's downloads begin."""
    return (settings.local_now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def today():
    return settings.local_now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def clicked_today(e):
    return e["at"] >= today() or bool(e.get("now") or e.get("again"))
