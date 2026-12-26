"""Working hours (B11), Check all on a new title (B10), a silent Sonarr/Radarr (B14), a NAS that's away (B18).

Run:  python -m tests.test_window
"""
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import arr, library, results

check(settings.DEFAULTS["check_hours"] == "10-19", "work on its own: 10-19 by default")
clock = {"h": 12}
settings.local_now = lambda: datetime(2026, 1, 14, clock["h"], 30, tzinfo=ZoneInfo("Europe/Warsaw"))
settings.set("check_hours", "10-19")
settings.set("quiet_hours", "10-19")
settings.set("subtitle_language", "pol")

cues = T.talk(600)
T.Speech(cues).install(600)


class Radarr:
    """What Radarr answers."""
    configured, rows, listed = True, [], {}

    def tags(self):
        return []

    def items(self):
        return self.rows

    def files(self, mid):
        return self.listed.get(mid, [])


arr.client = lambda app, *a: Radarr()
arr.configured_apps = lambda: ["radarr"]


def add(n, monitored=0):
    video = T.mkv(f"{MEDIA}/movies/Film {n}/F.mkv", [("eng", 1, "")])
    T.write(f"{MEDIA}/movies/Film {n}/F.pl.srt", cues)
    Radarr.rows.append({"id": n, "title": f"Film {n}", "path": os.path.dirname(video), "hasFile": True,
                        "originalLanguage": {"name": "English"}})
    Radarr.listed[n] = [{"id": n, "path": video, "size": 1}]
    if monitored:
        engine.sync_library("radarr", touch=False)
        db.x("UPDATE items SET enabled=1 WHERE item_id=?", (n,))


def allowed(limit=50):
    """Run what may run at this hour; returns the names of the jobs that ran."""
    ran = []
    while len(ran) < limit and (job := engine.take()):
        ran.append(job[0])
        engine.run_job(job)
    return ran


# ------------------------------------------------------------------ every look at the library is counted
touched = []
real = {n: getattr(os, n) for n in ("listdir", "scandir", "stat", "access")}
real_isdir, real_isfile = os.path.isdir, os.path.isfile


def spy(fn):
    def f(p=".", *a, **k):
        if str(p).replace("\\", "/").startswith(MEDIA):
            touched.append(str(p))
        return fn(p, *a, **k)
    return f


for name, fn in real.items():
    setattr(os, name, spy(fn))
os.path.isdir, os.path.isfile = spy(real_isdir), spy(real_isfile)

# ------------------------------------------------------------------ outside the hours
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

