"""What was found for each file, separately for every language that is checked.

Table `results` holds one row per file and language. The same columns in `files` repeat the worst of them, for the library
view and the counts. With a single language the file's own row is the result, just as in Subarr.
"""
import json
import time

from . import db, languages, settings
from .words import say

COLS = ("sig", "status", "detail", "verdict", "source", "last_check", "updated_at")
JUDGED = say("Rated by you: the subtitles match.")      # as the detail of a result: you listened and said so
QUEUED = ("gen_queued", "bazarr_queued", "bazarr_wait")
WORST_FIRST = (*QUEUED, "error", "out_of_sync", "bad", "missing", "review", "image_only", "unchecked", "fixed", "replaced",
               "generated", "trusted", "in_sync", "na", "ignored")


def rows(app, file_id):
    """{language: result} for the languages checked now; one never checked is 'unchecked'."""
    langs = languages.wanted()
    if len(langs) == 1:
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        return {langs[0]: {k: f[k] for k in COLS}} if f else {}
    known = {r["lang"]: r for r in db.q("SELECT * FROM results WHERE app=? AND file_id=?", (app, file_id))}
    return {code: {k: known.get(code, {}).get(k) for k in COLS} | ({} if code in known else {"status": "unchecked"})
            for code in langs}


def file(app, file_id):
    """The file, with its result in the language being worked on (languages.primary())."""
    f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
    if f:
        f.update(rows(app, file_id).get(languages.primary(), {}))
    return f


def judged(r, sig=None):
    """Is this result your own verdict (sig: and are the files still the same)?"""
    return r["status"] == "in_sync" and r["detail"] == JUDGED and (sig is None or r["sig"] == sig)


def gap(v):
    """How far off these subtitles are at the worst place, in seconds, or None when that isn't known well enough to go by."""
    v = v or {}
    deep = v.get("deep") or {}
    if deep.get("trusted"):
        return deep.get("gap")
    spots = [abs(w["offset"]) for w in v.get("windows") or [] if w.get("status") == "ok" and w.get("offset") is not None]
    return round(max(spots), 2) if len(spots) >= 4 and v.get("kind") != "mismatch" else None


def tolerable(statuses, limit=1000):
    """listed(), each with its "gap"."""
    rows_ = listed(statuses, limit)
    for r in rows_:
        r["gap"] = gap(db.jload((rows(r["app"], r["file_id"]).get(r["lang"]) or {}).get("verdict"), None)) if r["status"] in ("review", "out_of_sync") else None
    return rows_


def accept(app, file_id, lang, most):
    """Good enough for you. What was measured stays, and so does the way back."""
    r = rows(app, file_id).get(lang) or {}
    v = db.jload(r.get("verdict"), None)
    off = gap(v)
    if r.get("status") not in ("review", "out_of_sync") or off is None or off > most:
        return False
    put(app, file_id, lang, status="in_sync", detail=say("Accepted by you together with others: at most {x}s off.", x=f"{off:.2f}"), updated_at=time.time(),
        verdict=json.dumps({**v, "accepted": {"status": r["status"], "detail": r["detail"]}}))
    return True


def accepted():
    """[(app, file id, item id, language)] of those, as long as they are"""
    return [(r["app"], r["file_id"], r["item_id"], r["lang"]) for r in db.q(
        "SELECT r.app, r.file_id, r.lang, f.item_id FROM results r JOIN files f ON f.app=r.app AND f.file_id=r.file_id "
        "WHERE r.status='in_sync' AND r.verdict LIKE '%\"accepted\"%'")]


def take_back(app, file_id, lang):
    r = rows(app, file_id).get(lang) or {}
    v = db.jload(r.get("verdict"), {}) or {}
    was = v.pop("accepted", None)
    if was and r["status"] == "in_sync":
        put(app, file_id, lang, status=was["status"], detail=was["detail"], updated_at=time.time(), verdict=json.dumps(v))


def put(app, file_id, lang=None, **kw):
    """Store part of a result, for one language (default: the one being worked on)."""
    lang = lang or languages.primary()
    if kw.get("status", QUEUED[0]) not in QUEUED:
        before_queued.pop((app, file_id, lang), None)
    cols = list(kw)
    db.x(f"INSERT INTO results (app, file_id, lang, {', '.join(cols)}) VALUES (?,?,?{',?' * len(cols)}) "
         f"ON CONFLICT(app, file_id, lang) DO UPDATE SET {', '.join(f'{c}=excluded.{c}' for c in cols)}",
         (app, file_id, lang, *kw.values()))
    if len(languages.wanted()) == 1:
        db.x(f"UPDATE files SET {', '.join(f'{c}=?' for c in cols)} WHERE app=? AND file_id=?",
             (*kw.values(), app, file_id))
    else:
        repeat(app, file_id)


