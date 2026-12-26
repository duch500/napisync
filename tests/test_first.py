"""Single clicks go before big orders, "First" puts a title or a season in front, and checks survive a restart.

Run:  python -m tests.test_first
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time

STEP = sys.argv[1] if len(sys.argv) > 1 else ""

if __name__ != "__main__" or not STEP:
    from fastapi.testclient import TestClient

from tests import helpers as T
from tests.helpers import check, db, engine, settings

from app import library, results, sync, unfinished

settings.set("ui_language", "en")
settings.set("second_language", "eng")
settings.set("dry_run", False)


def library_of(shows=2, episodes=20, season=10):
    for s in range(1, shows + 1):
        db.x("INSERT INTO items (app, item_id, title, sort_title, path, meta, enabled) VALUES ('sonarr', ?, ?, ?, ?, '{}', 1)", (s, f"Show {s}", f"show {s}", f"/tv/{s}"))
        for e in range(episodes):
            db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr', ?, ?, ?, ?, ?, '/tv/x.mkv')",
                 (s * 100 + e, s, e // season + 1, e % season + 1, f"S{e // season + 1:02}E{e % season + 1:02}"))


def lane(name):
    return [job for _, job in engine.lanes[name]]


def files(name):
    return [job[2] for job in lane(name)]


def step():
    """One life of the program. Prints what waits and what was run."""
    ran = []
    if STEP == "dies":           # the check itself brings the program down
        library_of()
        engine.enqueue("check_now", "sonarr", 100)
        engine.enqueue("check_now", "sonarr", 101)
    engine._worker = engine._scheduler = engine._backfill_extras = lambda: None
    engine.start()
    waiting = [list(j) for n in engine.LANES for j in lane(n)]

    def measure(app, fid, *a):
        ran.append(fid)
        if fid == 100:
            print(json.dumps({"waiting": waiting, "ran": ran}), flush=True)
            os._exit(137)
    engine.measure_file = measure
    while job := engine.take():
        engine.run_job(job)
    print(json.dumps({"waiting": waiting, "ran": ran, "status": results.rows("sonarr", 100)["pol"]["status"]}), flush=True)


if STEP:
    step()
    raise SystemExit(0)

from app.main import app  # noqa: E402

library_of()
c = TestClient(app)
H = T.login(c)


def post(url, **data):
    r = c.post(url, headers=H, json=data)
    return r.status_code, r.json()


def clear():
    engine.cancel()
    engine.current, engine.paused, engine.offline, engine.parked = None, False, {}, []
    engine.hurried.clear()
    engine.returned.clear()
    engine.eta.done.clear()


season = list(range(100, 110))
settings.set("_job_times", {"check:sonarr:real": [120] * 5})

# ------------------------------------------------------------------ one click before a big order
post("/api/files/check", app="sonarr", ids=season)
check(files("many") == season and not lane("urgent"), f"a season is a big order -> {files('many')}")
post("/api/files/check", app="sonarr", ids=[200])
check(engine.take() == ("check_now", "sonarr", 200), "a single episode clicked later is next all the same")
post("/api/files/check", app="sonarr", ids=[105])
check(files("urgent") == [105] and 105 not in files("many") and len(files("many")) == 9, "an episode that waits in the big order is moved, not measured twice")
post("/api/files/check", app="sonarr", ids=[105])
post("/api/files/check", app="sonarr", ids=season)
check(files("urgent") == [105] and len(files("many")) == 9, "clicked again, alone or with its season: still once")
engine.enqueue("check", "sonarr", 103)
check(not lane("light"), "a scan doesn't add a check that waits already")
clear()
engine.enqueue("check", "sonarr", 100)
engine.enqueue("check_once", "sonarr", 101)
post("/api/files/check", app="sonarr", ids=[100])
post("/api/files/check", app="sonarr", ids=[101])
check(files("urgent") == [100, 101] and not lane("light"), "a check on schedule that you click is done once, now")
clear()
post("/api/files/check", app="sonarr", ids=season)
post("/api/files/fix", app="sonarr", ids=[104], lang="pol")
check(lane("urgent") == [("fix_now", "sonarr", 104, "pol", None)], "a single fix goes first, too")
clear()
sure = {"kind": "offset", "offset": 2.0, "firm": True, "detail": "x", "windows": [{"status": "ok", "mode": "text", "offset": 2.0, "at": 60 * n, "score": 9} for n in range(1, 6)], "accept": [.7, .3], "duration": 1200}
real, sync.sure = sync.sure, lambda v: bool(v)
for fid in season[:3]:
    results.put("sonarr", fid, "pol", status="out_of_sync", verdict=json.dumps(sure))
code, said = post("/api/files/fix", app="sonarr", ids=season, sure=True)
check(said["queued"] == 3 and files("many") == season[:3], f"“Fix the certain ones” is a big order -> {lane('many')}")
clear()
post("/api/files/fix", app="sonarr", ids=season[:1], sure=True)
check(files("urgent") == season[:1] and not lane("many"), "...unless it's about one file")
sync.sure = real
clear()

# ------------------------------------------------------------------ hours, pause, Stop
closed, settings.checks_allowed = settings.checks_allowed, lambda t: False
engine.paused = True
engine.enqueue("check_now", "sonarr", 100, many=True)
ready, checks, heavy = engine.queue_split()
check((ready, checks, heavy) == (1, 0, 0) and not engine.waiting_for_schedule(), "a big order doesn't count as waiting for the hours")
job = engine.take()
engine.lane = engine.taken
ok = True
try:
    engine.checkpoint()
except BaseException:  # noqa: BLE001
    ok = False
engine.lane = "urgent"
check(job and ok, "it's done outside the hours and when paused, like every click")
engine.enqueue("check", "sonarr", 100)
check(engine.take() is None, "work on schedule still waits")
settings.checks_allowed = closed
clear()

# ------------------------------------------------------------------ "First"
for fid in list(range(100, 120)) + list(range(200, 220)):
    engine.enqueue("check_now", "sonarr", fid, many=True)
engine.enqueue("check_now", "sonarr", 119)
plan = c.get("/api/status?item=tasks").json()["plan"]
check([(t["name"], bool(t["first"])) for t in plan] == [("Show 1", False), ("Show 2", True)], f"the button is where it changes something -> {[(t['name'], t['first']) for t in plan]}")
check([[bool(s["first"]) for s in t["seasons"]] for t in plan] == [[False, True], [True, True]], "seasons have it, too, when there are several")
code, said = post("/api/tasks/first", **plan[1]["seasons"][1]["first"]["body"])
check(code == 200 and said["moved"] == 10 and files("many")[:11] == [*range(210, 220), 100], f"a season goes to the front, in its own order -> {files('many')[:12]}")
check(files("urgent") == [119], "single clicks stay ahead")
post("/api/tasks/first", app="sonarr", item_id=2, season=None)
check(sorted(files("many")[:20]) == list(range(200, 220)) and len(files("many")) == 39, "the whole title; nothing is lost or doubled")
for bad in ({"app": "x", "item_id": 1}, {"app": "sonarr", "item_id": "1"}, {"app": "sonarr", "item_id": 1, "season": "1 OR 1"}, {"app": "sonarr", "item_id": True}, {}):
    check(post("/api/tasks/first", **bad)[0] == 400, f"nonsense is refused -> {bad}")
clear()
settings.checks_allowed = lambda t: False
for fid in (100, 200, 201):
    engine.enqueue("check", "sonarr", fid)
engine.enqueue("check_now", "sonarr", 101)
plan = c.get("/api/status?item=sonarr/2").json()["plan"]
check("wake up" in plan[0]["first"]["ask"], "work that waits for the hours: the button asks first")
post("/api/tasks/first", **plan[0]["first"]["body"])
check(files("many") == [200, 201] and files("light") == [100], "...and then it doesn't wait for them")
settings.checks_allowed = closed
clear()

# ------------------------------------------------------------------ "First" before the title is split into files
engine.sync_files = lambda *a, **k: None
for fid in season:
    engine.enqueue("check_now", "sonarr", fid, many=True)
engine.enqueue("survey_now", "sonarr", 2)
plan = c.get("/api/status?item=tasks").json()["plan"]
check([t["name"] for t in plan] == ["Show 1", "Show 2"], "a title that isn't split yet waits behind the others in the forecast, too")
engine.first("sonarr", 2, 2)
plan = c.get("/api/status?item=tasks").json()["plan"]
check(plan[0]["name"] == "Show 1" and plan[1]["seasons"][0]["name"] == "Season 2", f"the forecast knows which season goes first -> {[(t['name'], [s['name'] for s in t['seasons']]) for t in plan]}")
job = engine.take()
engine.run_job(job)
check(job[0] == "survey_now" and files("many")[:11] == [*range(210, 220), 100], f"and it does, once its files are in the queue -> {files('many')[:12]}")
check(not engine.hurried, "...only that once")
clear()
engine.enqueue("survey_now", "sonarr", 2)
engine.first("sonarr", 2)
engine.cancel()
check(not engine.hurried, "taken off the queue: forgotten")
db.x("DELETE FROM files WHERE file_id IN (SELECT file_id FROM files WHERE item_id=2 AND file_id>200)")
engine.enqueue("survey_now", "sonarr", 2)
engine.run_job(engine.take())
check(files("urgent") == [200], "a title with one file is a single click")
clear()

# ------------------------------------------------------------------ what is written down
for fid in season[:3]:
    engine.enqueue("check_now", "sonarr", fid, many=True)
engine.enqueue("check_now", "sonarr", 109)
engine.enqueue("check", "sonarr", 108)
engine.enqueue("fix_now", "sonarr", 107, "pol", None)
engine.enqueue("translate", "sonarr", 106, "pol")
engine.enqueue("cut_cc", "sonarr", 106, None)
engine.enqueue("pick", "sonarr", 106, "pol", 1, 1)
engine.current, engine.lane = ("check_now", "sonarr", 105), "many"
engine.shutdown()
engine.current, engine.lane = None, "urgent"
saved = unfinished.load()
check(saved == [("urgent", ("check_now", "sonarr", 109)), ("many", ("check_now", "sonarr", 105)), *[("many", ("check_now", "sonarr", n)) for n in season[:3]], ("light", ("check", "sonarr", 108))],
      f"stopping writes down the checks, the running one first, and nothing that changes files -> {saved}")
memory = settings.get(unfinished.KEY)
clear()
check(unfinished.load() == [], "a queue you cleared doesn't come back")
settings.set(unfinished.KEY, {**memory, "many": memory["many"] + [["check_now", "sonarr", 9999], ["fix_now", "sonarr", 100], ["check_now", "sonarr"], "x", ["check_now", "sonarr", [1]], ["check_now", "radarr", 100]]})
engine.take_up_again()
check([(n, *j) for n in engine.LANES for j in lane(n)] == [(n, *j) for n, j in saved], "after a restart they wait where they were; damaged entries, files that are gone and anything but checks are left out")
clear()
for junk in ("x", [1], {"many": "x"}, {"nowhere": [["check_now", "sonarr", 100]]}, None):
    settings.set(unfinished.KEY, junk)
    engine.take_up_again()
check(files("urgent") == [100], "rubbish in the database doesn't stop the start")
clear()

# ------------------------------------------------------------------ the disks aren't there yet after the restart
settings.set(unfinished.KEY, {"many": [["check_now", "sonarr", 100], ["check_now", "sonarr", 101]]})
engine.take_up_again()


def away(*a):
    raise library.LibraryOffline("/tv")


real, engine.measure_file = engine.measure_file, away
while job := engine.take():
    engine.run_job(job)
check([j for _, j in engine.parked] == [("check_now", "sonarr", 100), ("check_now", "sonarr", 101)], "the library isn't mounted yet: they wait for it instead of getting lost")
engine.keep_checks(force=True)
check(len(unfinished.load()) == 2, "...also through another restart")
engine.back_online("/tv")
check(files("many") == [100, 101], "and go on when it's back")
clear()
engine.enqueue("check_now", "sonarr", 100)
engine.run_job(engine.take())
check(not engine.parked, "a click on a library that's away isn't kept, as before")
engine.measure_file = real
clear()

# ------------------------------------------------------------------ the database fails
engine.enqueue("check_now", "sonarr", 100, many=True)


def full(lanes):
    raise sqlite3.OperationalError("disk full")


save, unfinished.save = unfinished.save, full
engine.keep_checks(force=True)
unfinished.save = save
check(files("many") == [100], "a full disk while writing them down is no reason to stop")
clear()
for n in range(10_000):
    engine.enqueue("check", "sonarr", 100_000 + n)
engine.keep_checks(force=True)
engine.enqueue("check", "sonarr", 1)
t = time.thread_time()
engine.keep_checks(force=True)
took = time.thread_time() - t
check(took < .5, f"10 000 checks are written down quickly -> {took * 1000:.0f} ms")
clear()

# ------------------------------------------------------------------ real restarts: a check that kills the program isn't tried for ever
env = {**os.environ, "NAPISYNC_TEST_CFG": tempfile.mkdtemp(prefix="napisync-cfg-"), "NAPISYNC_TEST_MEDIA": tempfile.mkdtemp(prefix="napisync-media-")}


def life(name):
    p = subprocess.run([sys.executable, "-m", "tests.test_first", name], env=env, capture_output=True, text=True, timeout=120)
    said = [x for x in p.stdout.splitlines() if x.startswith("{")]
    if not said:
        print(p.stdout[-800:], p.stderr[-2000:])
    return p.returncode, json.loads(said[-1]) if said else {}


lives = [life("dies"), life("again"), life("again"), life("quiet")]
check(lives[0][0] == 137 and lives[1][1].get("waiting") == [["check_now", "sonarr", 100], ["check_now", "sonarr", 101]], f"killed in the middle: both checks are back -> {lives[1]}")
check([x[0] for x in lives] == [137, 137, 0, 0] and lives[2][1].get("ran") == [101] and lives[2][1].get("status") == "error",
      f"the one that killed it twice is left alone, the other is done -> {lives[2]}")
check(lives[3][1].get("waiting") == [], f"all done: nothing comes back any more -> {lives[3]}")
T.done()
