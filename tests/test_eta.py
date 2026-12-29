"""How long until it's done: the queue, a title, a season, a file.

Run:  python -m tests.test_eta
"""
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.helpers import check, db, engine, i18n, settings

from app import eta
from app.main import app

ZONE = ZoneInfo("Europe/Warsaw")
clock = {"now": datetime(2026, 1, 14, 12, 0, tzinfo=ZONE)}      # a Wednesday
settings.local_now = lambda: clock["now"]
settings.set("check_hours", "10-19")
settings.set("dry_run", True)
db.x("INSERT INTO items (app, item_id, title, sort_title, path, meta, enabled) VALUES ('sonarr', 1, 'Show', 'show', '/tv/Show', '{}', 1), "
     "('sonarr', 2, 'Other', 'other', '/tv2/Other', '{}', 1)")
for fid in range(1, 49):        # two seasons of 24
    db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr', ?, 1, ?, ?, 'E', '/tv/Show/x.mkv')", (fid, (fid - 1) // 24 + 1, (fid - 1) % 24 + 1))
db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr', 100, 2, 1, 1, 'E', '/tv2/Other/x.mkv')")

F = engine.eta


def text(*scope):
    with i18n.using("en"):
        return F.texts(lambda told: {"x": scope}).get("x", "")


def at(*scope):
    return datetime.fromtimestamp(F.look()[scope]["at"], ZONE).strftime("%d %H:%M")


def clear():
    engine.cancel()
    engine.paused = False
    engine.current = None
    engine.offline, engine.parked = {}, []
    F.done.clear()
    F._seen = None


def times(**kw):
    settings.set("_job_times", {k.replace("__", ":"): v for k, v in kw.items()})
    F._seen = None


# ------------------------------------------------------------------ nothing to go by, then something
check(F.look() == {} and text("all") == "", "an empty queue: nothing to say")
engine.enqueue("check_now", "sonarr", 1)
check(text("all") == text("file", "sonarr", 1) == "it isn't known yet how long it will take", f"no history: it says so -> {text('all')}")
clear()
for s in (100, 140):
    F.learn(("check_now", "sonarr", 1), s)
engine.enqueue("check_now", "sonarr", 1)
check("isn't known" in text("all"), "two jobs are not enough")
F.learn(("check", "sonarr", 1), 120)
check(text("file", "sonarr", 1) == "in the queue, until the result: about 2 min", f"three are, however the check was asked for -> {text('file', 'sonarr', 1)}")
engine.enqueue("check_now", "radarr", 5)
check(text("all") == "at least 2 min left", f"films say nothing of episodes: known so far -> {text('all')}")
clear()
for n in range(80):
    F.learn(("check", "sonarr", 1), 120)
kept = settings.get("_job_times")["check:sonarr:dry"]
check(len(kept) == eta.KEEP, f"only the last {eta.KEEP} are kept -> {len(kept)}")
settings.set("_job_times", "rubbish")
F._seen = None
engine.enqueue("check_now", "sonarr", 1)
check("isn't known" in text("all"), "a damaged record is as good as none")
times(check__sonarr__dry=[None, "x", 120, 120, 120])
check("2 min" in text("all"), "...and so are single wrong entries")
clear()

# ------------------------------------------------------------------ the order of the queue
times(check__sonarr__dry=[120] * 5)
for fid in range(1, 25):
    engine.enqueue("check_now", "sonarr", fid)
engine.enqueue("check_now", "sonarr", 100)
check([at("file", "sonarr", n) for n in (1, 2, 24)] == ["14 12:02", "14 12:04", "14 12:48"], "each file waits for those before it")
check(at("season", "sonarr", 1, 1) == at("item", "sonarr", 1) == "14 12:48" and at("all") == at("item", "sonarr", 2) == "14 12:50", "a season ends with its last file, the queue with the last of all")
check(text("season", "sonarr", 1, 1) == "24 of 24 to go: about 50 min left, done around 12:50", f"in words -> {text('season', 'sonarr', 1, 1)}")
with i18n.using("pl"):
    pl = F.texts(lambda told: {"s": ("season", "sonarr", 1, 1), "f": ("file", "sonarr", 1)})
