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

T.done()
