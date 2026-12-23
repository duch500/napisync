"""Bazarr answers at once and brings the file later (B43): nothing of yours may get lost on the way.

Run:  python -m tests.test_bazarr
"""
import os
import time

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import bazarr, history, results, writer
from app.main import app
from fastapi.testclient import TestClient

EN = T.talk(1500)
WRONG = T.talk(1500, seed=9)
PL = [(a, b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(EN)]
BAD = [(a + 40 * (i % 3), b + 40 * (i % 3), f"Zła kwestia {i}") for i, (a, b, _) in enumerate(WRONG)]
settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
for k, v in {"dry_run": False, "bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False}.items():
    settings.set(k, v)
SPEECH = T.Speech(EN).install(1500)
SOUND = T.engine_mod.asr.backend.vad
engine.WAIT = engine.WAIT_TRANSLATION = 30
n = 0


def film(pl=BAD, en=None, embedded=False, quiet=False):
    """A film whose Polish subtitle is no good. Returns (its number, path of the Polish subtitle, the fake Bazarr)."""
    global n
    n += 1
    folder = f"{MEDIA}/b{n}"
    video = T.mkv(f"{folder}/F.mkv", [("eng", 1, "")], subs=[("eng", en)] if en and embedded else (), seconds=12)
    path = f"{folder}/F.pl.srt"
    if pl:
        T.write(path, pl)
    if en and not embedded:
        T.write(f"{folder}/F.en.srt", en)
    movie(n, video)
    T.engine_mod.asr.backend.vad = (lambda s: [(0.0, s.size / T.SR)]) if quiet else SOUND
    b = FakeBazarr().install()
    b.write = lambda what: T.write(path, PL)
    return n, path, b


def ask(i, job="bazarr_now", *args):
    if job == "bazarr_now":
        results.put("radarr", i, "pol", status="bazarr_queued")
        args = (False,)
    engine.enqueue(job, "radarr", i, *args)
    T.drain()


def pol(i):
    return results.rows("radarr", i)["pol"]


def raw(path):
    with open(path, "rb") as f:
        return f.read()


def changes(i, status="active"):
    return db.q("SELECT * FROM changes WHERE file_id=? AND status=? ORDER BY id", (i, status))


def undo(i):
    engine.enqueue("restore", changes(i)[-1]["id"])
    T.drain()


def say(i):
    r = pol(i)
    return f"{r['status']}: {(r['detail'] or '')[:220]}"


# ------------------------------------------------------------------ waiting for the file
i, path, b = film()
was = raw(path)
b.offers = [offer("good")]
ask(i)
b.idle()
check(pol(i)["status"] == "replaced" and raw(path) != was, f"the file that came later was waited for and measured -> {say(i)}")
undo(i)
check(raw(path) == was, "undone: the old subtitle is back, byte for byte")

i, path, b = film()
was = raw(path)
b.offers = [offer("a", 95), offer("b", 80)]
b.write = lambda what: T.write(path, PL if what["subtitle"] == "b" else [(x, y, f"{z} inna") for x, y, z in BAD])
ask(i)
check(pol(i)["status"] == "replaced" and len(b.jobs) == 2, f"a bad one first, then the good one -> {say(i)}")
undo(i)
check(raw(path) == was, "undone past both: what you had before the first")

i, path, b = film()
was = raw(path)
b.offers = [offer("x")]


def broken(what):
    raise OSError("Unable to save subtitles file")


b.write = broken
ask(i)
check(raw(path) == was and not changes(i) and not changes(i, "pending") and "Unable to save" in pol(i)["detail"],
      f"Bazarr failed: its reason is shown, nothing changed -> {say(i)}")

i, path, b = film()
b.forgets, b.offers = True, [offer("good")]
b.delay = .1
ask(i)
check(pol(i)["status"] == "replaced", f"a finished job Bazarr no longer lists doesn't hold things up -> {say(i)}")

# ------------------------------------------------------------------ it takes too long
engine.WAIT = .3
i, path, b = film()
was, b.delay, b.offers = raw(path), 3, [offer("good")]
ask(i)
job = b.jobs[-1]
check(job["status"] == "deleted" and raw(path) == was and not changes(i, "pending"), f"not started yet: taken back -> {job['status']}, {say(i)}")

i, path, b = film()
was, b.delay, b.offers = raw(path), 1.0, [offer("good")]
engine.WAIT = .7
ask(i)
left = changes(i, "pending")
check(len(left) == 1 and "jeszcze pracuje" in pol(i)["detail"], f"already running: the copies stay and the page says why -> {say(i)}")
writer.recover()
check(len(changes(i, "pending")) == 1, "tidying up after a crash leaves it alone while Bazarr may still write")
calls = len(b.changes())
ask(i)
check(len(b.changes()) == calls, "no second order for this file in the meantime")
b.idle()
engine.enqueue("late", left[0]["id"])
T.drain()
check(raw(path) != was and len(changes(i)) == 1 and pol(i)["status"] == "in_sync", f"the late file is a change, measured -> {say(i)}")
undo(i)
check(raw(path) == was, "...and it can be undone, byte for byte")

i, path, b = film()
was, b.delay, b.offers = raw(path), 1.0, [offer("good")]
b.write = lambda what: None
ask(i)
left = changes(i, "pending")
b.idle()
engine.enqueue("late", left[0]["id"])
T.drain()
check(raw(path) == was and not changes(i, "pending") and not changes(i), "late and empty-handed: no trace of it")
engine.WAIT = 30

# ------------------------------------------------------------------ Napisync itself goes down while waiting
i, path, b = film()
was, b.offers = raw(path), [offer("good")]
real = bazarr.Bazarr.wait
bazarr.Bazarr.wait = lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt())
held = engine.let_go
engine.let_go = lambda *a: False          # the process is gone: nobody tidies up
try:
    results.put("radarr", i, "pol", status="bazarr_queued")
    engine.job_bazarr_now("radarr", i, False)
except KeyboardInterrupt:
    pass
bazarr.Bazarr.wait, engine.let_go = real, held
b.idle()
writer.recover()
engine.enqueue("late", changes(i, "pending")[0]["id"])
T.drain()
check(len(changes(i)) == 1 and raw(path) != was, "after a restart the file that came is accounted for")
undo(i)
check(raw(path) == was, "...and undone")

# ------------------------------------------------------------------ Bazarr doesn't answer
i, path, b = film()
was, b.offers = raw(path), [offer("good")]
b.down = True
t = time.time()
ask(i)
check(raw(path) == was and not changes(i, "pending") and time.time() - t < 10 and "nie odpowiada" in __import__("app.polish").polish.tr(pol(i)["detail"]),
      f"Bazarr is off: said so at once -> {say(i)}")

# ------------------------------------------------------------------ the sound tells nothing: compare with the other language
i, path, b = film(en=EN, quiet=True)
results.put("radarr", i, "eng", status="in_sync", detail=results.JUDGED, sig=T.engine_mod.local_sig(path.replace(".pl.srt", ".mkv")))
b.offers = [offer("good")]
ask(i)
check(pol(i)["status"] == "replaced" and "Dźwięk nie wystarczył" in pol(i)["detail"], f"a candidate is compared with English -> {say(i)}")
eng = results.rows("radarr", i)["eng"]
check(eng["sig"] == pol(i)["sig"] and results.judged(eng), "the English result stays valid")
i, path, b = film(en=EN, quiet=True)
was = raw(path)
results.put("radarr", i, "eng", status="in_sync", detail=results.JUDGED, sig=T.engine_mod.local_sig(path.replace(".pl.srt", ".mkv")))
b.offers = [offer("other film")]
b.write = lambda what: T.write(path, [(x, y, "Zupełnie inny film") for x, y, _ in T.talk(1500, seed=31)])
ask(i)
check(pol(i)["status"] == "bad" and raw(path) == was, f"one for another film is still refused -> {say(i)}")

# ------------------------------------------------------------------ the list, and one you choose
c = TestClient(app)
H = T.login(c)


def post(what, i, lang="pol", **kw):
    r = c.post(f"/api/bazarr/{what}", headers=H, json={"app": "radarr", "file_id": i, "lang": lang, **kw})
    T.drain()
    return r


def page(i, lang="pol"):
    return c.get(f"/offers/radarr/{i}/{lang}").text


i, path, b = film(en=EN)
was = raw(path)
b.offers = [offer("evil", 97, release="<script>alert(1)</script>"), offer("de", language="de", release="Niemieckie"), offer("good", 80, release="Dobre.Wydanie")]
check("Pobierz listę" in page(i), "the page offers to ask Bazarr")
settings.set("dry_run", True)
check(post("offers", i).status_code == 200 and not b.changes(), "the list can be had in dry run: Bazarr is only read")
html = page(i)
check("Dobre.Wydanie" in html and "Niemieckie" not in html, "only this language is on it")
check("<script>alert" not in html, "names from the internet are escaped")
at = engine.offers["radarr", i, "pol"]["at"]
check(post("pick", i, at=at, n=1).status_code == 400 and not b.changes(), "nothing can be chosen in dry run")
settings.set("dry_run", False)
check(post("pick", i, at=at - 1, n=1).status_code == 400 and post("pick", i, at=at, n=7).status_code == 400
      and post("pick", i, at=at, n="1").status_code == 400, "an old list or a made-up number is refused")
check(post("pick", i, at=at, n=1).status_code == 200 and pol(i)["status"] == "replaced", f"the chosen one is used -> {say(i)}")
check([x for m, p, x in b.calls if (m, p) == ("POST", "providers/movies")][0]["subtitle"] == "good", "it's the one that was clicked")
undo(i)
check(raw(path) == was, "undone")

b.write = lambda what: T.write(path, [(x, y, f"Wybrane {z}") for x, y, z in BAD])
post("offers", i)
post("pick", i, at=engine.offers["radarr", i, "pol"]["at"], n=0)
check(pol(i)["status"] == "review" and "Wybrane" in raw(path).decode(), f"your choice stays when it isn't in sync, for you to judge -> {say(i)}")
undo(i)
check(raw(path) == was, "...and can be undone")
settings.set("bazarr_daily_limit", 1)
calls = len(b.changes())
post("offers", i)
post("pick", i, at=engine.offers["radarr", i, "pol"]["at"], n=0)
check(len(b.changes()) == calls and raw(path) == was, "the daily limit counts for your choices too")
settings.set("bazarr_daily_limit", 1000)

# ------------------------------------------------------------------ translation
i, path, b = film(en=EN)
was, video = raw(path), path.replace(".pl.srt", ".mkv")
eng_path = path.replace(".pl.", ".en.")
b.subtitles = [{"code2": "en", "path": eng_path, "id": 5, "embedded_track_id": None, "forced": False, "hi": False}]
post("translate", i)
check(not b.changes() and raw(path) == was, "English isn't known to be in sync: no translation")
engine.enqueue("check_now", "radarr", i)
T.drain()
check(results.rows("radarr", i)["eng"]["status"] == "in_sync", "English is in sync")
sent = T.sums(os.path.dirname(path))
eng_was = raw(eng_path)
post("translate", i)
form = next(x for m, p, x in b.calls if (m, p) == ("PATCH", "subtitles"))
check(form["action"] == "translate" and form["path"] == eng_path and form["language"] == "pl" and form["type"] == "movie" and form["id"] == i,
      f"Bazarr is asked as it wants to be -> {form}")
check(pol(i)["status"] == "replaced" and "Tłumaczenie automatyczne" in pol(i)["detail"], f"translated, and it says so -> {say(i)}")
check(raw(eng_path) == eng_was, "your English file stays as it was")
check(changes(i)[-1]["kind"] == "translate" and "Tłumaczenie z Bazarra" in c.get("/history").text, "it's in the history")
undo(i)
check(T.sums(os.path.dirname(path)) == sent, "undone: the folder is as it was")

i, path, b = film(pl=None, en=EN, embedded=True)
engine.enqueue("check_now", "radarr", i)
T.drain()
before = T.sums(os.path.dirname(path))
b.subtitles = [{"code2": "en", "path": None, "id": 9, "embedded_track_id": 3, "forced": False, "hi": True},
               {"code2": "en", "path": None, "id": 8, "embedded_track_id": 4, "forced": False, "hi": False}]


def extract_and_translate(what):
    T.write(path.replace(".pl.", ".en."), EN)
    T.write(path, [(x, y, "What are you doing with that, it is not the one") for x, y, _ in EN])


b.write = extract_and_translate
post("translate", i)
form = next(x for m, p, x in b.calls if (m, p) == ("PATCH", "subtitles"))
check(form["subtitles_id"] == 8 and "path" not in form, "a track inside the video is asked for by its number")
now = T.sums(os.path.dirname(path))
check(sorted(set(now) - set(before)) == ["F.pl.srt"], f"only the translation is added -> {sorted(now)}")
check("nieprzetłumaczone" in c.get(f"/item/radarr/{i}").text, "lines left in English are pointed out")
undo(i)
check(T.sums(os.path.dirname(path)) == before, "undone: no subtitle there, as before")

# Bazarr is already doing the very same thing, started on its own page: it drops our order without a word
i, path, b = film(en=EN)
engine.enqueue("check_now", "radarr", i)
T.drain()
was, b.delay = raw(path), 1.2
b.subtitles = [{"code2": "en", "path": path.replace(".pl.", ".en."), "id": 5, "embedded_track_id": None, "forced": False, "hi": False}]
bazarr.Bazarr().translate("radarr", i, b.subtitles[0], "pl")
post("translate", i)
b.idle()
check(len(b.jobs) == 1 and raw(path) != was and len(changes(i)) == 1, f"the job that was there already is waited for -> {say(i)}")
undo(i) if changes(i) else None
check(raw(path) == was, "...and what it wrote can be undone")
i, path, b = film(en=EN)
engine.enqueue("check_now", "radarr", i)
T.drain()
b.subtitles = [{"code2": "en", "path": path.replace(".pl.", ".en."), "id": 5, "embedded_track_id": None, "forced": False, "hi": False}]
b.delay, engine.WAIT_TRANSLATION = 4, .3
bazarr.Bazarr().translate("radarr", i, b.subtitles[0], "pl")
post("translate", i)
check(b.jobs[0]["status"] != "deleted" and len(changes(i, "pending")) == 1, f"it isn't taken away from Bazarr: not our order -> {b.jobs[0]['status']}")
engine.WAIT_TRANSLATION = 30
b.idle()
engine.enqueue("late", changes(i, "pending")[0]["id"]) if changes(i, "pending") else None
T.drain()

i, path, b = film(en=EN)
engine.enqueue("check_now", "radarr", i)
T.drain()
was = raw(path)
b.subtitles = [{"code2": "en", "path": path.replace(".pl.", ".en."), "id": 5, "embedded_track_id": None, "forced": False, "hi": False}]
b.write = broken
post("translate", i)
check(raw(path) == was and not changes(i, "pending") and db.q1("SELECT 1 FROM activity WHERE file_id=? AND message LIKE '%Unable to save%'", (i,)),
      "a translation that failed leaves everything as it was, with the reason in Activity")
check(post("translate", i, lang="eng").status_code == 400, "English isn't translated into English")
check(not db.q("SELECT 1 FROM changes WHERE status='pending'"), "nothing is left half done")
check("translate" in history.TIMES, "translations are among the changes worth watching")
T.done()