FAILED_DAYS = 3        # how long the reason stays next to the file


def order_failed(app, file_id, lang, why=None):
    """Remember why your last order for this subtitle (a pick, a translation) came to nothing. why None: forget it."""
    known = {k: v for k, v in (settings.get("_failed_orders") or {}).items() if time.time() - v[0] < FAILED_DAYS * 86400}
    before = known.pop(f"{app}/{file_id}/{lang}", None)
    if why:
        known[f"{app}/{file_id}/{lang}"] = [time.time(), why]
    if why or before:
        settings.set("_failed_orders", known)


def why_failed(app, file_id, lang):
    """{"at", "why"} or None"""
    at, why = (settings.get("_failed_orders") or {}).get(f"{app}/{file_id}/{lang}") or (0, "")
    return {"at": at, "why": why} if time.time() - at < FAILED_DAYS * 86400 else None


before_queued = {}        # {(app, file id, language): (status, detail)} from before you had it replaced, until a restart


def change(app, file_id, lang=None, when=None, **kw):
    """Same, for one language or all of them, only where the status is one of `when`. Returns the languages changed."""
    found = rows(app, file_id)
    hit = [code for code, r in found.items()
           if (lang is None or code == lang) and (when is None or r["status"] in when)]
    if kw.get("status") in QUEUED:
        before_queued.update({(app, file_id, code): (found[code]["status"], found[code]["detail"]) for code in hit if found[code]["status"] not in QUEUED})
    for code in hit:
        put(app, file_id, code, **kw)
    return hit


def repeat(app, file_id):
    """Copy the worst result to the file's own row."""
    found = rows(app, file_id)
    if len(found) < 2:
        return
    worst = min(found.values(), key=lambda r: WORST_FIRST.index(r["status"]) if r["status"] in WORST_FIRST else 0)
    db.x(f"UPDATE files SET {', '.join(f'{c}=?' for c in COLS)} WHERE app=? AND file_id=?",
         (*(worst[c] for c in COLS), app, file_id))


def languages_changed():
    """Another choice of languages: every file's own row has to show the right result."""
    langs = languages.wanted()
    for f in db.q("SELECT app, file_id FROM files"):
        if len(langs) == 1:
            r = db.q1("SELECT * FROM results WHERE app=? AND file_id=? AND lang=?", (f["app"], f["file_id"], langs[0])) or {}
            db.x(f"UPDATE files SET {', '.join(f'{c}=?' for c in COLS)} WHERE app=? AND file_id=?",
                 (*(r.get(c) or ("unchecked" if c == "status" else None) for c in COLS), f["app"], f["file_id"]))
        else:
            repeat(f["app"], f["file_id"])


def forget(app, item_id=None, season=None, file_ids=None):
    """These files are to be measured from scratch: what their results were measured with doesn't count any more. The results
    themselves stay on the page until there are new ones."""
    if file_ids is None:
        file_ids = [r["file_id"] for r in db.q("SELECT file_id FROM files WHERE app=? AND item_id=?" + (" AND COALESCE(season, 0)=?" if season is not None else ""),
                                               (app, item_id, *([season] if season is not None else [])))]
    with db.together():
        for fid in file_ids:
            for table in ("results", "files"):
                for r in db.q(f"SELECT rowid AS n, verdict FROM {table} WHERE app=? AND file_id=? AND verdict LIKE '%\"mark\"%'", (app, fid)):
                    v = db.jload(r["verdict"], {}) or {}
                    db.x(f"UPDATE {table} SET verdict=? WHERE rowid=?", (json.dumps({k: x for k, x in v.items() if k != "mark"}), r["n"]))


def marked(app, item_id):
    """The files of a title whose results may well still hold, by the database alone: for the forecast, which mustn't look at the disks."""
    langs = languages.wanted()
    holds = "{0}.status NOT IN ('error', 'unchecked') AND ({0}.verdict LIKE '%\"mark\"%' OR ({0}.verdict IS NULL AND {0}.sig IS NOT NULL))"
    if len(langs) == 1:
        return {r["file_id"] for r in db.q(f"SELECT file_id FROM files WHERE app=? AND item_id=? AND {holds.format('files')}", (app, item_id))}
    return {r["file_id"] for r in db.q("SELECT f.file_id FROM files f JOIN results r ON r.app=f.app AND r.file_id=f.file_id WHERE f.app=? AND f.item_id=? "
                                       f"AND r.lang IN ({','.join('?' * len(langs))}) AND {holds.format('r')} GROUP BY f.file_id HAVING COUNT(*)=?",
                                       (app, item_id, *langs, len(langs)))}


