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
check(len(left) == 1 and "jeszcze pracuje" in T.shown(pol(i)["detail"]), f"already running: the copies stay and the page says why -> {say(i)}")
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
check(raw(path) == was and not changes(i, "pending") and time.time() - t < 10 and "nie odpowiada" in T.shown(pol(i)["detail"]),
      f"Bazarr is off: said so at once -> {say(i)}")

# ------------------------------------------------------------------ the sound tells nothing: compare with the other language
i, path, b = film(en=EN, quiet=True)
results.put("radarr", i, "eng", status="in_sync", detail=results.JUDGED, sig=T.engine_mod.local_sig(path.replace(".pl.srt", ".mkv")))
b.offers = [offer("good")]
ask(i)
check(pol(i)["status"] == "replaced" and "Dźwięk nie wystarczył" in T.shown(pol(i)["detail"]), f"a candidate is compared with English -> {say(i)}")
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
check(page(i, "pol").count('title="polski"') > 1, "every row says its language")
check("Dobre.Wydanie" in html and "Niemieckie" not in html, "only this language is on it")
check("<script>alert" not in html, "names from the internet are escaped")
at = engine.offers["radarr", i, "pol"]["at"]
check(post("pick", i, at=at, n=1).status_code == 400 and not b.changes(), "nothing can be chosen in dry run")
settings.set("dry_run", False)
check(post("pick", i, at=at - 1, n=1).status_code == 400 and post("pick", i, at=at, n=7).status_code == 400
      and post("pick", i, at=at, n="1").status_code == 400, "an old list or a made-up number is refused")
check(post("pick", i, at=at, n=1).status_code == 200 and pol(i)["status"] == "replaced", f"the chosen one is used -> {say(i)}")
check("Z Bazarra: napisy24, Dobre.Wydanie" in c.get(f"/item/radarr/{i}").text, "the film's page says where they are from")
check([x for m, p, x in b.calls if (m, p) == ("POST", "providers/movies")][0]["subtitle"] == "good", "it's the one that was clicked")
undo(i)
check(raw(path) == was, "undone")

b.write = lambda what: T.write(path, [(x, y, f"Wybrane {z}") for x, y, z in BAD])
post("offers", i)
post("pick", i, at=engine.offers["radarr", i, "pol"]["at"], n=0)
check(pol(i)["status"] == "review" and "Wybrane" in raw(path).decode(), f"your choice stays when it isn't in sync, for you to judge -> {say(i)}")
check("nic nie zmieniono" not in c.get(f"/item/radarr/{i}").text.lower(), "...and nothing claims that nothing was changed")
undo(i)
check(raw(path) == was, "...and can be undone")
settings.set("bazarr_daily_limit", 1)
calls = len(b.changes())
post("offers", i)
post("pick", i, at=engine.offers["radarr", i, "pol"]["at"], n=0)
check(len(b.changes()) == calls and raw(path) == was, "the daily limit counts for your choices too")
settings.set("bazarr_daily_limit", 1000)

# Bazarr corrects the times of what it has just saved, while Napisync is measuring it: that version stays, and nothing claims otherwise
i, path, b = film(en=EN)
b.offers = [offer("good", 80, release="Dobre.Wydanie")]
LATER, weigh = [(x + 1.0, y + 1.0, f"Poprawione {z}") for x, y, z in PL], engine.weigh


def meddled(*a, **k):
    out = weigh(*a, **k)
    T.write(path, LATER)
    return out


b.write = lambda what: T.write(path, PL)
engine.weigh = meddled
post("offers", i)
post("pick", i, at=engine.offers["radarr", i, "pol"]["at"], n=0)
engine.weigh = weigh
check("Poprawione" in raw(path).decode(), "what somebody else saved meanwhile isn't overwritten")
html = c.get(f"/item/radarr/{i}").text
check(pol(i)["status"] == "unchecked" and "teraz inna wersja" in html, f"the old result isn't about this file: it waits to be checked -> {say(i)}")
check("zostają takie, jakie były" not in html and "Ostatnia próba" not in html, "nothing claims that the file is as it was")
back = [x for x in changes(i) if x["kind"] == "bazarr"]
check(bool(back), "the version from before can still be brought back")

