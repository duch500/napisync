"""Trouble around the program: the database locked or the disk full, one of the services broken, ffmpeg that fails or hangs, a wrong clock.
Whatever it is, the work goes on afterwards, and nothing is said about subtitles that nobody could check.

Run:  python -m tests.test_steady
"""
import asyncio
import os
import sqlite3
import threading
import time

from tests import helpers as T
from tests.helpers import CFG, MEDIA, check, db, engine, movie, settings, state

from app import arr, asr, bazarr, main, media, results, writer  # noqa: E402

os.environ["SUBARR_SEARCH_ROOTS"] = MEDIA
EN = T.talk(1500)
settings.set("subtitle_language", "eng")
for k in ("sonarr", "radarr"):
    settings.set(f"{k}_url", f"http://{k}.test")
    settings.set(f"{k}_api_key", "key")


def activity():
    return " | ".join(T.shown(f"{a['title']}: {a['message']}") for a in db.q("SELECT * FROM activity ORDER BY id DESC LIMIT 5"))


def health():
    r = asyncio.run(main.health())
    return 200 if isinstance(r, dict) else r.status_code


# ------------------------------------------------------------------ one service is broken, the other one works
class Service:
    def __init__(self, app, items):
        self.app, self.list, self.configured = app, items, True

    def tags(self):
        return []

    def items(self):
        if isinstance(self.list, Exception):
            raise self.list
        return self.list

    def files(self, _i):
        return [{"id": 1, "path": f"{MEDIA}/1/F.mkv", "size": 1}]


os.makedirs(f"{MEDIA}/1")
film = {"id": 1, "title": "Film", "path": f"{MEDIA}/1", "hasFile": True, "tmdbId": 5}
real = arr.client
for what, answer in (("is down", arr.ArrError("Sonarr: HTTP 500")), ("gives an object, not a list", {"error": "x"}), ("lists a series without a number", [{"title": "x"}])):
    for job in ("full_scan", "list_library"):
        db.x("DELETE FROM items")
        arr.client = lambda app, *_a, answer=answer: Service(app, answer if app == "sonarr" else [film])
        engine.enqueue(job)
        T.drain()
        check(db.q1("SELECT 1 FROM items WHERE app='radarr' AND item_id=1") is not None and "Sonarr" in activity(), f"{job}: Sonarr {what}, the films are read all the same")
engine.cancel()
arr.client = real

# ------------------------------------------------------------------ ffmpeg can't read the sound: that isn't the subtitles' fault
settings.set("sonarr_url", "")
settings.set("radarr_url", "")
movie(2, T.mkv(f"{MEDIA}/2/F.mkv", [("eng", 1, "")], seconds=12))
T.write(f"{MEDIA}/2/F.en.srt", EN)
clip_fn = engine_clip = type(engine).clip_fn
T.Speech(EN).install(1500)
pretend = type(engine).clip_fn
type(engine).clip_fn = clip_fn
run, calls = media.run, []


def full_disk(cmd, *a, **k):
    if cmd[0] == "ffmpeg":
        calls.append(cmd)
        return media.subprocess.CompletedProcess(cmd, 1, b"", b"a.wav: No space left on device\n")
    return run(cmd, *a, **k)


media.run = full_disk
engine.enqueue("check_now", "radarr", 2)
T.drain()
media.run = run
f = state(2)
check(f["status"] == "error" and f["sig"] is None and "No space left" in T.shown(f["detail"]) and "następnym skanie" in T.shown(f["detail"]), f"a full disk: said so, and tried again later -> {f['status']} {T.shown(f['detail'])}")
check(len(calls) <= 4, f"...without trying a dozen places first -> {len(calls)}")
type(engine).clip_fn = pretend
engine.enqueue("check_now", "radarr", 2)
T.drain()
check(state(2)["status"] == "in_sync", "...then it's checked as usual")
type(engine).clip_fn = clip_fn

# ------------------------------------------------------------------ ffmpeg or Whisper hangs
slow = os.path.join(CFG, "bin")
os.makedirs(slow)
with open(f"{slow}/ffmpeg", "w") as fh:
    fh.write("#!/bin/sh\nexec sleep 60\n")
