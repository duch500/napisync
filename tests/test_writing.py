"""Writing next to a film: the original is kept first, the film never loses its subtitles, nothing newer is overwritten
(B22, B23, B24), and an interrupted write leaves the old file or the new one.

Run:  python -m tests.test_writing
"""
import os

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import results, writer

settings.set("subtitle_language", "eng")
settings.set("dry_run", False)
SAID = T.talk(600)
LATE = T.shifted(SAID, 2.0)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def film(n, cues=LATE, subs=()):
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], subs, seconds=12)
    if cues:
        T.write(f"{MEDIA}/{n}/F.en.srt", cues)
    movie(n, video)
    T.Speech(SAID).install(600)
    return f"{MEDIA}/{n}/F.en.srt"


def fix(n):
    engine.enqueue("fix_now", "radarr", n)
    T.drain()
    return state(n)


# ------------------------------------------------------------------ B24: two changes in the same second
p = film(1)
first = read(p)
clock, writer.time.strftime = writer.time.strftime, lambda *a: "20260101-000000"
writer.save("radarr", 1, 1, "generate", p, "second\n")
writer.save("radarr", 1, 1, "generate", p, "third\n")
writer.time.strftime = clock
kept = []
for ch in db.q("SELECT * FROM changes ORDER BY id"):
    kept += [read(bak) for _, bak in db.jload(ch["extra"])["moved"] if os.path.isfile(bak)]
check(kept == [first, b"second\n"], f"B24: both originals are kept -> {len(set(kept))} different")

# ------------------------------------------------------------------ B23: there are subtitles at every moment
p = film(2)
gaps, real = [], {n: getattr(os, n) for n in ("replace", "rename", "remove")}


def watch(name):
    def call(*a, **kw):
        out = real[name](*a, **kw)
        if not os.path.exists(p):
            gaps.append(name)
        return out
    return call


for name in real:
    setattr(os, name, watch(name))
writer.save("radarr", 2, 2, "generate", p, "new\n")
for name, fn in real.items():
    setattr(os, name, fn)
check(not gaps and read(p) == b"new\n", f"B23: the film has subtitles at every moment -> {gaps}")

# ------------------------------------------------------------------ B22: the file changes while it's being measured
p = film(3)
verify = T.engine_mod.sync.verify


def meanwhile(*a, **kw):
    with open(p, "wb") as f:
        f.write(b"somebody else's new version\n")
    return verify(*a, **kw)


T.engine_mod.sync.verify = meanwhile
f = fix(3)
T.engine_mod.sync.verify = verify
check(read(p) == b"somebody else's new version\n", f"B22: a file changed in the meantime isn't overwritten -> {f['status']}")

# ------------------------------------------------------------------ B7: Restore when somebody changed the file since
p = film(4)
first = read(p)
f = fix(4)
check(f["status"] == "fixed" and read(p) != first, f"re-timed -> {f['status']}: {f['detail']}")
with open(p, "wb") as fh:
    fh.write(b"edited by hand\n")
engine.enqueue("restore", db.q1("SELECT MAX(id) i FROM changes")["i"])
T.drain()
everywhere = [read(os.path.join(d, x)) for root in (MEDIA, T.CFG) for d, _, names in os.walk(root) for x in names]
check(b"edited by hand\n" in everywhere, "B7: Restore doesn't lose a version somebody else made")

# ------------------------------------------------------------------ cut short at every step (power, a killed container)
class Killed(BaseException):
    """The process is gone: nothing after this runs, not even clean-up."""


STEPS = ("_open_change", "_keep", "_describe", "_write_through", "_switch", "_sync_folder")
p = film(5)
first, second = read(p), b"the new one\n"
extra_file = T.write(f"{MEDIA}/5/F.eng.srt", SAID)
other = read(extra_file)


def leftovers():
    return [x for x in os.listdir(f"{MEDIA}/5") if ".napisync" in x]


def killed_at(name, nth, after):
    """save() of one file and removal of another, killed at the nth call of a step (before or after it's done)."""
    count, real, clean = [0], getattr(writer, name), (writer._forget, writer._unlink, os.replace, writer._gone)
    dead = [False]

    def step(*a, **kw):
        if dead[0]:
            raise Killed
        count[0] += 1
        if count[0] == nth and not after:
            dead[0] = True
            raise Killed
        out = real(*a, **kw)
        if count[0] == nth:
            dead[0] = True
            raise Killed
        return out

    def unless_dead(fn):
        def call(*a, **kw):
            if dead[0]:
                raise Killed
            return fn(*a, **kw)
        return call
    setattr(writer, name, step)
    writer._forget, writer._unlink, os.replace, writer._gone = map(unless_dead, clean)
    if name != "_switch":
        real_switch = writer._switch
        writer._switch = unless_dead(real_switch)
    try:
        writer.save("radarr", 5, 5, "generate", p, second.decode(), [extra_file])
    except Killed:
        pass
    finally:
        setattr(writer, name, real)
        writer._forget, writer._unlink, os.replace, writer._gone = clean
        if name != "_switch":
            writer._switch = real_switch
    return dead[0]


