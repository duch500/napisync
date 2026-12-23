"""Prints a table: what Napisync measured next to what you said about the same subtitles, and what the automatic fix would do.

    docker exec napisync python -m app.calibration

Reads only the database: no film is opened and nothing changes. Your verdicts are "Napisy pasują" and shifts set by hand.
"""
from . import db, polish, results, sync

KINDS = {"in_sync": "zgodne", "offset": "stałe przesunięcie", "drift": "narastający rozjazd", "cut": "inna wersja filmu",
         "mismatch": "inne napisy", "review": "do oceny", "unclear": "do oceny"}

CLOSE = 0.5     # seconds: closer than this, a fix worked out by Napisync and your own shift are the same


def by_hand(app, file_id, lang):
    """(your shift: [t0, a, t1, b, ...], what Napisync had measured before) or None."""
    p = db.q1("SELECT args FROM planned WHERE app=? AND file_id=? AND lang=? AND args IS NOT NULL", (app, file_id, lang))
    if p:
        return db.jload(p["args"], None), db.jload((results.rows(app, file_id).get(lang) or {}).get("verdict"), None)
    c = db.q1("SELECT extra FROM changes WHERE app=? AND file_id=? AND lang=? AND kind='manual' AND status='active' ORDER BY id DESC LIMIT 1",
              (app, file_id, lang))
    extra = db.jload(c["extra"], {}) if c else {}
    return (extra["args"], extra.get("measured")) if extra.get("args") else None


def moved(v, t):
    """How far the fix of this verdict moves a line at t. None: not one shift or stretch."""
    if v["kind"] not in ("offset", "drift") or v.get("offset") is None:
        return None
    return -(v["offset"] + (v.get("slope") or 0.0) * t)


def judge(v, args):
    """What comparing the two says. args: your shift, None when the subtitles fit as they are."""
    if not v:
        return "brak pomiaru"
    auto = sync.auto_ok(v)
    if args is None:
        return "ŹLE: automat zmieniłby dobre napisy" if auto else "zgodnie" if v["kind"] == "in_sync" else "bez zmian"
    t0, a, t1, b = args[:4]
    if v["kind"] == "in_sync":
        return "ŹLE: przesunięte, a wynik to zgodne"
    if not auto:
        return "bez zmian"
    return "zgodnie" if all(abs(moved(v, t) - x) <= CLOSE for t, x in ((t0, a), (t1, b))) else "ŹLE: automat przesunąłby inaczej"


def table():
    """(rows with your verdict, number of results without one)"""
    out, rest = [], 0
    for f in db.q("SELECT f.app, f.file_id, f.label, i.title FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id "
                  "ORDER BY i.title, f.season, f.episode"):
        for lang, r in results.rows(f["app"], f["file_id"]).items():
            hand = by_hand(f["app"], f["file_id"], lang)
            if not hand and not results.judged(r):
                rest += bool(db.jload(r.get("verdict"), None))
                continue
            args, v = hand or (None, db.jload(r.get("verdict"), None))
            out.append({"title": f"{f['title']} {f['label'] if f['app'] == 'sonarr' else ''}".strip(), "lang": lang.upper(),
                        "you": f"przesunięte o {args[1]:+.1f} s / {args[3]:+.1f} s" if args else "pasują",
                        "kind": KINDS.get(v["kind"], v["kind"]) if v else "-",
                        "spots": sum(w.get("status") == "ok" for w in v.get("windows") or []) if v else 0,
                        "detail": polish.tr(v["detail"]) if v else "", "auto": bool(v and sync.auto_ok(v)), "says": judge(v, args)})
    return out, rest


def main():
    rows, rest = table()
    for r in rows:
        print(f"{r['title']} [{r['lang']}]\n  Ty: {r['you']} | automat: {r['kind']}, miejsc: {r['spots']} | "
              f"auto-naprawa: {'zmieniłaby' if r['auto'] else 'nie rusza'} | {r['says']}\n  {r['detail']}")
    bad = sum(r["says"].startswith("ŹLE") for r in rows)
    good = [r for r in rows if r["you"] == "pasują" and r["kind"] != "-"]
    print(f"\nOcenione: {len(rows)}, w tym pasujące z pomiarem: {len(good)}. Błędy automatu: {bad}. "
          f"Dobre napisy, które auto-naprawa by zmieniła: {sum(r['auto'] for r in good)}. Wyniki bez Twojej oceny: {rest}.")


if __name__ == "__main__":
    main()