check(pl == {"s": "zostało 24 z 24, jeszcze ok. 50 min, koniec ok. 12:50", "f": "w kolejce, do wyniku: ok. 2 min"}, f"...and in Polish -> {pl}")
last = engine.snapshot()[0][1][-1][0]
engine.run_next(last)
check(at("file", "sonarr", 100) == "14 12:02" and at("file", "sonarr", 1) == "14 12:04", "“Next” changes the order at once")
engine.cancel(ids=[engine.snapshot()[0][1][5][0]])
check(at("all") == "14 12:48", "removing one makes it shorter at once")
clear()
engine.enqueue("fix_now", "sonarr", 1)
check("2 min" in text("all"), "a fix never timed yet: as long as a check")
times(check__sonarr__dry=[120] * 5, fix_now__sonarr__dry=[180] * 3)
check("3 min" in text("all"), "...until fixes have their own times")
settings.set("dry_run", False)
F._seen = None
check("isn't known" in text("all"), "a dry run says nothing of the real thing")
settings.set("dry_run", True)
clear()

# ------------------------------------------------------------------ how much of it is done
for fid in range(1, 25):
    engine.enqueue("check_now", "sonarr", fid)
real, engine.job_check_now = engine.job_check_now, lambda *a: None
settings.set("_job_times", {"check:sonarr:dry": [120] * 50})
for _ in range(12):
    engine.run_job(engine.take())
check(text("season", "sonarr", 1, 1).startswith("12 of 24 to go: "), f"half of the season -> {text('season', 'sonarr', 1, 1)}")
while job := engine.take():
    engine.run_job(job)
check(F.look() == {} and not F.done, "done: nothing is left, also in the count")
for fid in (1, 2, 3):
    engine.enqueue("check_now", "sonarr", fid)
check(text("season", "sonarr", 1, 1).startswith("3 of 3 to go: "), "three more later: a new count")
engine.job_check_now = real
clear()

# ------------------------------------------------------------------ the running job
times(check__sonarr__dry=[120] * 5)
engine.current, engine.current_since = ("check_now", "sonarr", 1), time.time() - 60
check(text("file", "sonarr", 1) == "about 1 min left", f"half way through -> {text('file', 'sonarr', 1)}")
engine.current_since = time.time() - 900
F._seen = None
check(text("file", "sonarr", 1) == "less than a minute left", f"longer than usual: soon, never below zero -> {text('file', 'sonarr', 1)}")
clear()


def fails(*a):
    raise RuntimeError("no")


before = settings.get("_job_times")
engine.job_check_now = fails
engine.run_job(("check_now", "sonarr", 1))
check(settings.get("_job_times") == before, "a job that failed says nothing about how long they take")
engine.job_check_now = lambda *a: None
learn, settings.set = settings.set, fails
engine.run_job(("check_now", "sonarr", 1))
settings.set = learn
check(engine.current is None, "a database that can't be written doesn't stop the queue")
engine.job_check_now = real
clear()

# ------------------------------------------------------------------ listening to whole films, for the first time
clear()
times()
engine.current, engine.current_since = ("deep", "radarr", 5), time.time() - 120
engine.enqueue("deep", "radarr", 6)
engine.progress = {"app": "radarr", "file_id": 5, "item_id": 5, "what": "listen", "n": 2, "of": 100, "lang": None, "since": time.time()}
check("isn't known" in text("file", "radarr", 5), f"two minutes of a film say nothing yet -> {text('file', 'radarr', 5)}")
engine.progress = {**engine.progress, "n": 20}
F._seen = None
check(text("file", "radarr", 5) == "about 8 min left" and "18 min" in text("file", "radarr", 6), f"a fifth of it does: for this film and the next one -> {text('file', 'radarr', 5)}; {text('file', 'radarr', 6)}")
engine.enqueue("deep", "sonarr", 1)
check("at least" in text("all"), f"...but not for episodes -> {text('all')}")
engine.progress = None
clear()

