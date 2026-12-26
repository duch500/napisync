"""“Fix the certain ones” for one language: the other one is measured, as always, but nothing about it changes.

Run:  python -m tests.test_one_language
"""
import json

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, settings

from app import results, sync
from app.main import app
from fastapi.testclient import TestClient

settings.set("second_language", "eng")
settings.set("dry_run", False)
c = TestClient(app)
H = T.login(c)
EN = T.talk(3000)
PL = [(a + (k % 5 - 2) * .06, e, f"Polska kwestia numer {k}, żółć") for k, (a, e, _) in enumerate(EN)]
SAME = [(a, e, t) for (a, e, _), (_, _, t) in zip(EN, PL)]
PROBE = T.engine_mod.media.probe
n = 0


def film(pl, en, quiet=False):
    """A monitored film, measured with automatic fixing off. The Polish text can't be heard in it, only the English."""
    global n
    n += 1
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 0, "")])
    T.write(path(n, "pol"), pl)
    T.write(path(n, "eng"), en)
    T.movie(n, video)
    T.Speech(EN).install()
    if quiet:       # music all the way: only the words tell anything
        T.engine_mod.asr.backend.vad = lambda samples: [(0.0, samples.size / T.SR)]
    T.engine_mod.media.probe = lambda p: {**PROBE(p), "duration": 3000}
    settings.set("auto_fix", False)
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    return n


def path(i, lang):
    return f"{MEDIA}/{i}/F.{'pl' if lang == 'pol' else 'en'}.srt"


def raw(i, lang):
    with open(path(i, lang), "rb") as f:
        return f.read()


def of(i, lang):
    r = results.rows("radarr", i)[lang]
    return r["status"], T.shown(r["detail"] or "")


def certain(i, lang):
    r = results.rows("radarr", i)[lang]
    return r["status"] == "out_of_sync" and sync.sure(json.loads(r["verdict"]))


def fix(i, **kw):
    r = c.post("/api/files/fix", headers=H, json={"app": "radarr", "ids": [i], "sure": True, **kw})
    T.drain()
    return r


def changed(i):
    return [x["lang"] for x in db.q("SELECT lang FROM changes WHERE app='radarr' AND file_id=? AND status='active' ORDER BY id", (i,))]


# ------------------------------------------------------------------ one language, with automatic fixing on or off
for auto in (False, True):
    for mine, other in (("pol", "eng"), ("eng", "pol")):
        i = film(T.shifted(PL, 1.0), T.shifted(EN, 1.0))
        what = f"only {mine}, automatic fixing {'on' if auto else 'off'}"
        check(certain(i, "pol") and certain(i, "eng"), f"{what}: both are 1 s late, beyond doubt -> {of(i, 'pol')}, {of(i, 'eng')}")
        settings.set("auto_fix", auto)
        settings.set("clean_codes", auto)
        was = {x: raw(i, x) for x in ("pol", "eng")}
        r = fix(i, lang=mine).json()
        check(r["queued"] == 1 and of(i, mine)[0] == "fixed" and raw(i, mine) != was[mine], f"{what}: fixed -> {of(i, mine)}")
        check(raw(i, other) == was[other] and changed(i) == [mine], f"...{other} is byte for byte as it was -> {changed(i)}")
        check(certain(i, other) and "Kliknij „Napraw”" in of(i, other)[1], f"...and still waits for a click -> {of(i, other)}")
        fix(i, lang=other)
        check(of(i, other)[0] == "fixed" and changed(i) == [mine, other], f"...which then works -> {of(i, other)}")
settings.set("clean_codes", False)
settings.set("auto_fix", False)

# ------------------------------------------------------------------ the same times in both: one result, but only one is corrected
for mine, other in (("pol", "eng"), ("eng", "pol")):
    i = film(T.shifted(SAME, 1.0), T.shifted(EN, 1.0), quiet=True)
    check("Te same czasy" in of(i, "pol")[1] and certain(i, "pol") and certain(i, "eng"), f"the same times, so the same result -> {of(i, 'pol')}")
    was = raw(i, other)
    fix(i, lang=mine)
    check(of(i, mine)[0] == "fixed" and changed(i) == [mine] and raw(i, other) == was, f"only {mine}: the other keeps its times -> {of(i, mine)}, {changed(i)}")
    check(certain(i, other), f"...and is still out of sync, on its own -> {of(i, other)}")
    fix(i, lang=other)
    check(of(i, other)[0] == "fixed", f"...until it's fixed as well -> {of(i, other)}")

# ------------------------------------------------------------------ ...and a correction the sound doesn't confirm isn't made in either
real = sync.verify


def deaf(*a, make=None, **kw):
    """The sound says no. Comparing one subtitle with the other (make) still works."""
    return real(*a, make=make, **kw) if make else {"kind": "unclear", "detail": "The re-timed subtitle still doesn't line up."}


i = film(T.shifted(SAME, 1.0), T.shifted(EN, 1.0), quiet=True)
was = raw(i, "pol")
sync.verify = deaf
fix(i, lang="pol")
sync.verify = real
check(of(i, "pol")[0] == "out_of_sync" and raw(i, "pol") == was and not changed(i), f"only Polish: the sound is asked about the times they share -> {of(i, 'pol')}")
check("Poprawka się nie sprawdziła" in of(i, "pol")[1] and not certain(i, "pol"), "...it says so, and one click for many leaves it out from now on")

i, asked = film(T.shifted(SAME, 1.0), T.shifted(EN, 1.0), quiet=True), []
sync.verify = lambda *a, make=None, **kw: asked.append(bool(make)) or real(*a, make=make, **kw)
fix(i)
sync.verify = real
check(changed(i) == ["eng", "pol"] and asked == [False, True], f"both at once: the sound is asked only once -> {changed(i)}, {asked}")

# ------------------------------------------------------------------ what may be asked for
i = film(T.shifted(PL, 1.0), T.shifted(EN, 1.0))
was = T.sums(f"{MEDIA}/{i}")
for odd in ("ger", "", "xx", 1, ["pol"], {"a": 1}, True):
    codes = [fix(i, lang=odd).status_code, c.post("/api/items/fix", headers=H, json={"app": "radarr", "ids": [i], "lang": odd}).status_code]
    T.drain()
    check(codes == [400, 400] and T.sums(f"{MEDIA}/{i}") == was, f"a language that isn't checked doesn't turn into all of them: {odd!r} -> {codes}")
settings.set("dry_run", True)
r = c.post("/api/items/fix", headers=H, json={"app": "radarr", "ids": [i], "lang": "eng"}).json()
T.drain()
check(r["queued"] == 1 and [p["lang"] for p in db.q("SELECT lang FROM planned WHERE file_id=?", (i,))] == ["eng"] and T.sums(f"{MEDIA}/{i}") == was,
      f"from the library, in dry run: one fix on the list -> {r}")
settings.set("dry_run", False)

T.done()