os.chmod(f"{slow}/ffmpeg", 0o755)
path, media._ENV["PATH"] = media._ENV["PATH"], slow + ":" + media._ENV["PATH"]
os.environ["PATH"] = slow + ":" + os.environ["PATH"]
engine.enqueue("check_now", "radarr", 2)
worker = threading.Thread(target=T.drain)
worker.start()
time.sleep(1.5)
t = time.monotonic()
engine.stop_current()
worker.join(20)
check(not worker.is_alive() and time.monotonic() - t < 5, f"Stop ends an ffmpeg that hangs -> {time.monotonic() - t:.1f} s")
media.CLIP_WAIT = -14          # and half the length of a clip: a second
t = time.monotonic()
results.forget("radarr", file_ids=[2])
engine.enqueue("check_now", "radarr", 2)
T.drain()
check(time.monotonic() - t < 60 and state(2)["status"] == "error", f"a hanging ffmpeg is given up after a while -> {time.monotonic() - t:.0f} s, {state(2)['status']}")
media._ENV["PATH"], os.environ["PATH"] = path, os.environ["PATH"].split(":", 1)[1]


class Frozen:
    def __init__(self):
        self.killed = 0

    def poll(self, wait=None):
        return False if wait is not None else None

    def send(self, _x): pass
    def close(self): pass
    def kill(self): self.killed += 1
    def wait(self, _t=None): pass


b = asr.WhisperBackend()
frozen, b.PATIENCE = Frozen(), .2


def start():
    b._proc = b._conn = frozen


b._start = start
try:
    b._call("transcribe", {"full": False})
    why = ""
except RuntimeError as e:
    why = str(e)
check("unexpectedly" in why and frozen.killed >= 2, f"a Whisper that never answers is stopped, too -> {why}")

# ------------------------------------------------------------------ an order to Bazarr that can't be carried out isn't tried for ever
movie(3, f"{MEDIA}/3/F.mkv", status="bazarr_queued")
broken, type(engine).ask_bazarr = type(engine).ask_bazarr, lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("a symbolic link"))
for k, v in {"bazarr_url": "http://bazarr.test", "bazarr_api_key": "key"}.items():
    settings.set(k, v)
engine.enqueue("bazarr", "radarr", 3, False)
T.drain()
engine.see_to_searches()
check(not engine.queue_size() and state(3)["status"] != "bazarr_queued", f"an unexpected error: the file waits for you, not for another try each minute -> {state(3)['status']}")
type(engine).ask_bazarr = broken

# ------------------------------------------------------------------ subtitles you chose, and a sound nobody can read
from tests.fake_bazarr import FakeBazarr, offer  # noqa: E402
settings.set("dry_run", False)
settings.set("bazarr_set_profile", False)
movie(4, T.mkv(f"{MEDIA}/4/F.mkv", [("eng", 1, "")], seconds=12))
bz = FakeBazarr(delay=.1).install()
bz.offers, bz.write = [offer("0", language="en")], lambda _w: T.write(f"{MEDIA}/4/F.en.srt", EN)
engine.enqueue("offers", "radarr", 4, "eng")
T.drain()
audio = media.audio


def unreadable(*_a, strict=False, **_k):
    if strict:
        raise media.CantRead("I/O error")
    return media.NOTHING


media.audio = unreadable
engine.enqueue("pick", "radarr", 4, "eng", engine.offers["radarr", 4, "eng"]["at"], 0)
T.drain()
media.audio = audio
check(os.path.exists(f"{MEDIA}/4/F.en.srt") and state(4)["status"] == "review" and "nie zmierzono" in T.shown(state(4)["detail"]), f"the subtitles you picked stay, for you to judge -> {state(4)['status']} {T.shown(state(4)['detail'])}")

results.change("radarr", 4, status="bazarr_queued")
results.put("radarr", 4, status="in_sync", detail="new")
check(not results.before_queued, "what was known before an order is forgotten once there's something new")

# ------------------------------------------------------------------ a wrong clock
real_now = type(engine).look_after_copy.__globals__["now"]
G = type(engine).look_after_copy.__globals__
copies = []
backup, db.backup = db.backup, lambda: copies.append(1)
settings.set("last_backup", time.time() + 300 * 86400)
engine.next_copy = time.time() + 300 * 86400
engine.look_after_copy()
engine.next_copy = 0
engine.look_after_copy()
check(copies, "the last copy is dated next year (the clock was wrong): a new one is made")
db.backup = backup
engine.cancel()

# ------------------------------------------------------------------ stopping the container isn't the film's fault
settings.set("_checking", {"radarr:2": 1})
engine.shutdown()
check(not settings.get("_checking"), "an ordinary stop doesn't count as dying over a file")

