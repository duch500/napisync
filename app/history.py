"""What was changed and what would be: before and after, fixes worked out in dry run, and changed settings.

Nothing here touches the library: the pages read only the database.
"""
import json
import time

from . import db, settings, subs
from .words import say

LINES = 3        # shown from the start, the middle and the end
SECRET = settings.SECRET_KEYS | {"notify_urls"}     # Apprise puts tokens in its URLs


# ------------------------------------------------------------------ before and after

def _cues(data, path, lang):
    if data is None:
        return []
    text = data if isinstance(data, str) else subs.decode(data, lang)
    return sorted(subs.parse(text, subs.fmt_of(path or "")).cues, key=lambda c: c.start)


def preview(before, after, path, lang=None):
    """A few lines of both versions: [[before: [start, end, text] or None, after: the same], ...]. [] if it can't be read."""
    try:
        old, new = _cues(before, path, lang), _cues(after, path, lang)
    except (ValueError, KeyError, IndexError):
        return []
    n = max(len(old), len(new))
    same = old and new and abs(len(old) - len(new)) <= 5 and old[-1].plain == new[-1].plain
    if same:        # only the times differ: line up from the end, the first lines may have fallen off
        n = min(len(old), len(new))
        old, new = old[-n:], new[-n:]
    picks = sorted({i for at in (0, max(0, n // 2 - LINES // 2), max(0, n - LINES)) for i in range(at, min(n, at + LINES))})

    def line(cues, i):
        if not same:
            i = round(i * (len(cues) - 1) / max(1, n - 1)) if cues else 0
        return [round(cues[i].start, 2), round(cues[i].end, 2), cues[i].plain[:200]] if i < len(cues) else None
    return [[line(old, i), line(new, i)] for i in picks]


# ------------------------------------------------------------------ fixes worked out in dry run

def plan(app, file_id, lang, path, detail, sha, view, args=None):
    """args: of a shift you set by hand; without them the fix is worked out again when it's applied."""
    db.x("DELETE FROM planned WHERE app=? AND file_id=? AND lang=?", (app, file_id, lang))
    return db.x("INSERT INTO planned (ts, app, file_id, lang, path, detail, sha, preview, args) VALUES (?,?,?,?,?,?,?,?,?)",
                (time.time(), app, file_id, lang, path, detail, sha, json.dumps(view), json.dumps(args) if args else None))


def unplan(app, file_id, lang, unless=None):
    """Not needed any more. unless: stays if it was worked out from this very file (checksum)."""
    db.x("DELETE FROM planned WHERE app=? AND file_id=? AND lang=? AND (? IS NULL OR sha IS NOT ?)",
         (app, file_id, lang, unless, unless))


def planned(ids=None):
    rows = db.q("SELECT p.*, f.label, f.item_id, i.title FROM planned p JOIN files f ON f.app=p.app AND f.file_id=p.file_id "
                "JOIN items i ON i.app=f.app AND i.item_id=f.item_id ORDER BY i.title, f.season, f.episode, p.lang")
    return [r for r in rows if ids is None or r["id"] in ids]


# ------------------------------------------------------------------ settings

def note_settings(before):
    """before: {key: value} from before a change. Keeps what's different now; of secrets only that they changed."""
    now = {k: settings.get(k) for k in before}
    diff = [k for k in before if before[k] != now[k]]
    if diff:
        old = {k: before[k] for k in diff if k not in SECRET}
        db.x("INSERT INTO setting_changes (ts, before, after, secrets) VALUES (?,?,?,?)",
             (time.time(), json.dumps(old), json.dumps({k: now[k] for k in old}),
              json.dumps(sorted(k for k in diff if k in SECRET))))
    return diff


def setting_change(cid):
    r = db.q1("SELECT * FROM setting_changes WHERE id=?", (cid,))
    if r:
        r["before"], r["after"], r["secrets"] = (db.jload(r[k], None) or ({} if k != "secrets" else [])
                                                 for k in ("before", "after", "secrets"))
    return r


# ------------------------------------------------------------------ the page

TIMES = ("retime", "manual", "bazarr", "translate", "realign", "guard")      # changes worth watching afterwards


def unseen(app=None):
    """Fixes you haven't looked at yet: [{id, app, item_id, file_id, lang}]"""
    return db.q(f"SELECT id, app, item_id, file_id, lang FROM changes WHERE status='active' AND COALESCE(seen, 0)=0 AND kind IN {TIMES} "
                "AND (? IS NULL OR app=?) ORDER BY id DESC", (app, app))


def change(cid):
    """One change with what its page shows, or None."""
    r = db.q1("SELECT c.*, f.label, i.title FROM changes c LEFT JOIN files f ON f.app=c.app AND f.file_id=c.file_id "
              "LEFT JOIN items i ON i.app=c.app AND i.item_id=c.item_id WHERE c.id=? AND c.status!='pending'", (cid,))
    return _full(r) if r else None


def _full(r):
    x = db.jload(r["extra"], {}) or {}
    r.update(detail=x.get("detail") or x.get("picked") or "", preview=x.get("preview") or [], of=x.get("of"),
             conflict=x.get("conflict"), lang=r["lang"] or x.get("lang"))
    return r


MADE = {"translate": say("Machine translation of the English subtitles"), "retime": say("Subtitles with corrected timing"), "manual": say("Subtitles shifted by you"),
        "bazarr": say("Subtitles from Bazarr"), "clean": say("Subtitles without junk codes"), "guard": say("Guarded subtitles, brought back"), "remove_sidecar": say("Without this file, it is put aside")}


def _made(c, rows):
    """The version a change left behind, in words. rows: all changes of the file."""
    x = db.jload(c["extra"], {}) or {}
    o = x.get("origin") or {}
    if c["kind"] in ("retime", "manual", "clean"):         # the same words as before, so say whose they are
        was = next((f[2] for f in c["files"] if f[0] == c["path"]), None)
        base = _version(was, rows, c["id"]) if was else {"ts": None}
        return {"title": MADE[c["kind"]], "note": f"{base['title']}{': ' + base['note'] if base['note'] else ''}" if base["ts"] else "", "ts": c["ts"]}
    note = ", ".join(filter(None, (o.get("provider"), o.get("release")))) or (x.get("picked") if c["kind"] == "bazarr" else "")
    return {"title": MADE.get(c["kind"], say("Subtitles changed by Napisync")), "note": note or "", "ts": c["ts"]}


def _version(checksum, rows, until):
    """The version with this checksum: made by the last of `rows` (all changes of a file) before the one numbered `until`."""
    if checksum is None:
        return {"title": say("Without a separate subtitle file"), "note": "", "ts": None}
    for c in reversed(rows):
        if c["id"] < until and c["kind"] != "undo" and any(f[3] == checksum for f in c["files"]):
            return _made(c, rows)
    first = next((c for c in rows if any(f[2] == checksum for f in c["files"])), None)      # the change that found it there
    if first:
        paths = {f[0] for f in first["files"] if f[2] == checksum}
        if any(c["id"] < first["id"] and any(f[0] in paths for f in c["files"]) for c in rows):
            return {"title": say("Subtitles saved outside Napisync"), "note": "", "ts": None}
    return {"title": say("Subtitles from before Napisync's changes"), "note": "", "ts": None}


def back(cid):
    """What undoing a change would do: {"now", "then": a version, "lines": [[now, then], ...], "again", "conflict", "blocked"}, or None."""
    rows = db.q("SELECT o.* FROM changes c JOIN changes o ON o.app=c.app AND (o.file_id=c.file_id OR (c.file_id IS NULL AND o.path=c.path)) WHERE c.id=? AND o.status!='pending' "
                "AND o.kind!='strip_cc' ORDER BY o.id", (cid,))
    for r in rows:
        r["files"] = (db.jload(r["extra"], {}) or {}).get("files") or []
    ch = next((r for r in rows if r["id"] == cid and r["status"] == "active"), None)
    if not ch:
        return None
    x = db.jload(ch["extra"], {}) or {}
    main = sorted(ch["files"], key=lambda f: f[0] != ch["path"])        # the file the change is about comes first
    after, before = (next((f[i] for f in main if f[i]), None) for i in (3, 2))
    now = _version(after, rows, cid) if ch["kind"] == "undo" else _made(ch, rows)
    if x.get("conflict"):
        now = {"title": say("File changed outside Napisync"), "note": "", "ts": None}
    then = _version(before, rows, cid) if main else {"title": say("Previous version of the file"), "note": "", "ts": None}
    blocked = False         # writer.restore() would refuse: something newer is in force
    for path, _, _, mine in ch["files"]:
        last = next((f for r in reversed(rows) if r["status"] == "active" for f in r["files"] if f[0] == path), None)
        blocked = blocked or bool(last and last[3] != mine)
    lines = [[None if x.get("conflict") else b, a] for a, b in x.get("preview") or [] if a or b]
    return {"now": now, "then": then, "lines": lines[:2], "again": ch["kind"] == "undo", "conflict": bool(x.get("conflict")),
            "blocked": blocked, "file": (ch["path"] or "").rsplit("/", 1)[-1]}


def listed(limit=200):
    """Changes to files and settings, newest first; ones made together under one heading: [{ts, batch, rows}]."""
    rows = db.q("SELECT c.*, f.label, i.title FROM changes c LEFT JOIN files f ON f.app=c.app AND f.file_id=c.file_id "
                "LEFT JOIN items i ON i.app=c.app AND i.item_id=c.item_id WHERE c.status!='pending' "
                "ORDER BY c.id DESC LIMIT ?", (limit,))
    for r in rows:
        _full(r)
    for r in db.q("SELECT * FROM setting_changes ORDER BY id DESC LIMIT ?", (limit,)):
        rows.append({"kind": "settings", **setting_change(r["id"]), "batch": None})
    out = {}
    for r in sorted(rows, key=lambda r: -r["ts"])[:limit]:
        g = out.setdefault(r["batch"] or (r["kind"], r["id"]), {"ts": r["ts"], "batch": r["batch"], "rows": []})
        g["rows"].append(r)
    for g in out.values():
        g["active"] = sum(r["status"] == "active" for r in g["rows"])
    return list(out.values())
