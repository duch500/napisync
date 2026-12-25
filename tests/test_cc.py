"""Closed captions in the picture: found, taken out of a copy, and the original safe whatever goes wrong.

Run:  python -m tests.test_cc
"""
import io
import os
import re
import subprocess
import zlib

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import cc, media, results, writer
from app.main import app
from fastapi.testclient import TestClient

RATE, LONG = 12, 20
SPOKEN = T.talk(LONG)


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def x264(open_gop):
    return ["-c:v", "libx264", "-preset", "ultrafast", "-x264-params", f"open-gop={open_gop}:keyint=24:min-keyint=24:bframes=3:scenecut=0"]


def film(path, captions=True, open_gop=1, since=0.0, extra=()):
    """A real H.264 film with sound and a subtitle track. captions: from second `since` on, a caption message in each frame."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    raw, srt = os.path.join(T.CFG, "raw.h264"), os.path.join(T.CFG, "cc.srt")
    ff("-f", "lavfi", "-i", f"testsrc2=s=160x90:r={RATE}:d={LONG}", "-c:v", "libx264", "-preset", "ultrafast", "-bf", "0", raw)
    with open(raw, "rb") as f:
        data = f.read()
    if captions:
        body = cc.MARK + bytes([0x41, 0xFF, 0xFC, 0x94, 0x20, 0xFF])
        sei = b"\0\0\0\1\x06\x04" + bytes([len(body)]) + body + b"\x80"
        out, pos, n = bytearray(), 0, 0
        for m in re.finditer(rb"\x00?\x00\x00\x01[\x01\x21\x41\x61\x05\x25\x45\x65]", data):
            if data[m.end()] & 0x80:         # the first slice of a frame
                n += 1
                if n > since * RATE:
                    out += data[pos:m.start()] + sei
                    pos = m.start()
        data = bytes(out) + data[pos:]
        with open(raw, "wb") as f:
            f.write(data)
    with open(srt, "w", encoding="utf-8") as f:
        f.write(T.fixtures.srt(SPOKEN))
    ff("-r", str(RATE), "-i", raw, "-f", "lavfi", "-i", f"sine=d={LONG}", "-i", srt, "-map", "0:v", "-map", "1:a", "-map", "2", *(extra or x264(open_gop)),
       "-c:a", "aac", "-c:s", "mov_text" if path.endswith(".mp4") else "srt", path)
    return path


def read(p):
    with open(p, "rb") as f:
        return f.read()


def clusters(data):
    f, out = io.BytesIO(data), []
    for _ in range(1):
        _, _, n = cc._head(f)
        f.seek(n, 1)
        cc._head(f)
    while f.tell() < len(data):
        _, ident, n = cc._head(f)
        body = f.read(n)
        if ident == cc.CLUSTER:
            out.append(body)
    return out


def crc_ok(data):
    parts = clusters(data)
    return bool(parts) and all(c[:2] == b"\xbf\x84" and c[2:6] == zlib.crc32(c[6:]).to_bytes(4, "little") for c in parts)


# ------------------------------------------------------------------ finding them
OPEN, CLOSED = film(f"{MEDIA}/1/F.mkv"), film(f"{MEDIA}/2/F.mkv", open_gop=0)
PLAIN, LATE = film(f"{MEDIA}/3/F.mkv", captions=False), film(f"{MEDIA}/4/F.mkv", since=11)
long = media.probe(OPEN)["duration"]
check([cc.find(p, long) for p in (OPEN, CLOSED, PLAIN, LATE)] == [True, True, False, True], "captions are found, also when they start in the middle")
with open(f"{MEDIA}/broken.mkv", "wb") as fh:
    fh.write(read(OPEN)[:3000])
check(cc.find(f"{MEDIA}/broken.mkv", long) is None, "a file that can't be read: not known, instead of 'none'")
os.remove(f"{MEDIA}/broken.mkv")
MP4 = film(f"{MEDIA}/5/F.mp4")
MPEG = film(f"{MEDIA}/6/F.mkv", captions=False, extra=["-c:v", "mpeg4"])
check(cc.why_not(OPEN) is None and "MKV" in cc.why_not(MP4) and "H.264" in cc.why_not(MPEG), f"only H.264 in MKV can be cut -> {cc.why_not(MPEG)}")

# ------------------------------------------------------------------ the copy, byte by byte
for name, p in (("open", OPEN), ("closed", CLOSED)):
    was = read(p)
    made = [x for x in cc.without(io.BytesIO(was), len(was))]
    now, n = b"".join(d for d, _ in made), sum(k for _, k in made)
    marks = was.count(cc.MARK)
    check(n == marks >= RATE * LONG * .95 and len(now) == len(was) and cc.MARK not in now, f"{name} GOPs: every marker is renamed, the length stays -> {n}")
    diff = sum(a != b for a, b in zip(was, now))
    check(marks <= diff <= marks + 4 * len(clusters(was)), f"{name} GOPs: nothing else changes but the clusters' checksums -> {diff} bytes")
    check(crc_ok(was) and crc_ok(now), f"{name} GOPs: those checksums are right before and after")
for bad, what in ((was[:-500], "cut off"), (b"RIFF" + was, "not Matroska"), (b"", "empty")):
    try:
        list(cc.without(io.BytesIO(bad), len(bad)))
        check(False, f"{what}: went unnoticed")
    except cc.NotSupported as e:
        check(True, f"{what}: refused -> {e}")

# ------------------------------------------------------------------ an automatic check only says so
settings.set("dry_run", False)
for k, p in enumerate((OPEN, CLOSED, PLAIN, LATE, MP4, MPEG), 1):
    movie(k, p)
before = T.sums()
T.Speech(SPOKEN).install()
for k in range(1, 6):
    engine.enqueue("check", "radarr", k)
T.drain()
check([state(k)["cc"] for k in range(1, 6)] == [1, 1, 0, 1, 2], f"found by a normal check, live -> {[state(k)['cc'] for k in range(1, 6)]}")
check(T.sums() == before and not db.q("SELECT 1 FROM changes"), "...and no film is touched")
real_find, asked = cc.find, []
cc.find = lambda *a, **k: asked.append(a) or real_find(*a, **k)
engine.enqueue("cc_item", "radarr", 1)
engine.sync_files = lambda *a, **k: None
T.drain()
check(not asked, "a film that hasn't changed isn't read again")
cc.find = real_find


def leftovers():
    return [n for d, _, names in os.walk(MEDIA) for n in names if n.endswith(".tmp") or writer.BACKUP_DIR in d]


def cut(n):
    db.x("DELETE FROM activity")
    engine.enqueue("cut_cc", "radarr", n)
    T.drain()
    return (db.q1("SELECT title, message FROM activity ORDER BY id DESC LIMIT 1") or {"title": "", "message": ""})


# ------------------------------------------------------------------ whatever goes wrong, the original stays
def failing(what, where, name, by, says=""):
    real = getattr(where, name)
    setattr(where, name, by(real))
    try:
        said = cut(1)
    finally:
        setattr(where, name, real)
    check(T.sums() == before and not leftovers() and not db.q("SELECT 1 FROM changes") and state(1)["cc"] == 1 and says in T.shown(said["message"]) + T.shown(said["title"]),
          f"{what}: the original stays -> {said['title']}. {said['message'][:130]}")


def boom(*_a, **_k):
    raise OSError(28, "No space left on device")


def after_half(real):
    def pieces(f, size):
        for k, x in enumerate(real(f, size)):
            if k > 12:
                boom()
            yield x
    return pieces


def flip(real):      # the disk writes something else
    def copy(video, tmp, step):
        out = real(video, tmp, step)
        with open(tmp, "r+b") as f:
            f.seek(-100, 2)
            f.write(b"\x55" * 9)
        return out
    return copy


def replaced_meanwhile(real):
    def look(video, tmp, *a):
        real(video, tmp, *a)
        st = os.stat(video)
        os.utime(video, ns=(st.st_atime_ns, st.st_mtime_ns))       # same size, same time, but it was touched
    return look


def switched_on(real):
    def look(*a):
        real(*a)
        settings.set("dry_run", True)
    return look


class Disk:
    free = 10 ** 9


only_video = lambda real: lambda a, b: boom() if b == OPEN and a.endswith(".tmp") else real(a, b)      # noqa: E731
failing("disk full while copying", cc, "without", after_half, "No space")
failing("not enough room", writer.shutil, "disk_usage", lambda real: lambda p: Disk, "Za mało wolnego miejsca")
failing("the copy is damaged on disk", writer, "_copy_without", flip, "różni się")
failing("captions still there", cc, "renamed", lambda real: lambda d: (d, d.count(cc.MARK)), "nadal jest CC")
failing("other tracks", writer.media, "probe", lambda real: lambda p: {**real(p), "audio": []} if p.endswith(".tmp") else real(p), "inne ścieżki")
lost = f"{T.CFG}/lost.mkv"      # what filter_units=remove_types=6 does to a film with open GOPs
usual = film(f"{T.CFG}/usual.mkv", extra=["-c:v", "libx264", "-x264-params", "open-gop=1:keyint=24:min-keyint=24:bframes=3:scenecut=0"])
ff("-i", usual, "-map", "0", "-c", "copy", "-bsf:v", "filter_units=remove_types=6", lost)
probe, same = media.probe, media.probe(usual)
media.probe = lambda p: same
try:
    writer._check_copy(usual, lost, writer.sha(read(lost)), os.path.getsize(lost), lambda part: None)
    check(False, "a copy that can't be seeked was accepted")
except writer.CantCut as e:
    check(True, f"a copy that can't be seeked is refused -> {e}")
check(all(cc.pictures(usual, t) and cc.pictures(usual, t) != cc.pictures(lost, t) for t in cc.places(long)), "...its pictures after a jump aren't those of the original")
media.probe = probe
failing("the film changed meanwhile", writer, "_check_copy", replaced_meanwhile, "zmienił się")
failing("the backup folder can't be made", writer.os, "makedirs", lambda real: boom)
failing("the switch fails", writer.os, "replace", only_video)
failing("...after the switch", writer, "_sync_folder", lambda real: boom)
failing("dry run switched on meanwhile", writer, "_check_copy", switched_on, "Dry run")
check(cut(1)["title"] == "Dry run" and T.sums() == before, "dry run: refused")
settings.set("dry_run", False)
real = writer._check_copy
writer._check_copy = lambda *a: setattr(engine, "stopping", True) or real(*a)
check(cut(1)["title"] == "Stopped by you" and T.sums() == before and not leftovers() and not db.q("SELECT 1 FROM changes"), "Stop: the original stays")
writer._check_copy = real
os.link(OPEN, f"{MEDIA}/seed.mkv")
check("hardlink" in cut(1)["message"], "a film that is still being seeded is refused")
os.remove(f"{MEDIA}/seed.mkv")
check("MKV" in cut(5)["message"] and "nie znaleziono CC" in T.shown(cut(3)["message"]) and T.sums() == before, "MP4, or no captions: nothing to do")


# ------------------------------------------------------------------ the power goes: recover() sorts it out
def dies(where, name, by):
    """Stop at a point, with nothing cleaned up."""
    real, back, unlink, gone = getattr(where, name), writer._put_back, writer._unlink, writer._gone
    setattr(where, name, by(real))
    writer._put_back = writer._unlink = writer._gone = boom
    try:
        cut(1)
    finally:
        setattr(where, name, real)
        writer._put_back, writer._unlink, writer._gone = back, unlink, gone
    return [r["status"] for r in db.q("SELECT status FROM changes")], leftovers()


for what, args in (("while copying", (cc, "without", after_half)), ("before the switch", (writer.os, "replace", only_video))):
    left = dies(*args)
    check(left[0] == ["pending"] and left[1] and T.sums()["1/F.mkv"] == before["1/F.mkv"], f"cut off {what}: the film is there -> {left}")
    if what == "before the switch":
        writer.clear_backups(videos_only=True)
        check(len(leftovers()) == len(left[1]), "clearing backups doesn't touch a change under way")
    writer.recover()
    check(T.sums() == before and not leftovers() and not db.q("SELECT 1 FROM changes"), f"cut off {what}: taken back")
left = dies(writer, "_sync_folder", lambda real: boom)
writer.recover()
check(left[0] == ["pending"] and db.q1("SELECT status FROM changes")["status"] == "active" and cc.find(OPEN, long) is False, "cut off after the switch: it's complete")
engine.enqueue("restore", db.q1("SELECT id FROM changes")["id"])
T.drain()
check(T.sums() == before and not leftovers(), "...and can be undone")
real = writer.os.link
writer.os.link = boom
db.x("DELETE FROM changes")
left = dies(writer.os, "replace", only_video)
check(not os.path.exists(OPEN) and left[0] == ["pending"], "a disk without hardlinks, cut off between the two moves")
writer.recover()
writer.os.link = real
check(T.sums() == before and not leftovers(), "...the original is back")

# ------------------------------------------------------------------ a good one
db.x("DELETE FROM changes")
engine.set_cc("radarr", 1, None, None)
results.put("radarr", 1, "pol", status="in_sync", sig=T.engine_mod.local_sig(OPEN))
mode = os.stat(OPEN).st_mode
said = cut(1)
ch = db.q1("SELECT * FROM changes")
f = state(1)
check(T.shown(said["title"]) == "Wycięto CC: Film 1" and ch["status"] == "active" and f["cc"] == 0 and cc.find(OPEN, long, every=True) is False, f"cut -> {said['message']}")
check(media.probe(OPEN) == media.probe(LATE) and os.stat(OPEN).st_mode == mode and os.stat(OPEN).st_nlink == 1, "same tracks, same length, same rights")
check(f["status"] == "in_sync" and f["sig"] == T.engine_mod.local_sig(OPEN), "its subtitles needn't be measured again")
bak = db.jload(ch["extra"])["original"]
check(writer.sha(read(bak)) == before["1/F.mkv"] and writer.backup_usage()["videos"] == {"n": 1, "bytes": os.path.getsize(bak)},
      "the original is kept, and its size is shown")
check([os.path.basename(bak)[0] != ".", os.path.basename(os.path.dirname(bak))] == [True, ".subarr-backup"], "in a hidden folder next to the film")
db.x("UPDATE changes SET ts=1")
writer.cleanup(1)
check(os.path.isfile(bak), "no automatic clean-up takes the original")

with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)
    page = c.get("/item/radarr/1").text
    check("Wygląda dobrze, usuń oryginał" in page and "Przywróć oryginał" in page and "Przywrócić oryginalne napisy" not in page, "the page of the film offers both ways")
    page = c.get("/item/radarr/2").text
    check("CC w obrazie" in page and "Wytnij CC" in page, "a film with captions says so")
    check("Wytnij CC" not in c.get("/item/radarr/5").text.split("Co się działo")[0].replace("Wyciąć CC", "") and "tylko z plików MKV" in c.get("/item/radarr/5").text, "one that can't be cut says why")
    page = c.get("/movies?state=cc").text
    check(all(f'/item/radarr/{k}"' in page for k in (2, 4, 5)) and '/item/radarr/3"' not in page and '/item/radarr/1"' not in page, "the library can show only those")
    check("CC wycięte z filmu" in c.get("/history").text, "History lists it")
    settings.set("dry_run", True)
    check(c.post("/api/files/cut-cc", headers=H, json={"app": "radarr", "ids": [2]}).status_code == 400 and
          c.post("/api/items/cut-cc", headers=H, json={"app": "radarr", "ids": [2]}).status_code == 400 and
          c.post(f"/api/changes/{ch['id']}/drop-original", headers=H).status_code == 400, "dry run: the buttons refuse too")
    # undoing works in dry run, byte for byte
    c.post(f"/api/changes/{ch['id']}/restore", headers=H, json={})
    T.drain()
    check(T.sums() == before and not leftovers() and state(1)["cc"] == 1 and state(1)["status"] == "in_sync", "Restore: the same film as before, byte for byte")
    settings.set("dry_run", False)
    # two at once, from the library
    check(c.post("/api/items/cut-cc", headers=H, json={"app": "radarr", "ids": [1, 2, 3, 5]}).json()["queued"] == 2, "several titles: only the files that can be cut")
    T.drain()
    a, b = db.q("SELECT * FROM changes WHERE status='active' ORDER BY id")
    check(a["batch"] == b["batch"] is not None and state(1)["cc"] == state(2)["cc"] == 0, "both are done, one after the other")
    c.post(f"/api/changes/{a['id']}/drop-original", headers=H)
    T.drain()
    check(not os.path.exists(f"{MEDIA}/1/.subarr-backup") and db.q1("SELECT status FROM changes WHERE id=?", (a["id"],))["status"] == "expired"
          and cc.find(OPEN, long) is False, "'Looks good': the original is gone, the film stays")
    check(c.post(f"/api/changes/{a['id']}/drop-original", headers=H).status_code == 400, "...once")
    # Radarr put another film there
    with open(CLOSED, "wb") as fh:
        fh.write(b"another film")
    engine.enqueue("restore", b["id"])
    T.drain()
    check(read(CLOSED) == b"another film" and os.path.isfile(db.jload(b["extra"])["original"]), "a film replaced since isn't overwritten")
    os.remove(CLOSED)
    engine.enqueue("drop_original", b["id"])
    T.drain()
    check(os.path.isfile(db.jload(b["extra"])["original"]), "no film in place: the original isn't deleted")

T.done()