# ------------------------------------------------------------------ the database doesn't answer: threads live on
engine.REST = .1
check(health() == 200, "health before anything was started")
log, fails = db.log, [True]


def refuses(fn):
    def f(*a, **k):
        if fails[0]:
            raise sqlite3.OperationalError("database or disk is full")
        return fn(*a, **k)
    return f


db_x, db_q = db.x, db.q
db.x, db.q = refuses(db_x), refuses(db_q)
engine.cancel()
engine._scheduler_naps = 0
engine.start()
engine.enqueue("cleanup")
time.sleep(1.5)
names = {t.name for t in threading.enumerate()}
check("subarr-worker" in names and "subarr-scheduler" in names and health() == 200, f"a full disk: the threads are still there -> {names & {'subarr-worker', 'subarr-scheduler'}}")
check(engine.trouble, "...and it's known that something is wrong")
engine.trouble = time.time() - 600
check(health() == 503, "...when it lasts, the health check says so")
fails[0] = False
db.x, db.q = db_x, db_q
for _ in range(30):
    if not engine.trouble:
        break
    time.sleep(.2)
check(health() == 200, "...it's fine again as soon as the database answers, without waiting for a job")
engine.enqueue("cleanup")
for _ in range(50):
    if not engine.queue_size() and engine.current is None:
        break
    time.sleep(.2)
time.sleep(.3)
check(not engine.queue_size() and health() == 200, "...and once there's room again, the queue moves on by itself")
# a job that already did its work isn't done twice; one that only measures is
for job, again in (("cleanup", 0), ("check_now", 1)):
    ran = []


    def once(*_a):
        ran.append(1)         # noqa: B023
        if len(ran) == 1:     # noqa: B023
            raise sqlite3.OperationalError("database or disk is full")


    def silent(*a, **k):
        if len(ran) == 1:     # noqa: B023
            ran.append(0)     # noqa: B023
            raise sqlite3.OperationalError("database or disk is full")
        return log(*a, **k)


    real, db.log = getattr(engine, "job_" + job), silent
    setattr(engine, "job_" + job, once)
    engine.enqueue(job, *(() if job == "cleanup" else ("radarr", 1)))
    time.sleep(1.5)
    setattr(engine, "job_" + job, real)
    db.log = log
    check(sum(ran) == 1 + again, f"{job} interrupted by the database: run {sum(ran)}x")
# undoing: the file is back, then the database fails before the result is noted
movie(9, T.mkv(f"{MEDIA}/9/F.mkv", [("eng", 1, "")], seconds=12))
p = T.write(f"{MEDIA}/9/F.en.srt", [(5, 7, "one"), (9, 11, "two")])
settings.set("dry_run", False)
was = open(p, encoding="utf-8").read()
writer.save("radarr", 9, 9, "retime", p, was.replace("00:00:05", "00:00:06"), lang="eng")
cid = db.q1("SELECT MAX(id) AS id FROM changes")["id"]
for early in (True, False):
    fails, target, name = [], (writer, "restore") if early else (results, "change"), "undo"
    real = getattr(*target)


    def fails_once(*a, **k):
        if not fails:         # noqa: B023
            fails.append(1)   # noqa: B023
            raise sqlite3.OperationalError("database or disk is full")
        return real(*a, **k)  # noqa: B023


    def silent_once(*a, **k):
        if len(fails) == 1:   # noqa: B023
            fails.append(2)   # noqa: B023
            raise sqlite3.OperationalError("database or disk is full")
        return log(*a, **k)


    setattr(*target, fails_once)
    db.log = silent_once
    engine.enqueue("restore", cid)
    time.sleep(1.5)
    setattr(*target, real)
    db.log = log
    rows = [(r["kind"], r["status"]) for r in db.q("SELECT kind, status FROM changes WHERE file_id=9 ORDER BY id")]
    said = db.q1("SELECT kind, title FROM activity WHERE file_id=9 ORDER BY id DESC")
    check(open(p, encoding="utf-8").read() == was and results.rows("radarr", 9)["eng"]["status"] == "ignored" and said["title"] == "Restored original subtitle",
          f"undoing interrupted {'before' if early else 'after'} the file was back: finished once the database answers -> {rows}, {said}")
    writer.save("radarr", 9, 9, "retime", p, was.replace("00:00:05", "00:00:06"), lang="eng")
    cid = db.q1("SELECT MAX(id) AS id FROM changes")["id"]
engine.alive, alive = lambda: False, engine.alive
check(health() == 503, "a dead thread is said to be one")
engine.alive = alive
T.done()