tried, bad = 0, []
for name in STEPS:
    for after in (False, True):
        for nth in range(1, 9):
            for q, data in ((p, first), (extra_file, other)):
                with open(q, "wb") as fh:
                    fh.write(data)
            n = db.q1("SELECT COUNT(*) n FROM changes")["n"]
            if not killed_at(name, nth, after):
                break
            tried += 1
            where = f"{name}#{nth}{' after' if after else ''}"
            if read(p) not in (first, second):
                bad.append(where + ": damaged")
            writer.recover()
            state_now = (read(p), os.path.exists(extra_file) and read(extra_file) or None)
            more = db.q1("SELECT COUNT(*) n FROM changes")["n"] - n
            if state_now not in ((first, other), (second, None)) or more != (state_now[0] == second) or leftovers() or \
                    db.q("SELECT 1 FROM changes WHERE status='pending'"):
                bad.append(f"{where}: {[str(x)[:20] for x in state_now]} {more} {leftovers()}")
check(tried >= 15 and not bad, f"killed at {tried} moments: the old files or the new one, never half of it -> {bad}")

# ------------------------------------------------------------------ no room, no permission, the NAS goes away
import errno  # noqa: E402


def fails(name, error, when=lambda *a: True):
    real_fn = getattr(writer, name)

    def call(*a, **kw):
        if when(*a):
            raise error
        return real_fn(*a, **kw)
    setattr(writer, name, call)
    return lambda: setattr(writer, name, real_fn)


for k, (what, error, when) in enumerate((
        ("no room next to the film", OSError(errno.ENOSPC, "No space left on device"), lambda path, *a: path.startswith(MEDIA)),
        ("no room for the copy", OSError(errno.ENOSPC, "No space left on device"), lambda path, *a: path.startswith(T.CFG)),
        ("no permission", PermissionError(errno.EACCES, "Permission denied"), lambda path, *a: path.startswith(MEDIA)))):
    n = 10 + k
    p = film(n)
    first, count = read(p), len(db.q("SELECT 1 FROM changes"))
    undo = fails("_write_through", error, when)
    f = fix(n)
    undo()
    check(read(p) == first and f["status"] == "out_of_sync" and "zostały na miejscu" in T.shown(f["detail"]) and
          len(db.q("SELECT 1 FROM changes")) == count and os.listdir(f"{MEDIA}/{n}").count("F.en.srt") == 1,
          f"{what}: the old subtitle stays -> {f['detail']}")

p = film(20)
first = read(p)
away = T.engine_mod.library.online
undo = fails("_switch", OSError(errno.ESTALE, "Stale file handle"))
T.engine_mod.library.online = lambda root, timeout=None: not undo.__dict__.get("gone")
real_switch = writer._switch


def gone(*a, **kw):
    undo.gone = True
    return real_switch(*a, **kw)


writer._switch = gone
f = fix(20)
writer._switch = real_switch
undo()
check(read(p) == first and f["status"] in ("out_of_sync", "unchecked") and engine.offline,
      f"the NAS goes away while writing: a pause, the old subtitle stays -> {f['status']}")
T.engine_mod.library.online = away
engine.retry_offline()
f = fix(20)
check(f["status"] == "fixed" and read(p) != first and not db.q("SELECT 1 FROM changes WHERE status='pending'"),
      f"back again: fixed -> {f['status']}")

# ------------------------------------------------------------------ a track inside the video
video = f"{MEDIA}/21/F.mkv"
film(21, cues=None, subs=[("eng", [c for c in LATE if c[1] < 400])])
was = T.sums(f"{MEDIA}/21")["F.mkv"]
f = fix(21)
name = "F.Poprawione Napisync.en.srt"
check(f["status"] == "fixed" and sorted(os.listdir(f"{MEDIA}/21")) == ["F.Poprawione Napisync.en.srt", "F.mkv"] and
      T.sums(f"{MEDIA}/21")["F.mkv"] == was, f"the corrected copy has its own name, the video is untouched -> {os.listdir(f'{MEDIA}/21')}")
results.forget("radarr", file_ids=[21])
engine.enqueue("check_now", "radarr", 21)
T.drain()
f = state(21)
check(f["status"] == "in_sync" and db.jload(f["source"])["path"].endswith(name), f"it's the one checked from now on -> {f['status']}")
settings.set("ui_language", "en")
check(os.path.basename(writer.fixed_path(video, "eng", "srt")) == name, "a copy made before the pages changed their language is still the one that gets corrected")
film(22, cues=None, subs=[("eng", [c for c in LATE if c[1] < 400])])
f = fix(22)
results.forget("radarr", file_ids=[22])
engine.enqueue("check_now", "radarr", 22)
T.drain()
f = state(22)
settings.set("ui_language", "pl")
check(sorted(os.listdir(f"{MEDIA}/22")) == ["F.Corrected by Napisync.en.srt", "F.mkv"] and f["status"] == "in_sync" and
      db.jload(f["source"])["path"].endswith("Napisync.en.srt"), f"with English pages the name is English, and it is found again -> {os.listdir(f'{MEDIA}/22')}, {f['status']}")

# ------------------------------------------------------------------ nothing old is deleted by itself, symbolic links stay
db.x("UPDATE changes SET ts=1")
many = writer.backup_usage()["subtitles"]["n"]
engine.job_cleanup()
check(writer.backup_usage()["subtitles"]["n"] == many > 5, f"originals are kept, however old -> {many}")
p = film(22, cues=None)
target = T.write(f"{T.CFG}/real.en.srt", LATE)
os.symlink(target, p)
f = fix(22)
check(os.path.islink(p) and "dowiązaniem" in T.shown(f["detail"]), f"a symbolic link isn't replaced -> {f['detail']}")

T.done()