# an order that failed, and then a fix that worked: the failure is history
results.order_failed("radarr", i, "pol", "why not")
check("why not" in c.get(f"/item/radarr/{i}").text, "a failed order is on the page")
engine.enqueue("fix_now", "radarr", i, "pol", None)
T.drain()
check(pol(i)["status"] == "fixed" and "why not" not in c.get(f"/item/radarr/{i}").text, f"...until the subtitles are fixed -> {say(i)}")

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
check(pol(i)["status"] == "replaced" and "Tłumaczenie automatyczne" in T.shown(pol(i)["detail"]), f"translated, and it says so -> {say(i)}")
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

# ------------------------------------------------------------------ B46: a translator that puts its API key in the message
KEYS = ("AI" "zaSyMadeUp-0123456789abcdefghijklmnop", "AQ" ".Ab8MadeUp_0123456789-abcdefghijklmnopqrstuvwxyz")


def everything():
    """All the text in the database."""
    return " ".join(str(v) for t in ("activity", "results", "files", "changes") for r in db.q(f"SELECT * FROM {t}") for v in r.values())


def translatable(**kw):
    i, path, b = film(en=EN, **kw)
    engine.enqueue("check_now", "radarr", i)
    T.drain()
    b.subtitles = [{"code2": "en", "path": path.replace(".pl.", ".en."), "id": 5, "embedded_track_id": None, "forced": False, "hi": False}]
    return i, path, b


for key in KEYS:
    i, path, b = translatable()
    was, b.write = raw(path), b.gemini_fails(path, key)
    post("translate", i)
    check(raw(path) == was, "Gemini failed and removed the file: it's back, byte for byte")
    seen = everything() + c.get("/activity").text + c.get(f"/item/radarr/{i}").text + page(i)
    check(key[:14] not in seen and "googleapis" not in seen, f"no trace of the key {key[:4]}..., nor of the address")
    check("przeciążony (503)" in c.get(f"/item/radarr/{i}").text and "przeciążony (503)" in page(i), "the reason is next to the file, on both pages")
engine.enqueue("check_now", "radarr", i)
T.drain()
check("przeciążony" in page(i), "a measurement leaves it there")
b.write = lambda what: T.write(path, PL)
post("translate", i)
check(pol(i)["status"] == "replaced" and 'class="failed"' not in c.get(f"/item/radarr/{i}").text + page(i), f"a translation that works puts it away -> {say(i)}")
i, path, b = translatable()
b.write = b.gemini_fails(path, KEYS[0], 429, "Too Many Requests")
post("translate", i)
check("Limit zapytań" in page(i), "the limit has its own words")
i, path, b = translatable()
b.write = lambda what: "Gemini API key is missing"
post("translate", i)
check("Gemini API key is missing" in page(i), "Bazarr calls it done but brings nothing: what it said last is shown")

# ------------------------------------------------------------------ B48: the same failure, when nobody waits any longer
i, path, b = translatable()
was, b.delay, engine.WAIT_TRANSLATION = raw(path), 1.0, .7
b.write = b.gemini_fails(path, KEYS[0])
post("translate", i)
left = changes(i, "pending")
b.idle()
check(len(left) == 1 and not os.path.exists(path), "late: Bazarr has removed the file meanwhile")
engine.enqueue("late", left[0]["id"])
T.drain()
check(os.path.exists(path) and raw(path) == was and not changes(i) and not changes(i, "pending"), f"the old subtitle is back on its own -> {say(i)}")
check("przeciążony (503)" in page(i), "...and the page says why")

# ------------------------------------------------------------------ B47: the scheduler looks for late files
i, path, b = translatable()
b.delay, engine.WAIT_TRANSLATION = 2, 30
seen, real = [], bazarr.Bazarr.wait


def watched(self, order, *a, **k):
    engine.see_to_orders()          # the scheduler's minute comes round while the order is waited for
    seen.append(engine.queue_size())
    return real(self, order, *a, **k)


