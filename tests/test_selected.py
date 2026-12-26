"""Chosen episodes: “Fix the selected” finds out which need it, “Check the selected” leaves out what hasn't changed.

Run:  python -m tests.test_selected
"""
import json
import re
from html import unescape

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, settings
from tests.unchanged import EN, H, OTHER, c, film, hear, translated, words

from app import results

settings.set("auto_fix", False)
PL = translated(EN)
LATE_PL, LATE_EN = T.shifted(PL, 1.0), T.shifted(EN, 1.0)


def raw(n, code):
    with open(f"{MEDIA}/{n}/F.{code}.srt", "rb") as f:
        return f.read()


def of(n, lang="pol"):
    return results.rows("radarr", n)[lang]["status"]


def send(action, *ids, **more):
    r = c.post(f"/api/files/{action}", headers=H, json={"app": "radarr", "ids": list(ids), **more})
    waiting = list(engine.pending)
    T.drain()
    return r.json(), waiting


def fix(*ids, **more):
    return send("fix", *ids, sure=True, unmeasured=True, **more)[0]


# ------------------------------------------------------------------ one of each kind
hear()
known = film(pl=LATE_PL, en=EN)
send("check", known)
new = film(pl=LATE_PL, en=EN)
fine = film(pl=PL, en=EN)
foreign = film(pl=translated(OTHER), en=EN)
none = film(en=EN)
both = film(pl=LATE_PL, en=LATE_EN)
alone = film(pl=LATE_PL, en=EN)
check(of(known) == "out_of_sync" and {of(n) for n in (new, fine, foreign, none, both)} == {"unchecked"}, f"one is measured, the others aren't -> {of(known)}")
was = {n: {x: raw(n, x) for x in (("en",) if n == none else ("pl", "en"))} for n in (known, new, fine, foreign, none, both, alone)}

r = fix(known, new, fine, foreign, none)
check(r["queued"] == 5 and not r["left"], f"the measured one that needs it, and those nobody has measured -> {r}")
check(of(known) == of(new) == "fixed" and raw(known, "pl") != was[known]["pl"] and raw(new, "pl") != was[new]["pl"], f"both that are off are corrected, one of them measured first -> {of(known)}, {of(new)}")
check(of(fine) == "in_sync" and raw(fine, "pl") == was[fine]["pl"], f"one in sync stays as it is -> {of(fine)}")
check(of(foreign) in ("bad", "review") and raw(foreign, "pl") == was[foreign]["pl"], f"another film's subtitles aren't touched -> {of(foreign)}")
check(of(none) == "missing" and of(none, "eng") == "in_sync", f"nothing to correct: only said so -> {of(none)}")
check(all(raw(n, "en") == was[n]["en"] for n in (known, new, fine, foreign, none)), "the English ones, in sync, stay as they are")
check(of(alone) == "unchecked" and raw(alone, "pl") == was[alone]["pl"], "what isn't selected isn't touched")
batches = {x["batch"] for x in db.q("SELECT batch FROM changes WHERE status='active'")}
check(len(batches) == 1 and None not in batches, "all of it can be undone with one click")
r = fix(known, new, fine)
check(r == {"ok": True, "queued": 0, "left": 0}, f"again: there's nothing left to do -> {r}")

# ------------------------------------------------------------------ one language only
r = fix(both, lang="pol")
check(r["queued"] == 1 and of(both) == "fixed" and raw(both, "en") == was[both]["en"] and of(both, "eng") == "out_of_sync", f"only Polish, measured first: English is measured, but stays -> {of(both)}, {of(both, 'eng')}")
r = c.post("/api/files/fix", headers=H, json={"app": "radarr", "ids": [both], "sure": True, "unmeasured": True, "lang": "ger"})
check(r.status_code == 400, "a language that isn't checked: refused, not taken for all")

# ------------------------------------------------------------------ the doubtful ones are counted, dry run only prepares
db.x("UPDATE results SET status='out_of_sync', verdict='{\"kind\":\"offset\",\"offset\":1.0,\"firm\":false}' WHERE file_id=? AND lang='pol'", (fine,))
r = fix(fine)
check(r["queued"] == 0 and r["left"] == 1 and raw(fine, "pl") == was[fine]["pl"], f"a doubtful one is left for you -> {r}")
settings.set("dry_run", True)
r = fix(alone)
check(r["queued"] == 1 and raw(alone, "pl") == was[alone]["pl"] and len(db.q("SELECT 1 FROM planned WHERE file_id=?", (alone,))) == 1, "dry run: measured, but the fix only goes on the list")
settings.set("dry_run", False)
check(send("fix", alone, foreign, sure=True)[0]["queued"] == 1, "“Fix the certain ones” is what it was: nothing is measured for it")

# ------------------------------------------------------------------ checking the selected
heard = words[0]
r, waiting = send("check", known, new, foreign, changed_only=True)
check(r["queued"] == 3 and [j[0] for j in waiting] == ["check_now"] * 3, f"they go into the queue -> {waiting}")
hear()
send("check", known, new, changed_only=True)
check(words[0] == 0 and of(known) == of(new) == "fixed", f"nothing has changed: nothing is listened to -> {words[0]}")
T.write(f"{MEDIA}/{new}/F.pl.srt", T.shifted(PL, 2.0))
results.change("radarr", known, "pol", status="ignored")
send("check", known, new, changed_only=True)
check(of(new) == "out_of_sync" and of(known) not in ("ignored", "unchecked"), f"a changed one is measured, an ignored one is looked at again -> {of(new)}, {of(known)}")
hear()
send("check", new)
check(words[0] > 0, "“Check” at the episode itself always measures")

# ------------------------------------------------------------------ the page of a series
SURE = json.dumps({"kind": "offset", "offset": 1.0, "firm": True, "windows": [{"t": 60 * k, "status": "ok", "offset": 1.0} for k in range(8)]})
with db.together():
    db.x("INSERT INTO items (app, item_id, title, sort_title, path, meta, enabled, file_count) VALUES ('sonarr',1,'Show','show','/tv/1','{}',1,3)")
    for k, (season, status) in enumerate(((1, "out_of_sync"), (1, "in_sync"), (2, "unchecked")), 1):
        db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr',?,1,?,?,?,'/tv/x.mkv')", (k, season, k, f"S0{season}E0{k}"))
        for lang in ("pol", "eng"):
            results.put("sonarr", k, lang, status=status if lang == "pol" or status == "unchecked" else "in_sync", verdict=SURE if status == "out_of_sync" else "{}")
page = unescape(c.get("/item/sonarr/1").text)
boxes = re.findall(r'class="sel sel-t" value="(\d+)"(?: data-sure=\'([^\']*)\')?', page)
check(sorted(b[0] for b in boxes) == ["1", "2", "3"] and page.count("sel-s") == 2, f"a box at every episode and every season -> {boxes}")
got = dict(boxes)
check("pol" in got["1"] and "eng" not in got["1"] and not got["2"] and "pol" in got["3"] and "eng" in got["3"], f"each knows what “Fix the selected” would do there -> {got}")
check("Sprawdź zaznaczone" in page and "Napraw zaznaczone" in page and 'id="selbar"' in page, "the bar has both buttons")
check('id="selbar"' not in c.get(f"/item/radarr/{known}").text, "a film has only one file: nothing to select")
T.done()