add(1)
add(2, monitored=1)
with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)
    clock["h"] = 3
    touched.clear()
    c.post("/api/scan", headers=H, json={})
    engine.enqueue("hook_item", "radarr", 2)
    c.post("/api/library/check", headers=H, json={"app": "radarr"})
    ran = allowed()
    check(ran == ["list_library"] and not touched, f"at 3:30 nothing looks at the library -> ran {ran}, touched {touched}")
    check(engine.waiting_for_schedule() and engine.queue_size() >= 4, "scans, webhooks and Check All wait")
    for url in ("/api/health", "/api/status", "/movies", "/item/radarr/1", "/item/radarr/2", "/settings", "/api/backups",
                "/queue", "/tasks", "/activity", "/movies?state=notes", "/offers/radarr/1/eng"):
        r = c.get(url)
        check(r.status_code == 200 and not touched, f"GET {url} reads only the database -> {touched}")
        touched.clear()
    ran = allowed()
    check(set(ran) == {"list_item"} and not touched, f"opening a page lists its files without the disks -> {ran}")

    clock["h"] = 12
    ran = allowed()
    check("full_scan" in ran and "hook_item" in ran and touched and state(1)["status"] == "in_sync" and
          state(2)["status"] == "in_sync", f"in the hours everything runs -> {sorted(set(ran))}")
    check(settings.get("_media_writable") is True, "the scan notes that the library is writable")

    # -------------------------------------------------------------- a click on one title: any time, on the first visit
    clock["h"] = 22
    add(3)
    engine.sync_library("radarr", touch=False)
    page = c.get("/item/radarr/3").text
    engine.cancel()
    check('data-post="/api/items/check" data-body=\'{"app":"radarr","ids":[3],"fresh":true}\'' in page and state(3) is None,
          "a title with no file list yet has a working Check all")
    r = c.post("/api/items/check", headers=H, json={"app": "radarr", "ids": [3]})
    ran = allowed()
    check(r.status_code == 200 and state(3)["status"] == "in_sync", f"Check all on it works at 22:30 -> {ran}, {state(3)['status']}")
    for i in range(1000, 1040):
        db.x("INSERT INTO items (app, item_id, title, enabled) VALUES ('radarr', ?, 'x', 1)", (i,))
    c.post("/api/items/check", headers=H, json={"app": "radarr", "ids": list(range(1000, 1040))})
    check(allowed() == [], "a big selection waits for the hours")
    db.x("DELETE FROM items WHERE item_id>=1000")
    engine.cancel()

    # -------------------------------------------------------------- the hours end in the middle of a check
    clock["h"] = 18
    calls = []
    clip = T.engine_mod.Engine.clip_fn

    def late_clip(e, local, n):
        inner = clip(e, local, n)

        def f(t0, length):
            calls.append(t0)
            if len(calls) == 2:
                clock["h"] = 19
            return inner(t0, length)
        return f

    T.engine_mod.Engine.clip_fn = late_clip
    db.x("UPDATE files SET status='unchecked', verdict=NULL WHERE file_id IN (1, 2)")
    engine.enqueue("check", "radarr", 2)
    ran = allowed()
    check(len(calls) == 2 and state(2)["status"] == "unchecked", f"at 19:00 a running check stops at its next step -> {len(calls)} clips")
    check(engine.queue_size() == 1 and engine.current is None, "...and is first in line for tomorrow")
    engine.enqueue("check_now", "radarr", 1)
    allowed()
    check(state(1)["status"] == "in_sync", "a check you click runs to the end after 19:00")
    clock["h"] = 10
    allowed()
    check(state(2)["status"] == "in_sync", "at 10:00 the stopped one is done again")
    T.engine_mod.Engine.clip_fn = clip

    # -------------------------------------------------------------- Radarr answers with nothing, or far too little
    for n in range(100, 200):
        db.x("INSERT INTO items (app, item_id, title, path) VALUES ('radarr',?,?,?)", (n, f"X{n}", f"{MEDIA}/movies/X{n}"))
        db.x("INSERT INTO files (app, file_id, item_id, path, status) VALUES ('radarr',?,?,'x','in_sync')", (n, n))
        Radarr.rows.append({"id": n, "title": f"X{n}", "path": f"{MEDIA}/movies/X{n}", "hasFile": True})
        Radarr.listed[n] = [{"id": n, "path": f"{MEDIA}/movies/X{n}/F.mkv"}]
    full = list(Radarr.rows)

    def known():
        return db.q1("SELECT COUNT(*) n FROM items")["n"], db.q1("SELECT COUNT(*) n FROM files")["n"]

    def sync(rows):
        Radarr.rows = rows
        engine.enqueue("list_library")
        allowed()

    start = known()
    sync([])
    check(known() == start and settings.get("_missing_radarr") == {"gone": 103, "known": 103}, f"empty answer: nothing forgotten -> {known()}")
    page = c.get("/movies").text
    check("nie podaje 103 z 103" in page and "confirm-removal" in page, "the page warns and asks")
    sync(full[:-11])
    check(known() == start, "11 of 103 missing: nothing forgotten")
    sync([])
    c.post("/api/library/confirm-removal", headers=H, json={"app": "radarr"})
    Radarr.rows = full[:-11]
    allowed()
    check(known() == (start[0] - 11, start[1] - 11) and not settings.get("_missing_radarr"), f"confirmed: forgotten -> {known()}")
    settings.set("_missing_radarr", {"gone": 11, "known": 92})
    Radarr.rows = []
    engine.job_confirm_removal("radarr")
    check(known()[0] == start[0] - 11, "a confirmation doesn't cover more than it showed")
    sync(full[:-12])
    check(known()[0] == start[0] - 12 and "nie podaje" not in c.get("/movies").text, "one title really removed: forgotten as before")
    check(c.post("/api/library/confirm-removal", headers=H, json={"app": "radarr"}).status_code == 400, "nothing to confirm")
    files, Radarr.listed[1] = Radarr.listed[1], []
    engine.sync_files("radarr", 1)
    check(state(1) is not None, "Radarr says a film has a file but lists none: kept")
    next(r for r in Radarr.rows if r["id"] == 1)["hasFile"] = False
    engine.sync_library("radarr", touch=False)
    engine.sync_files("radarr", 1)
    check(state(1) is None, "Radarr says it has no file: forgotten")
    Radarr.listed[1] = files
    next(r for r in Radarr.rows if r["id"] == 1)["hasFile"] = True
    engine.sync_library("radarr", touch=False)

    # -------------------------------------------------------------- the NAS is away
    db.x("DELETE FROM items WHERE item_id>=100")
    db.x("DELETE FROM files WHERE file_id>=100")
    Radarr.rows = [r for r in Radarr.rows if r["id"] < 100]
    db.x("UPDATE items SET enabled=1")
    engine.job_full_scan()
    allowed()
    good = {n: (state(n)["status"], state(n)["verdict"]) for n in (1, 2, 3)}
    check({s for s, _ in good.values()} == {"in_sync"}, "before: three films in sync")
    away = MEDIA + "/away"
    os.rename(MEDIA + "/movies", away)
    for how in ("missing", "empty"):
        if how == "empty":
            os.makedirs(MEDIA + "/movies")
        engine.enqueue("full_scan")
        engine.enqueue("check", "radarr", 1)
        engine.enqueue("check_now", "radarr", 2)
        ran = allowed()
        check({n: (state(n)["status"], state(n)["verdict"]) for n in (1, 2, 3)} == good, f"library folder {how}: results stay -> {ran}")
        check(list(engine.offline) == [MEDIA + "/movies"] and len(engine.parked) == 2, f"...and background jobs wait -> {engine.parked}")
        check("Biblioteka niedostępna" in c.get("/movies").text, "...and the page says so")
    n = db.q1("SELECT COUNT(*) n FROM activity WHERE title='Library unavailable' AND message LIKE 'The folder%'")["n"]
    check(n == 1, "it's reported once, not every minute")
    engine.retry_offline()
    check(engine.offline, "still away: keeps waiting")
    os.rmdir(MEDIA + "/movies")
    os.rename(away, MEDIA + "/movies")
    engine.retry_offline()
    ran = allowed()
    check(not engine.offline and not engine.parked and set(ran) >= {"full_scan", "check"} and
          {n: (state(n)["status"], state(n)["verdict"]) for n in (1, 2, 3)} == good, f"back again: the waiting jobs run -> {ran}")
    check("Biblioteka niedostępna: folder" not in c.get("/movies").text, "...and the warning is gone")

    # it goes away in the middle of a measurement
    def cut_clip(e, local, k):
        def f(t0, length):
            if os.path.isdir(MEDIA + "/movies"):
                os.rename(MEDIA + "/movies", away)
            return T.np.zeros(0, dtype=T.np.float32)
        return f

    T.engine_mod.Engine.clip_fn = cut_clip
    results.forget("radarr", file_ids=[1])
    good[1] = (state(1)["status"], state(1)["verdict"])       # only the note about how it was measured is gone
    engine.enqueue("check", "radarr", 1)
    allowed()
    check((state(1)["status"], state(1)["verdict"]) == good[1] and engine.parked, f"away in the middle of a check: the result stays -> {state(1)['status']}")
    T.engine_mod.Engine.clip_fn = clip
    os.rename(away, MEDIA + "/movies")
    engine.retry_offline()
    allowed()

    # it hangs: no answer, no error
    hang = {"on": True}
    scandir = os.scandir

    def stuck(p):
        while hang["on"] and str(p) == MEDIA + "/movies":
            time.sleep(.05)
        return scandir(p)

    os.scandir, library.TIMEOUT = stuck, .3
    t = time.time()
    engine.enqueue("full_scan")
    engine.enqueue("check", "radarr", 1)
    allowed()
    check(time.time() - t < 5 and engine.offline and state(1)["status"] == "in_sync", f"a hung share is a pause too ({time.time() - t:.1f}s)")
    check(c.get("/api/health").status_code == 200, "...and the web page still answers")
    hang["on"] = False
    time.sleep(.2)
    engine.retry_offline()
    check(not engine.offline, "...until it answers")

T.done()