bazarr.Bazarr.wait = watched
post("translate", i)
bazarr.Bazarr.wait = real
check(seen == [0], f"an order that's being waited for isn't a late one -> {seen} in the queue")
T.drain()
i, path, b = translatable()
b.delay, engine.WAIT_TRANSLATION = 3, 1.8
post("translate", i)
check(len(changes(i, "pending")) == 1 and any(j["status"] == "running" for j in b.jobs), "Bazarr is still at it")
engine.see_to_orders()
check(engine.queue_size() == 0, f"nothing to do before Bazarr is done -> {engine.queue_size()} in the queue")
b.idle()
settings.set("check_hours", f"{(settings.local_now().hour + 2) % 24}-{(settings.local_now().hour + 3) % 24}")
engine.see_to_orders()
job = engine.take()
check(job is not None and job[1] == changes(i, "pending")[0]["id"], f"you asked for it, so it doesn't wait for the working hours -> {job}")
if job:
    engine.run_job(job)
T.drain()
settings.set("check_hours", "")
check(len(changes(i)) == 1, "...and the file is accounted for")
engine.WAIT_TRANSLATION = 30

# ------------------------------------------------------------------ B50: a search you clicked isn't queued a second time
i, path, b = film()
b.offers = [offer("good")]
seen, real = [], bazarr.Bazarr.wait
bazarr.Bazarr.wait = watched2 = lambda self, *a, **k: (engine.see_to_searches(), seen.append(engine.queue_size()), real(self, *a, **k))[2]
results.put("radarr", i, "pol", status="bazarr_queued")
engine.enqueue("bazarr_now", "radarr", i, False)
engine.see_to_searches()
check(engine.queue_size() == 1, f"it's waiting for its turn already -> {engine.queue_size()} in the queue")
T.drain()
bazarr.Bazarr.wait = real
check(seen == [0], f"it's running already -> {seen} in the queue")
i, path, b = film()
results.put("radarr", i, "pol", status="bazarr_wait")
engine.see_to_searches()
check(engine.queue_size() == 1, "one that's waiting for tomorrow's limit is still taken up")
b.offers = []
T.drain()

# ------------------------------------------------------------------ B51: what the page says after undoing
i, path, b = translatable()
b.offers = [offer("good", release="Moje.Wydanie")]
post("offers", i)
post("pick", i, at=engine.offers["radarr", i, "pol"]["at"], n=0)
mine = raw(path)
b.write = lambda what: T.write(path, [(x, y, f"Maszynowo {z}") for x, y, z in PL])
post("translate", i)
html = c.get(f"/item/radarr/{i}").text
tr = c.get(f"/api/changes/{changes(i)[-1]['id']}/back").json()
check(tr["now"]["title"].startswith("Tłumaczenie automatyczne") and tr["then"]["title"] == "Napisy z Bazarra" and "Moje.Wydanie" in tr["then"]["note"]
      and tr["lines"][0][0][2].startswith("Maszynowo") and tr["then"]["when"], f"undoing it: from the translation to that release -> {tr['then']}")
early = c.get(f"/api/changes/{changes(i)[0]['id']}/back")
check(early.status_code == 409 and "nowszą zmianę" in early.json()["error"], "the earlier one can't go first, and it says so before asking")
check("Moje.Wydanie" not in html and raw(path) != mine, "a translation isn't from that release any more")
undo(i)
html = c.get(f"/item/radarr/{i}").text
check(raw(path) == mine and "Z Bazarra: napisy24, Moje.Wydanie" in html, "the translation undone: it says again where these are from")
check(not (db.jload(pol(i)["verdict"], {}) or {}).get("windows"), "...and the measurement of the translation isn't shown for them")

# ------------------------------------------------------------------ what the line at the top says
now = settings.local_now()
settings.set("check_hours", f"{(now.hour + 2) % 24}-{(now.hour + 3) % 24}")
for k in range(4):
    engine.enqueue("check", "radarr", k + 1)