def resign(app, file_id, old, new):
    """Napisync itself changed a file: results that were valid until now still are."""
    if old and new and old != new:
        for table in ("results", "files"):
            db.x(f"UPDATE {table} SET sig=? WHERE app=? AND file_id=? AND sig=?", (new, app, file_id, old))


def another_chance():
    """Once: up to 1.0.0 a fix that didn't check out made a file "can't be fixed", and many of them were good. They're out of sync again,
    so they can be fixed together with the others."""
    if settings.get("_refusals_reviewed"):
        return 0
    n = 0
    with db.together():
        for table in ("results", "files"):
            for r in db.q(f"SELECT rowid AS n, detail FROM {table} WHERE status='bad' AND detail LIKE '%Re-timing didn''t check out (%'"):
                db.x(f"UPDATE {table} SET status='out_of_sync', detail=? WHERE rowid=?",
                     (r["detail"].split(" Re-timing didn't check out (")[0] + " Re-time it with the Fix button.", r["n"]))
                n += table == "results"
        settings.set("_refusals_reviewed", True)
    return n


def others(app, file_id):
    """{language: [the other subtitle files in it]}"""
    out = {}
    for r in db.q("SELECT * FROM other_files WHERE app=? AND file_id=? ORDER BY path", (app, file_id)):
        out.setdefault(r["lang"], []).append(r)
    return out


def by_item(app):
    """{item_id: {language: {status: how many files}}}, for the library's covers."""
    langs, out = languages.wanted(), {}
    whole = db.q("SELECT item_id, status, COUNT(*) n FROM files WHERE app=? GROUP BY item_id, status", (app,))
    if len(langs) == 1:
        for r in whole:
            out.setdefault(r["item_id"], {langs[0]: {}})[langs[0]][r["status"]] = r["n"]
        return out
    for r in whole:
        out.setdefault(r["item_id"], {code: {"unchecked": 0} for code in langs})
        for code in langs:
            out[r["item_id"]][code]["unchecked"] += r["n"]
    for r in db.q("SELECT f.item_id, r.lang, r.status, COUNT(*) n FROM results r JOIN files f ON f.app=r.app AND f.file_id=r.file_id "
                  f"WHERE r.app=? AND r.lang IN ({','.join('?' * len(langs))}) GROUP BY f.item_id, r.lang, r.status", (app, *langs)):
        c = out[r["item_id"]][r["lang"]]
        c["unchecked"] -= r["n"]       # counted above as if there were no result
        c[r["status"]] = c.get(r["status"], 0) + r["n"]
    return {i: {code: {s: n for s, n in c.items() if n} for code, c in x.items()} for i, x in out.items()}


def with_notes(app):
    """{item_id: how many of its files have something odd in the text of a subtitle (content.notes)}"""
    langs = languages.wanted()
    odd = "json_valid({0}.verdict) AND json_array_length({0}.verdict, '$.content')>0 AND {0}.status NOT IN ('na', 'ignored', 'missing')"
    if len(langs) == 1:
        rows_ = db.q(f"SELECT item_id, COUNT(*) n FROM files WHERE app=? AND {odd.format('files')} GROUP BY item_id", (app,))
    else:
        rows_ = db.q("SELECT f.item_id, COUNT(DISTINCT f.file_id) n FROM results r JOIN files f ON f.app=r.app AND f.file_id=r.file_id "
                     f"WHERE r.app=? AND r.lang IN ({','.join('?' * len(langs))}) AND {odd.format('r')} GROUP BY f.item_id", (app, *langs))
    return {r["item_id"]: r["n"] for r in rows_}


def tally():
    """{status: how many results} over all files."""
    langs = languages.wanted()
    if len(langs) == 1:
        return {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM files GROUP BY status")}
    return {r["status"]: r["n"] for r in db.q(
        f"SELECT status, COUNT(*) n FROM results WHERE lang IN ({','.join('?' * len(langs))}) GROUP BY status", langs)}


def listed(statuses, limit=1000):
    """Results with one of these statuses, newest first, with their file and title."""
    langs, marks = languages.wanted(), ",".join("?" * len(statuses))
    if len(langs) == 1:
        return [{**r, "lang": langs[0]} for r in db.q(
            "SELECT f.*, i.title FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id "
            f"WHERE f.status IN ({marks}) ORDER BY f.updated_at DESC LIMIT ?", (*statuses, limit))]
    return db.q("SELECT f.app, f.file_id, f.item_id, f.label, i.title, r.lang, r.status, r.detail, r.updated_at "
                "FROM results r JOIN files f ON f.app=r.app AND f.file_id=r.file_id "
                "JOIN items i ON i.app=f.app AND i.item_id=f.item_id "
                f"WHERE r.status IN ({marks}) AND r.lang IN ({','.join('?' * len(langs))}) "
                "ORDER BY r.updated_at DESC LIMIT ?", (*statuses, *langs, limit))
