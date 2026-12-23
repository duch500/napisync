"""The table that compares what was measured with what you said.

Run:  python -m tests.test_calibration
"""
import contextlib
import io
import json

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import calibration, results

settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
settings.set("dry_run", True)
EN = T.talk(3000)
PROBE = T.engine_mod.media.probe


def film(n, by):
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", (("eng", 0, ""),))
    T.write(f"{MEDIA}/{n}/F.en.srt", T.shifted(EN, by))
    movie(n, video, original="English")
    T.Speech(EN).install()
    T.engine_mod.media.probe = lambda p: {**PROBE(p), "duration": 3000}
    engine.enqueue("check_now", "radarr", n)
    T.drain()


def fits(n):
    results.put("radarr", n, "eng", status="in_sync", detail=results.JUDGED)


def says(n):
    return next((r for r in calibration.table()[0] if r["title"] == f"Film {n}"), None)


for i, by in ((1, 0), (2, 2.0), (3, 2.0), (4, 2.0), (5, 0)):
    film(i, by)
check(calibration.table()[0] == [] and calibration.table()[1] == 5, "without your verdicts there is nothing to compare")
fits(1)
check(says(1)["says"] == "zgodnie" and not says(1)["auto"], f"fits, measured in sync -> {says(1)}")
fits(2)
check(says(2)["auto"] and says(2)["says"].startswith("ŹLE: automat zmieniłby"), f"fits, but the automatic fix would move it: the one thing that must not happen -> {says(2)}")
for n, by in ((3, -2.0), (4, 3.0), (5, 1.5)):
    engine.enqueue("adjust", "radarr", n, "eng", 600, by, 2400, by, None)
T.drain()
check(says(3)["says"] == "zgodnie", f"your shift and Napisync's are the same -> {says(3)}")
check(says(4)["says"].startswith("ŹLE: automat przesunąłby"), f"...or not -> {says(4)}")
check(says(5)["says"].startswith("ŹLE: przesunięte"), f"you had to move what was measured in sync -> {says(5)}")

before = {t: db.q(f"SELECT * FROM {t}") for t in ("files", "results", "planned", "changes")}
T.engine_mod.media.probe = None      # the library isn't touched
out = io.StringIO()
with contextlib.redirect_stdout(out):
    calibration.main()
check("Dobre napisy, które auto-naprawa by zmieniła: 1." in out.getvalue() and "Błędy automatu: 3." in out.getvalue(), out.getvalue().splitlines()[-1])
check(before == {t: db.q(f"SELECT * FROM {t}") for t in before}, "and nothing changes")

# written to disk: the result no longer has the measurement, the change does
T.engine_mod.media.probe = lambda p: {**PROBE(p), "duration": 3000}
settings.set("dry_run", False)
db.x("DELETE FROM planned")
engine.enqueue("adjust", "radarr", 3, "eng", 600, -2.0, 2400, -2.0, None)
T.drain()
check(json.loads(results.rows("radarr", 3)["eng"]["verdict"] or "null") is None and says(3)["says"] == "zgodnie" and says(3)["spots"] >= 4,
      f"a shift that was written keeps what had been measured -> {says(3)}")

T.done()