# ------------------------------------------------------------------ the whole title at once
times(check__sonarr__dry=[120] * 5)
engine.enqueue("survey_now", "sonarr", 1)
check(F.look()[("item", "sonarr", 1)]["left"] == 48 and at("all") == "14 13:36", f"“Check everything” is one job, but counts as its 48 files -> {at('all')}")
engine.enqueue("check_now", "sonarr", 1)
check(F.look()[("item", "sonarr", 1)]["left"] == 48 and at("all") == "14 13:36", "a file that's already in the queue isn't counted twice")
clear()

# ------------------------------------------------------------------ working hours
clock["now"] = datetime(2026, 1, 14, 18, 30, tzinfo=ZONE)
F._seen = None
for fid in range(1, 25):
    engine.enqueue("check", "sonarr", fid)
check(at("season", "sonarr", 1, 1) == "15 10:18", f"30 minutes today, 18 tomorrow -> {at('season', 'sonarr', 1, 1)}")
check(text("season", "sonarr", 1, 1) == "24 of 24 to go: about 50 min of work, done around tomorrow 10:20", f"in words -> {text('season', 'sonarr', 1, 1)}")
engine.enqueue("check_now", "sonarr", 100)
check(at("file", "sonarr", 100) == "14 18:32" and at("season", "sonarr", 1, 1) == "15 10:20", "what you click goes first and doesn't wait for the hours")
settings.set("check_days", [4])
F._seen = None
check(at("season", "sonarr", 1, 1) == "16 10:48" and "done around Fri" not in text("file", "sonarr", 100), f"only on Fridays -> {at('season', 'sonarr', 1, 1)}")
settings.set("check_days", [0, 1, 2, 3, 4, 5, 6])
engine.paused = True
check(text("season", "sonarr", 1, 1) == "24 of 24 to go: background work is paused" and "2 min" in text("file", "sonarr", 100), "paused: said instead of a time, but not of what you click")
clear()
clock["now"] = datetime(2026, 3, 28, 18, 0, tzinfo=ZONE)       # the clocks change that night
for fid in range(1, 47):
    engine.enqueue("check", "sonarr", fid)
check(at("all") == "29 10:32", f"the night the clocks change -> {at('all')}")
clear()
clock["now"] = datetime(2026, 1, 14, 12, 0, tzinfo=ZONE)
settings.set("check_hours", "10-19")
real_allowed, settings.checks_allowed = settings.checks_allowed, lambda t: False
engine.enqueue("check", "sonarr", 1)
check(text("all") == "the schedule leaves no time for it", "hours that never come don't hang it")
settings.checks_allowed = real_allowed
clear()
times(check__sonarr__dry=[300] * 5)
clock["now"] = datetime(2026, 1, 14, 20, 0, tzinfo=ZONE)
for n in range(12_000):
    engine.enqueue("check", "sonarr", 200_000 + n)
check("of work, done around" in text("all"), f"a queue for a hundred days is long, not endless -> {text('all')}")
clear()
settings.set("quiet_hours", "1-7")
times(check__sonarr__dry=[300] * 5, generate__sonarr__dry=[600] * 5)
for n in range(460):
    engine.enqueue("check", "sonarr", 200_000 + n)
engine.enqueue("generate", "sonarr", 100)
check(at("file", "sonarr", 100) == "15 01:10", f"generating has its own hours and doesn't wait for checks that rest -> {at('file', 'sonarr', 100)}")
clear()
settings.set("quiet_hours", "")
clock["now"] = datetime(2026, 1, 14, 12, 0, tzinfo=ZONE)
for fid in range(1, 5):
    engine.enqueue("check_now", "sonarr", fid)
F.done.update({("sonarr", 5), ("sonarr", 6)})
engine.enqueue("clips_later", "sonarr", 5)
check(text("season", "sonarr", 1, 1).startswith("4 of 6 to go"), f"clips of a finished file don't make it unfinished -> {text('season', 'sonarr', 1, 1)}")
clear()
engine.offline, engine.parked = {"/tv": 1}, [("/tv", ("check", "sonarr", 1))]
check(text("file", "sonarr", 1) == "waiting for the library, it doesn't answer", "the library is away")
clear()

