"""Plain bad luck: others save files at the same moment, the storage goes away or loses an answer, a file is damaged.
Whatever happens, an original is in its place or in the copies, and the work is done on the file the page shows.

Run:  python -m tests.test_mishaps
"""
import json
import os
import shutil
import struct
import subprocess
import time

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import arr, media, results, writer

os.environ["SUBARR_SEARCH_ROOTS"] = MEDIA
EN = T.talk(1500)
PL = [(a, b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(EN)]
BAD = [(a + 40 * (i % 3), b + 40 * (i % 3), f"Zła kwestia {i}") for i, (a, b, _) in enumerate(T.talk(1500, seed=9))]
WORSE = [(a, b, f"{t} inaczej") for a, b, t in BAD]
settings.set("dry_run", False)
settings.set("second_language", "eng")
probe = media.probe
T.Speech(EN).install(1500)
listen = media.probe
engine.WAIT = engine.WAIT_TRANSLATION = 30


def read(p):
    with open(p, "rb") as f:
        return f.read()


def put(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return p


def copies():
    """Everything there is in the app's own folder of originals."""
    return [read(os.path.join(d, f)) for d, _, fs in os.walk(writer.originals()) for f in fs]


def undo_all(n):
    for r in db.q("SELECT id FROM changes WHERE file_id=? AND status='active' AND kind!='undo' ORDER BY id DESC", (n,)):
        engine.enqueue("restore", r["id"])
        T.drain()


# ------------------------------------------------------------------ somebody saves a file while Bazarr is busy
for k, v in {"bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False}.items():
    settings.set(k, v)
n = 0


def film(what_happens, job="pick", offers=1):
    """A film with bad Polish subtitles; what_happens(folder, number of the job) stands for Bazarr and for everybody else."""
    global n
    n += 1
    folder = f"{MEDIA}/b{n}"
    movie(n, T.mkv(f"{folder}/F.mkv", [("eng", 1, "")], seconds=12))
    T.write(f"{folder}/F.pl.srt", BAD)
    b = FakeBazarr(delay=.2).install()
    b.offers = [offer(str(i), 90 - i) for i in range(offers)]
    b.write = lambda what: what_happens(folder, int(what["subtitle"]))
    was = read(f"{folder}/F.pl.srt")
    if job == "pick":
        engine.enqueue("offers", "radarr", n, "pol")
        T.drain()
        engine.enqueue("pick", "radarr", n, "pol", engine.offers["radarr", n, "pol"]["at"], 0)
    else:
        results.put("radarr", n, "pol", status="bazarr_queued")
        engine.enqueue("bazarr_now", "radarr", n, False)
    T.drain()
    return folder, was


def fails(*_a):
    raise OSError("provider failed")


for works in (True, False):
    folder, was = film(lambda d, _: (T.write(f"{d}/F.en.srt", EN), T.write(f"{d}/F.pl.srt", PL) if works else fails()))
    check(os.path.exists(f"{folder}/F.en.srt"), f"new English subtitles stay when Polish ones were asked for ({'they came' if works else 'nothing came'})")
    undo_all(n)
    check(read(f"{folder}/F.pl.srt") == was and os.path.exists(f"{folder}/F.en.srt"), "...and undoing it brings back the Polish ones only")

for job in ("pick", "bazarr_now"):
    folder, was = film(lambda d, _: (T.write(f"{d}/F.polish.srt", WORSE), fails()), job)
    check(os.path.exists(f"{folder}/F.polish.srt") and read(f"{folder}/F.pl.srt") == was, f"{job}: a file of yours under another name stays, and so do the old ones")
    folder, was = film(lambda d, _: (T.write(f"{d}/F.polish.srt", WORSE), T.write(f"{d}/F.pl.srt", WORSE)), job)
    check(os.path.exists(f"{folder}/F.polish.srt"), f"{job}: ...also when Bazarr's own file came at the same time")
    check(was in (read(f"{folder}/F.pl.srt"), *copies()), "...and the old subtitles are in place or in the copies")

mine = b"1\n00:00:01,000 --> 00:00:02,000\nMine, saved meanwhile\n"
folder, was = film(lambda d, _: (put(f"{d}/F.pl.srt", mine), fails()))
check(mine in (read(f"{folder}/F.pl.srt"), *copies()) and was in (read(f"{folder}/F.pl.srt"), *copies()),
      "a file you saved over the old one while Bazarr failed: both versions still exist")
undo_all(n)
check({read(f"{folder}/F.pl.srt"), *copies()} >= {mine, was}, "...after undoing, too")


def in_turns(d, i):
    if i == 0:
        T.write(f"{d}/F.pl.srt", WORSE)
    else:
        T.write(f"{d}/F.pl.srt", PL)


folder, was = film(in_turns, "bazarr_now", offers=2)
check(results.rows("radarr", n)["pol"]["status"] == "replaced", "Bazarr's own bad candidate goes, the next one is taken")
undo_all(n)
check(read(f"{folder}/F.pl.srt") == was and os.listdir(folder).count("F.pl.srt") == 1, "...and undoing goes back past both")

# several orders in a row, and something odd in the first of them: whatever it is, the first original stays
HALF = BAD[:20]


settings.set("bazarr_daily_limit", 1000)


def after_first(first, second):
    return lambda d, i: second(d) if i else first(d)


def good(d):
    T.write(f"{d}/F.pl.srt", PL)


def cut_off(d):
    T.write(f"{d}/F.pl.srt", HALF)
    raise OSError("post-processing failed")


def two_at_once(d):
    T.write(f"{d}/F.pl.srt", WORSE)
    put(f"{d}/F.pl.hi.srt", mine)


def regional(d):
    os.rename(f"{d}/F.pl.srt", f"{d}/F.pl-PL.srt")
    T.write(f"{d}/F.pl-PL.srt", WORSE)


for first, what in ((cut_off, "it wrote half a file and failed"), (two_at_once, "two files changed"), (regional, "a name with a region")):
    for second in (good, fails):
        folder, was = film(after_first(first, second), "bazarr_now", offers=2)
        everywhere = [read(f"{folder}/{f}") for f in os.listdir(folder)] + copies()
        check(was in everywhere and (first is not two_at_once or mine in everywhere), f"{what}, then {second.__name__}: the original still exists")
        check(not db.q("SELECT 1 FROM changes WHERE status='pending'"), "...nothing is left open")
        if first is two_at_once and second is fails:
            check(read(f"{folder}/F.pl.srt") == was and read(f"{folder}/F.pl.hi.srt") == mine, "...in its place, next to your new file")
        if not os.path.exists(f"{folder}/F.pl.srt") or read(f"{folder}/F.pl.srt") != was:
            undo_all(n)
        check(read(f"{folder}/F.pl.srt") == was, "...and it's back in its place, on its own or by undoing")
real_measure, resaved = engine.weigh, b"1\n00:00:01,000 --> 00:00:02,000\nThe candidate, saved again by another program\n"


def saved_again(local, path, *a):
    out = real_measure(local, path, *a)
    put(path, resaved)
    return out


engine.weigh = saved_again
folder, was = film(after_first(lambda d: T.write(f"{d}/F.pl.srt", WORSE), fails), "bazarr_now", offers=2)
engine.weigh = real_measure
check({read(f"{folder}/F.pl.srt"), *copies()} >= {was, resaved}, "a candidate saved again between two orders: both that and the original still exist")
undo_all(n)
check(read(f"{folder}/F.pl.srt") == was, "...and the original can be put back")

for size in (b"", None):
    n += 1
    folder = f"{MEDIA}/b{n}"
    movie(n, T.mkv(f"{folder}/F.mkv", [("eng", 1, "")], seconds=12))
    if size is not None:
        put(f"{folder}/F.pl.srt", size)
    b = FakeBazarr(delay=.2).install()
    b.offers = [offer("0", 90)]
    b.write = lambda _what, d=folder: (put(f"{d}/F.pl.srt", mine), fails())
    engine.enqueue("offers", "radarr", n, "pol")
    T.drain()
    engine.enqueue("pick", "radarr", n, "pol", engine.offers["radarr", n, "pol"]["at"], 0)
    T.drain()
    rows = db.q("SELECT * FROM changes WHERE file_id=? AND status='active'", (n,))
    check(mine in ([read(f"{folder}/{f}") for f in os.listdir(folder)] + copies()) and len(rows) == 1,
          f"{'an empty file' if size is not None else 'no file'} before, one appeared and the order failed: it still exists, and History shows it")

swap = writer.Swap("radarr", n, n, "bazarr", [f"{folder}/F.pl.srt"], "pol")
put(f"{folder}/F.pl.srt", mine)              # yours, before the next order
swap.protect([f"{folder}/F.pl.srt"])
put(f"{folder}/F.pl.srt", b"Bazarr's")
swap.arrived([f"{folder}/F.pl.srt"], [f"{folder}/F.pl.srt"])
swap.cancel([f"{folder}/F.pl.srt"])
check(read(f"{folder}/F.pl.srt") == mine and not db.q("SELECT 1 FROM changes WHERE status='pending'"), "a version saved between two orders is the one that comes back")
swap = writer.Swap("radarr", n, n, "bazarr", [f"{folder}/F.pl.srt"], "pol")
put(f"{folder}/F.pl.srt", b"Bazarr's")
swap.arrived([f"{folder}/F.pl.srt"], [f"{folder}/F.pl.srt"])
measured = writer.sha(b"Bazarr's")
put(f"{folder}/F.pl.srt", was)               # yours, after the measurement
try:
    swap.finish(f"{folder}/F.pl.srt", "x", measured=measured)
    check(False, "a file that isn't the measured one isn't rewritten")
except writer.Changed:
    check(read(f"{folder}/F.pl.srt") == was, "a file that isn't the measured one isn't rewritten")
swap.cancel([f"{folder}/F.pl.srt"])
check({read(f"{folder}/F.pl.srt"), *copies()} >= {mine, was}, "...and nothing is lost")

def noted(text):
    return any(text in (r["message"] or "") for r in db.q("SELECT message FROM activity"))


# the original, Bazarr's candidate, a version you saved, and half a file at the end
p = f"{MEDIA}/four/F.pl.srt"
for o in (b"original", None):
    if o:
        put(p, o)
    swap = writer.Swap("radarr", n, n, "bazarr", [p] if o else [], "pol")
    put(p, b"candidate")
    swap.arrived([p], [p])
    put(p, mine)
    swap.protect([p])
    put(p, b"half")
    swap.arrived([p], [p], True)
    swap.cancel([p])
    row = json.loads(db.q1("SELECT extra FROM changes WHERE id=?", (swap.cid,))["extra"])["files"]
    check(read(p) == mine and (noted(f"originals/{swap.cid}/") if o else row[0][2] == writer.sha(b"half")), f"your version is back, and Activity or History says where half a file is ({'with' if o else 'without'} an original)")
    if o:
        check(row[0][2] == writer.sha(o), "...and undoing leads to the original, not to half a file")
    os.remove(p)

swap = writer.Swap("radarr", n, n, "bazarr", [], "pol")
put(p, b"half")
swap.arrived([p], [p], True)
other = put(p.replace(".pl.", ".pl.hi."), T.fixtures.srt(PL).encode())
swap.protect([p])
swap.arrived([other], [other])
swap.finish(other)
check(not os.path.exists(p) and os.path.exists(other) and noted(f"originals/{swap.cid}/"), "half a file from a failed order doesn't stay next to the good one")
os.remove(other)

put(p, b"original")
swap = writer.Swap("radarr", n, n, "bazarr", [p], "pol")
put(p, mine)
swap.protect([p])
swap.ordered({"what": "x"})
put(p, b"came late")
writer.settle_late(db.q1("SELECT * FROM changes WHERE id=?", (swap.cid,)), [p], [p])
check(noted(f"originals/{swap.cid}/") and mine in copies(), "a file that came late took the place of yours: Activity says where yours is")
for k in ("bazarr_url", "bazarr_api_key"):
    settings.set(k, "")
settings.set("second_language", "")

# ------------------------------------------------------------------ the share says "error", although it did what it was told
real = {name: getattr(os, name) for name in ("replace", "remove", "open")}


def lost(name, when, error):
    def call(p, *a, **kw):
        out = real[name](p, *a, **kw) if name != "open" else None
        if when(p, *a):
            raise error
        return real[name](p, *a, **kw) if name == "open" else out
    return call


db.x("DELETE FROM changes")
for name, what, once in (("replace", "the answer to the switch is lost", True), ("replace", "every answer is lost", False),
                         ("remove", "the answer to a deletion is lost", True), ("open", "the folder can't be opened afterwards", False)):
    folder = f"{MEDIA}/share/{what}"
    p, extra = f"{folder}/F.pl.srt", f"{folder}/F.pol.srt"
    os.makedirs(folder)
    T.write(p, [(1, 2, "oryginał jeden"), (3, 4, "oryginał dwa")])
    T.write(extra, [(1, 2, "drugi plik")])
    old, other, calls = read(p), read(extra), [0]

    def when(path, *a, p=p, extra=extra, name=name, once=once, folder=folder):
        hit = {"replace": a[:1] == (p,), "remove": path == extra, "open": path == folder}[name]
        calls[0] += hit
        return hit and (not once or calls[0] == 1)
    setattr(os, name, lost(name, when, OSError(5, "Input/output error")))
    said = "saved"
    try:
        writer.save("radarr", 1, 1, "generate", p, "new\n", [extra], expect={p: writer.sha(old)})
    except OSError as e:
        said = str(e)
    finally:
        for k, fn in real.items():
            setattr(os, k, fn)
    writer.recover()
    rows = db.q("SELECT status FROM changes")
    here = (read(p), os.path.exists(extra) and read(extra))
    if said == "saved":
        ok = here == (b"new\n", False) and {old, other} <= set(copies()) and [r["status"] for r in rows] == ["active"]
    else:
        ok = here == (old, other) and not rows
    check(ok, f"{what}: all of it is done and can be undone, or none of it is -> {said}, {here[0][:12]}, {rows}")
    db.x("DELETE FROM changes")

# ------------------------------------------------------------------ "Delete backups" while a disk is away
settings.set("dry_run", False)


def cut(cid, folder, new=b"cut" * 9, was=b"original" * 9, status="active"):
    video, bak = put(f"{folder}/F.mkv", new), put(f"{folder}/{writer.BACKUP_DIR}/{cid}.F.mkv", was)
    movie(cid, video)
    st = os.stat(video)
    db.x("INSERT INTO changes (id, ts, app, item_id, file_id, kind, path, extra, status) VALUES (?, 1, 'radarr', ?, ?, 'strip_cc', ?, ?, ?)",
         (cid, cid, cid, video, json.dumps({"original": bak, "size": len(was), "new": [st.st_size, int(st.st_mtime)]}), status))
    return video, bak


def status(cid):
    return db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"]


away, bak_away = cut(9000, f"{MEDIA}/one/lib/Film")
near, bak_near = cut(9001, f"{MEDIA}/two/lib/Film")
_, orphan = cut(9002, f"{MEDIA}/two/lib/Old", status="expired")
yours = put(f"{MEDIA}/two/lib/Film/{writer.BACKUP_DIR}/holiday.mkv", b"not from Napisync")
os.rename(f"{MEDIA}/one/lib", f"{MEDIA}/one/away")
engine.enqueue("clear_backups", True)
T.drain()
os.rename(f"{MEDIA}/one/away", f"{MEDIA}/one/lib")
check(status(9000) == "active" and os.path.isfile(bak_away), "the disk that was away: the original is there and can be brought back")
check(status(9001) == "expired" and not os.path.exists(bak_near), "the other one's is deleted")
check(not os.path.exists(orphan), "...with one that an older version had written off but not deleted")
check(os.path.isfile(yours), "a file Napisync didn't put there stays")
said = db.q1("SELECT * FROM activity ORDER BY id DESC LIMIT 1")
check("1" in said["message"] and "które zostają" in T.shown(said["message"]), f"it says so -> {T.shown(said['message'])}")
real_remove = os.remove
os.remove = lambda p, *a: (_ for _ in ()).throw(PermissionError(13, "Permission denied")) if p == bak_away else real_remove(p, *a)
n_, size, left = writer.clear_backups(True)
os.remove = real_remove
check(status(9000) == "active" and left == 1 and size == 0, "one that can't be deleted isn't written off either")

# ------------------------------------------------------------------ the original of a film: whole, or it doesn't take a film's place
media.probe = probe
good = read(T.mkv(f"{MEDIA}/make/F.mkv", [("eng", 1, "")], seconds=4))
short = read(T.mkv(f"{MEDIA}/make/S.mkv", [("eng", 1, "")], seconds=1))
db.x("DELETE FROM changes")
for cid, what, broken in ((1, "cut short", good[:500]), (2, "of the right size, but not a film any more", b"\0" * len(good))):
    video, bak = cut(cid, f"{MEDIA}/film{cid}", good, good)
    put(bak, broken)
    engine.enqueue("restore", cid)
    T.drain()
    check(read(video) == good and status(cid) == "active", f"a backup {what} doesn't replace a good film")
video, bak = cut(3, f"{MEDIA}/film3", good, good)
engine.enqueue("restore", 3)
T.drain()
check(status(3) == "restored" and read(video) == good, "a whole one does")
for cid, what, now, goes in ((4, "one byte long", b"x", False), (5, "a much shorter film", short, False), (6, "another release of the film", good + b"\0" * 50, True)):
    video, bak = cut(cid, f"{MEDIA}/film{cid}", good, good)
    put(video, now)
    engine.enqueue("drop_original", cid)
    T.drain()
    check(os.path.exists(bak) != goes, f"in place of the film there is {what}: its original {'may go' if goes else 'stays'}")
media.probe = listen

# ------------------------------------------------------------------ a film without a folder says nothing about the others
A, B = f"{MEDIA}/lib/movies", f"{MEDIA}/lib/movies-4k"
names = [f"Film {i} (2020)" for i in range(3)]
for root in (A, B):
    for x in names:
        os.makedirs(f"{root}/{x}")
os.makedirs(f"{B}/Wanted (2026)")


class Radarr:
    paths = []

    def tags(self):
        return []

    def items(self):
        return [{"id": 100 + i, "title": os.path.basename(p), "path": p} for i, p in enumerate(self.paths)]

    def files(self, _i):
        return []


real_arr = arr.client, arr.configured_apps
arr.client, arr.configured_apps = lambda app, *a: Radarr(), lambda: ["radarr"]


def scan(*paths):
    db.x("DELETE FROM items")
    settings.set("path_mappings", settings.get("path_mappings") if paths[0] is None else "")
    Radarr.paths = Radarr.paths if paths[0] is None else list(paths)
    engine.enqueue("full_scan")
    T.drain()
    return settings.get("path_mappings")


check(scan(*[f"{A}/{x}" for x in names], f"{A}/Wanted (2026)") == "", "one film isn't downloaded yet: nothing is mapped anywhere")
os.makedirs(f"{MEDIA}/lib/empty")
check(scan(*[f"{MEDIA}/lib/empty/{x}" for x in names]) == "", "a folder that's there but empty (storage that's away) isn't mapped elsewhere")
check(scan("/tv/Only One", "/tv/Another") == "", "a folder nobody can find: nothing is made up")
os.makedirs(f"{MEDIA}/lib/shows/Only One")
check(scan("/tv/Only One", "/tv/Another") == "", "one title of several isn't enough")
os.makedirs(f"{MEDIA}/lib/shows/Another")
check(scan("/tv/Only One", "/tv/Another") == f"/tv={MEDIA}/lib/shows", "a library mounted elsewhere is still found")
settings.set("path_mappings", "/tv=/my/own")
check(scan(None) == "/tv=/my/own", "a mapping that's there is never replaced")
Radarr.paths = [f"{A}/{x}" for x in names] + [f"{A}/Wanted (2026)"]
settings.set("path_mappings", f"{A}={MEDIA}/torrents")
count = len(db.q("SELECT 1 FROM activity WHERE title='A path mapping looks wrong'"))
kept = scan(None), scan(None)
check(kept == (f"{A}={MEDIA}/torrents",) * 2 and len(db.q("SELECT 1 FROM activity WHERE title='A path mapping looks wrong'")) == count + 1,
      "one that leads away from folders that are in place is pointed out, once, and left to you")
settings.set("path_mappings", "")
arr.client, arr.configured_apps = real_arr

# ------------------------------------------------------------------ a film that says it lasts for years, or brings the program down
db.x("DELETE FROM items")
db.x("DELETE FROM files")
media.probe = probe
v = T.mkv(f"{MEDIA}/years/F.mkv", [("eng", 1, "")], seconds=2)
T.write(f"{MEDIA}/years/F.pl.srt", PL)
data = read(v)
at = data.find(b"\x44\x89\x88") + 3          # Duration, a 64-bit float
movie(1, v)
for seconds in (1e7, float("inf"), float("nan"), -5.0):
    put(v, data[:at] + struct.pack(">d", seconds * 1000) + data[at + 8:])
    t = time.time()
    engine.enqueue("check_now", "radarr", 1)
    T.drain()
    f = state(1)
    check(f["status"] in ("error", "review") and time.time() - t < 20, f"a length of {seconds:g} s isn't believed -> {f['status']}: {T.shown(f['detail'])[:90]}")
media.probe = listen
put(v, data)
movie(1, v)
ran = []


class Dead(BaseException):
    """The process is gone: not even `finally` runs."""


measure, ended = engine.measure_file, engine.ended
engine.measure_file = lambda *a, **kw: (_ for _ in ()).throw(Dead())
engine.ended = lambda *a: None
for _ in range(2):
    try:
        engine.lane = "light"
        engine.job_check("radarr", 1)
    except Dead:
        ran.append(1)
engine.measure_file = lambda *a, **kw: ran.append(2)
engine.ended = ended
engine.job_check("radarr", 1)
f = state(1)
check(ran == [1, 1] and f["status"] == "error" and "2 razy przerwany" in T.shown(f["detail"]) and f["sig"], f"after two crashes over a file it's left alone -> {ran}, {T.shown(f['detail'])}")
engine.lane = "urgent"
engine.job_check("radarr", 1)
check(ran == [1, 1, 2] and not settings.get("_checking"), "...until you click")
engine.measure_file = lambda *a, **kw: (_ for _ in ()).throw(ValueError("an ordinary error"))
engine.lane = "light"
for _ in range(4):
    try:
        engine.job_check("radarr", 1)
    except ValueError:
        ran.append(3)
check(ran[-4:] == [3] * 4 and not settings.get("_checking"), "an ordinary error, or Stop, doesn't count")
engine.measure_file, engine.lane = measure, "urgent"
# ------------------------------------------------------------------ an English file saved during a translation
for k, v in {"bazarr_url": "http://bazarr.test", "bazarr_api_key": "key"}.items():
    settings.set(k, v)
media.probe = listen
settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
LINES = [(a, b, x.replace(" ", "\n", 1)) for a, b, x in EN]
for text, stays, what in ((mine, True, "yours stays"), (None, False, "the track taken out of the video goes")):
    n += 1
    folder = f"{MEDIA}/t{n}"
    movie(n, T.mkv(f"{folder}/F.mkv", [("eng", 1, "")], subs=[("eng", LINES)], seconds=12))
    subprocess.run(["ffmpeg", "-v", "error", "-i", f"{folder}/F.mkv", "-map", "0", "-c", "copy", "-c:s", "ass", f"{folder}/x.mkv"], check=True)
    os.replace(f"{folder}/x.mkv", f"{folder}/F.mkv")
    b = FakeBazarr(delay=.2).install()

    def translated(_what, d=folder, text=text):
        put(f"{d}/F.en.srt", text) if text else T.write(f"{d}/F.en.srt", LINES)
        T.write(f"{d}/F.pl.srt", PL)
    b.write = translated
    b.subtitles = [{"code2": "en", "path": None, "id": 8, "embedded_track_id": 1, "forced": False, "hi": False}]
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    engine.enqueue("translate", "radarr", n, "pol")
    T.drain()
    check(os.path.exists(f"{folder}/F.pl.srt") and os.path.exists(f"{folder}/F.en.srt") == stays, f"English next to a translation: {what} -> {sorted(os.listdir(folder))}")
settings.set("bazarr_url", "")

# ------------------------------------------------------------------ deleting backups when the film itself isn't fine
def cut_film(n, left):
    folder = f"{MEDIA}/c{n}"
    film_ = T.mkv(f"{folder}/F.mkv", [("eng", 1, "")], seconds=12)
    os.makedirs(f"{folder}/{writer.BACKUP_DIR}")
    bak = f"{folder}/{writer.BACKUP_DIR}/F.mkv"
    os.rename(film_, bak)
    if left is not None:
        put(film_, left)
    return db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, extra, status) VALUES (1,'radarr',?,?,'strip_cc',?,?,'active')",
                (n, n, film_, json.dumps({"original": bak, "new": {}}))), bak


media.probe = probe
for i, left in enumerate((None, b"x"), 900):
    cid, bak = cut_film(i, left)
    writer.clear_backups(True)
    check(os.path.isfile(bak) and db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "active",
          f"Delete all: the only good copy of a film stays (in its place: {left})")
    db.x("DELETE FROM changes WHERE id=?", (cid,))

cid, bak = cut_film(950, None)
lib = f"{MEDIA}/c950"
movie(950, T.mkv(f"{lib}/F.Remux.mkv", [("eng", 1, "")], seconds=12))
writer.clear_backups(True)
check(not os.path.exists(bak) and db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "expired", "the film was renamed or upgraded: its old original may go")
cid, bak = cut_film(953, read(T.mkv(f"{MEDIA}/make/L.mkv", [("eng", 1, "")], seconds=12)))
movie(953, f"{MEDIA}/c953 (2020)/F.mkv")
os.rename(f"{MEDIA}/c953", f"{MEDIA}/c953 (2020)")
size = writer.drop_original(cid)
check(size and not os.path.exists(f"{MEDIA}/c953 (2020)/{writer.BACKUP_DIR}/F.mkv"), "the film's folder was renamed: its original is found there and deleted")
cid, bak = cut_film(951, None)
movie(951, f"{MEDIA}/c951/F.mkv")
shutil.rmtree(f"{MEDIA}/c951")
writer.clear_backups(True)
check(db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "active", "a film that Radarr still has, but isn't there: its disk may be away")
db.x("DELETE FROM items WHERE app='radarr' AND item_id=951")
db.x("DELETE FROM files WHERE app='radarr' AND file_id=951")
writer.clear_backups(True)
check(db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "expired", "the film's whole folder was deleted, and the library is there: nothing is left to keep")
db.x("INSERT INTO items (app, item_id, title, path) VALUES ('sonarr', 952, 'S', ?)", (f"{MEDIA}/s952",))
ep = T.mkv(f"{MEDIA}/s952/S.S01E02.mkv", [("eng", 1, "")], seconds=12)
db.x("INSERT INTO files (app, file_id, item_id, label, path) VALUES ('sonarr', 2, 952, 'S01E02', ?)", (ep,))
bak = put(f"{MEDIA}/s952/{writer.BACKUP_DIR}/S.S01E01.mkv", read(ep))
cid = db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, extra, status) VALUES (1,'sonarr',952,1,'strip_cc',?,?,'active')",
           (f"{MEDIA}/s952/S.S01E01.mkv", json.dumps({"original": bak, "new": [1, 1]})))
