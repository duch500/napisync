"""A title's page and the library: how many files are out of sync, and which of them one click may fix, in which language.

Run:  python -m tests.test_title_page
"""
import json
import re
from html import unescape

from tests import helpers as T
from tests.helpers import check, db, engine, settings

from app import results
from app.main import app
from fastapi.testclient import TestClient

settings.set("second_language", "eng")
settings.set("dry_run", False)
c = TestClient(app)
H = T.login(c)
SURE = {"kind": "offset", "offset": 1.0, "firm": True, "windows": [{"t": 60 * k, "status": "ok", "offset": 1.0} for k in range(8)]}
UNSURE = {**SURE, "firm": False}


def show(n, *episodes):
    """A series; an episode: {language: (status, verdict)}, all in season 1 unless it says otherwise under "season"."""
    db.x("INSERT INTO items (app, item_id, title, sort_title, path, meta, enabled, file_count) VALUES ('sonarr',?,?,?,?,'{}',1,?)", (n, f"Show {n}", f"show {n}", f"/tv/{n}", len(episodes)))
    for k, e in enumerate(episodes, 1):
        season = e.get("season", 1)
        db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr',?,?,?,?,?,'/tv/x.mkv')", (n * 100 + k, n, season, k, f"S{season:02}E{k:02}"))
        for lang in ("pol", "eng"):
            status, v = e.get(lang, ("in_sync", {}))
            results.put("sonarr", n * 100 + k, lang, status=status, verdict=json.dumps(v))


def page(n):
    return unescape(c.get(f"/item/sonarr/{n}").text)


def heading(n, season=1):
    """What the heading of a season says next to its name."""
    return re.search(rf'data-key="season-{season}".*?<small>(.*?)</small>', page(n), re.S)[1]


OFF, DOUBT = ("out_of_sync", SURE), ("out_of_sync", UNSURE)

# ------------------------------------------------------------------ the heading of a season
show(1, {"pol": OFF}, {"eng": DOUBT}, {"pol": DOUBT, "eng": DOUBT}, {}, {"pol": ("review", UNSURE)}, {"season": 2, "eng": DOUBT}, {"season": 3})
check(heading(1) == "5 odcinków, rozjechane: 3", f"all episodes with subtitles out of sync, not only those one click fixes -> {heading(1)}")
check(heading(1, 2) == "1 odcinek, rozjechane: 1", f"one that has to be looked at still counts -> {heading(1, 2)}")
check(heading(1, 3) == "1 odcinek", f"none: nothing is said -> {heading(1, 3)}")
settings.set("second_language", "")
results.languages_changed()
check(heading(1) == "5 odcinków, rozjechane: 2" and heading(1, 2) == "1 odcinek", f"a language that isn't checked any more doesn't count -> {heading(1)}, {heading(1, 2)}")
settings.set("second_language", "eng")
results.languages_changed()

# ------------------------------------------------------------------ "Fix the certain ones": all languages, or one
show(2, {"pol": OFF, "eng": OFF}, {"pol": OFF}, {"pol": DOUBT, "eng": OFF}, {"pol": OFF, "season": 2}, {"pol": OFF, "season": 2, "eng": DOUBT})


def buttons(html):
    """[(what is sent, what it asks)] of the buttons that fix many."""
    return [(json.loads(b), q) for b, q in re.findall(r"data-post=\"/api/files/fix\" data-body='([^']*\"sure\":true[^']*)'[^>]*?data-confirm=\"([^\"]*)\"", html)]


def part(n, season):
    return page(n).split(f'data-key="season-{season}"')[1].split("</details><div")[0].split('<article')[0]


got = [(b.get("lang"), b["ids"]) for b, _ in buttons(part(2, 1))]
check(got == [(None, [201, 202, 203]), ("pol", [201, 202]), ("eng", [201, 203])], f"a season: all, or one language, each with its files -> {got}")
html = part(2, 1)
check(html.count("tbmenu") == 1 and "Napraw pewne (3)" in html and "Tylko polskie<small>Pliki: 2" in html and "Tylko angielskie<small>Pliki: 2" in html and "Wszystkie języki<small>Pliki: 3" in html,
      "one button that opens a list")
asks = [q for _, q in buttons(html)]
check("tylko polskie (2), sezon 1" in asks[1] and "Pozostałe języki zostają bez zmian" in asks[1] and "Pozostałe" not in asks[0], f"the question says which language -> {asks[1]}")
got = [(b.get("lang"), b["ids"]) for b, _ in buttons(part(2, 2))]
check(got == [(None, [204, 205])] and "tbmenu" not in part(2, 2), f"certain ones in one language only: a plain button -> {got}")
got = [(b.get("lang"), b["ids"]) for b, _ in buttons(page(2).split('data-key="season')[0])]
check(sorted(map(str, got)) == sorted(map(str, [(None, got[0][1]), ("pol", got[1][1]), ("eng", got[2][1])])) and [len(x[1]) for x in got] == [5, 4, 2], f"the whole title: the same -> {got}")
settings.set("dry_run", True)
check(all("Dry run jest włączony" in q for _, q in buttons(page(2))), "in dry run every one of them says so")
settings.set("dry_run", False)


def certain(html):
    return {int(i): json.loads(s) for i, s in re.findall(r"""class="sel[^"]*" value="(\d+)" data-sure='([^']*)'""", html)}


for view in ("posters", "table"):
    html = unescape(c.get(f"/series?view={view}").text)
    check(certain(html) == {1: {"pol": 1, "all": 1}, 2: {"pol": 4, "eng": 2, "all": 5}}, f"the library ({view}) knows the numbers of each title -> {certain(html)}")
check("data-fix-menu hidden" in html and '{"lang":"pol"}' in html, "...and has the list ready for a selection")

r = c.post("/api/files/fix", headers=H, json={"app": "sonarr", "ids": [201, 202, 203], "lang": "pol", "sure": True}).json()
jobs = [(j[0], *j[2:4], j[5]) for lane in engine.lanes.values() for _, j in lane if j]
check(r == {"ok": True, "queued": 2, "left": 1} and sorted(jobs) == [("fix_now", 201, "pol", True), ("fix_now", 202, "pol", True)], f"one language ordered: only its files, and what it leaves -> {r}, {jobs}")

settings.set("second_language", "")
results.languages_changed()
html = page(2) + unescape(c.get("/series").text)
check("Tylko polskie" not in html and "data-fix-menu" not in html and "data-sure" not in html and "Napraw pewne (4)" in html, "one language checked: no list anywhere")

T.done()