top = c.get("/api/status").json()["now"]
check(top == f"4 czekają na {(now.hour + 2) % 24}:00", f"what waits for the hours, and for which -> {top}")
engine.current, engine.current_since = ("translate", "radarr", i, "pol"), time.time()
engine.at("radarr", {"file_id": i, "item_id": i}, "translate", 40, 80, "pol")
engine.progress["since"] -= 75
engine.enqueue("check_now", "radarr", i)
st = c.get("/api/status").json()
check("(1 w kolejce, 4 czekają na" in st["now"], f"what comes next, apart from that -> {st['now']}")
check(st["progress"]["text"] == "Bazarr tłumaczy, 50%, 1 min 15 s", f"how far, and for how long -> {st['progress']['text']}")
engine.current = engine.progress = None
settings.set("check_hours", "")
T.drain()

# ------------------------------------------------------------------ B49: the list shows as soon as it's there
i, path, b = film(en=EN)
b.offers = [offer("good", release="Od.Razu")]
seen, put = [], db.x


def looks(sql, *a):
    out = put(sql, *a)
    if sql.startswith("UPDATE files SET updated_at") and not seen:       # this is what makes the browser look again
        seen.append(page(i))
    return out


T.engine_mod.db.x = looks
post("offers", i)
T.engine_mod.db.x = put
check(bool(seen) and "Od.Razu" in seen[0], "the page that looks at that very moment gets the list")
engine.offers.pop(("radarr", i, "pol"))
engine.enqueue("offers", "radarr", i, "pol")
engine.current = ("check_now", "radarr", i)
check("Czeka w kolejce, bo najpierw kończy się: Sprawdzam" in page(i), "a list that waits for something else says so")
engine.current = None
T.drain()
check("Inne napisy: polskie" in page(i) and "Inne napisy: angielskie" in page(i, "eng"), "it says which language it's about")

check(post("translate", i, lang="eng").status_code == 400, "English isn't translated into English")
# ------------------------------------------------------------------ nothing fits: not measured and searched again with every scan
def scan(i):
    """How often a scan of the library measures this film and asks Bazarr about it."""
    measured, asked, real = [], len(b.calls), T.engine_mod.sync.check
    T.engine_mod.sync.check = lambda *a, **k: measured.append(1) or {**real(*a, **k), "kind": "mismatch", "firm": False, "detail": "The words don't match."}
    engine.enqueue("check", "radarr", i)
    T.drain()
    T.engine_mod.sync.check = real
    return len(measured), sum(p == "providers/movies" for _, p, _ in b.calls[asked:])


settings.set("bazarr_replace", True)
errors = db.q1("SELECT COUNT(*) n FROM activity WHERE title='Internal error'")["n"]
i, path, b = film(en=EN)
was = raw(path)
b.offers = [offer("evil", 97)]
b.write = lambda what: T.write(path, [(x, y, f"Inne złe {z}") for x, y, z in BAD])
before = engine.bazarr_downloads_today()
first = scan(i)
check(first[0] and first[1] and pol(i)["status"] == "bad" and raw(path) == was, f"measured, searched, nothing fits, the old file is back -> {first}, {say(i)}")
check(scan(i) == (0, 0), "the next scan leaves it alone, although the file that came back has a new date")
check(engine.bazarr_downloads_today() == before + 1, "a search without a result isn't a download")
db.x("UPDATE bazarr_tried SET ts=ts-8*86400 WHERE file_id=?", (i,))
posted, later = len(b.changes()), scan(i)
check(later[1] == 2 and len(b.changes()) == posted, f"a week later Bazarr is asked again, once for each language, and what it brought before isn't downloaded again -> {later}, {b.changes()[posted:]}")
T.write(path, [(x, y, f"Nowe {z}") for x, y, z in BAD])
check(scan(i)[0] > 0, "a new file is measured at once")
check(db.q1("SELECT COUNT(*) n FROM activity WHERE title='Internal error'")["n"] == errors, "and none of it ended in an error")
settings.set("bazarr_replace", False)

check(not db.q("SELECT 1 FROM changes WHERE status='pending'"), "nothing is left half done")
check("translate" in history.TIMES, "translations are among the changes worth watching")
T.done()