writer.clear_backups(True)
check(os.path.isfile(bak), "another episode doesn't stand in for the missing one")

away = f"{MEDIA}/away"
bak = put(f"{away}/{writer.BACKUP_DIR}/F.mkv", b"original")
cid = db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, extra, status) VALUES (1,'radarr',960,960,'remove_embedded',?,?,'active')",
           (f"{away}/F.mkv", json.dumps({"moved": [[f"{away}/F.mkv", bak]]})))
movie(960, f"{away}/F.mkv")
os.rename(away, away + "-gone")
writer.cleanup(7)
os.rename(away + "-gone", away)
check(db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "active", "the nightly clean-up doesn't write off a backup on a disk that's away")

# ------------------------------------------------------------------ a mapping of a folder to itself is a mapping, too
db.x("DELETE FROM items")
for t in ("Un", "Deux"):
    os.makedirs(f"{MEDIA}/elsewhere/{t}")
    db.x("INSERT INTO items (app, item_id, title, path) VALUES ('sonarr', ?, ?, ?)", (len(t), t, f"/nowhere-tv/{t}"))
settings.set("path_mappings", "/nowhere-tv=/nowhere-tv")
from app import pathfind  # noqa: E402

for _ in range(2):
    pathfind.auto_map("sonarr")
check(settings.get("path_mappings") == "/nowhere-tv=/nowhere-tv", f"a folder mapped to itself gets no second line -> {settings.get('path_mappings')!r}")
T.done()