# ------------------------------------------------------------------ the pages
c = TestClient(app)
T.login(c)
for fid in (25, 26, 100):
    engine.enqueue("check_now", "sonarr", fid)
settings.set("ui_language", "en")
e = c.get("/api/status").json()["eta"]
check(set(e) == {"all"}, f"any page: only the whole queue -> {e}")
e = c.get("/api/status?item=sonarr/1").json()["eta"]
check(set(e) == {"all", "s2", "f25", "f26"}, f"a title's page: its own seasons and files -> {e}")
for odd in ("sonarr/x", "sonarr/1%20OR%201", "x/1", "sonarr/" + "9" * 40, "/", "sonarr/²"):
    r = c.get("/api/status?item=" + odd)
    check(r.status_code == 200 and set(r.json()["eta"]) == {"all"} and not r.json()["plan"], f"nonsense gets nothing -> {odd[:20]}")
p = c.get("/api/status?item=sonarr/1").json()["plan"]
check(len(p) == 1 and p[0]["name"] == "Show" and [s["name"] for s in p[0]["seasons"]] == ["Season 2"] and len(p[0]["seasons"][0]["files"]) == 2 and p[0]["text"].startswith("2 of 2 to go"),
      f"the whole title, its seasons and episodes in one place -> {p}")
p = c.get("/api/status?item=tasks").json()["plan"]
check([t["name"] for t in p] == ["Show", "Other"] and p[1]["url"] == "/item/sonarr/2", "on Tasks: every title in the queue, in the order they end")
check("plan" in c.get("/api/status").json() and not c.get("/api/status").json()["plan"], "other pages don't ask for it")
F.PLAN = 1
p = c.get("/api/status?item=tasks").json()["plan"]
check(sum(len(s["files"]) for t in p for s in t["seasons"]) == 1 and sum(s["more"] for t in p for s in t["seasons"]) == 2, "a long list is cut short, and says by how much")
F.PLAN = 100
check("data-plan" in c.get("/tasks").text and "data-plan" in c.get("/item/sonarr/1").text, "both pages have a place for it")
page = c.get("/item/sonarr/1").text
check(all(f'data-eta="{k}"' in page for k in ("s1", "s2", "f1", "f48")) and 'data-eta="all"' in c.get("/tasks").text, "the pages have places for it")
clear()

# ------------------------------------------------------------------ a big library
db.db().executemany("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr', ?, ?, ?, 1, 'E', '/x')",
                    [(n, 1000 + n // 100, n % 100 // 20) for n in range(1000, 11000)]) if hasattr(db, "db") else \
    [db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr', ?, ?, ?, 1, 'E', '/x')", (n, 1000 + n // 100, n % 100 // 20)) for n in range(1000, 11000)]
for n in range(1000, 11000):
    engine.enqueue("check", "sonarr", n)
F.look()
F._seen = None
t = time.thread_time()        # its own work, not the wait for a processor busy with the other tests
F.look()
one = time.thread_time() - t
t = time.thread_time()
for _ in range(20):
    F.look()
again = (time.thread_time() - t) / 20
print(f"     10 000 jobs: {one * 1000:.0f} ms, unchanged {again * 1000:.1f} ms")
check(one < 1.5 and again < .1, "10 000 jobs are counted quickly, and not again while nothing changes")
check(at("all") == at("file", "sonarr", 10999), "...to the last one")
check([eta.words(s) for s in (30, 60, 480, 1150, 1260, 4700, 3600, 50000)] == ["1 min", "1 min", "8 min", "19 min", "25 min", "1 h 20 min", "1 h", "14 h"],
      f"no more exact than a guess -> {[eta.words(s) for s in (30, 60, 480, 1150, 1260, 4700, 3600, 50000)]}")
T.done()
