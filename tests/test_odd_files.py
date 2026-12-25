"""Files that aren't what they seem: links, pipes, endless subtitles; numbers that come to mean other titles.

Run:  python -m tests.test_odd_files
"""
import json
import os
import threading
import time

from tests import helpers as T
from tests.helpers import CFG, MEDIA, check, db, engine, movie, settings

from app import arr, clips, history, media, results, subs, sync, writer

settings.set("dry_run", False)
LINES = [(1, 2, "raz"), (3, 4, "dwa")]


def content(p):
    with open(p, "rb") as f:
        return f.read()


def put(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return p


def took(fn):
    t = time.thread_time()        # its own work, not the wait for a processor busy with the other tests
    fn()
    return time.thread_time() - t


def refused(fn, *errors):
    try:
        fn()
    except errors or (OSError, RuntimeError, ValueError):
        return True
    return False


def cut(cid, film, bak, new=None):
    db.x("INSERT INTO changes (id, ts, app, item_id, file_id, kind, path, extra, status) VALUES (?, 1, 'radarr', 1, 1, 'strip_cc', ?, ?, 'active')",
         (cid, film, json.dumps({"original": bak, "size": os.path.getsize(bak), "new": new})))


# ------------------------------------------------------------------ links in the library
outside = put(f"{CFG}/outside/secret.txt", b"not yours")
srt = f"{MEDIA}/links/F.pl.srt"
os.makedirs(os.path.dirname(srt))
T.write(srt, LINES)
later = content(srt).decode().replace("00:00:01", "00:00:02")
nxt = db.q1("SELECT COALESCE(MAX(id), 0) + 1 AS n FROM changes")["n"]
nxt = max(nxt, (db.q1("SELECT seq FROM sqlite_sequence WHERE name='changes'") or {"seq": 0})["seq"] + 1)
os.symlink(outside, f"{MEDIA}/links/.napisync-{nxt}.tmp")
cid = writer.save("radarr", 1, 1, "retime", srt, later)
check(cid == nxt and content(outside) == b"not yours", "a link with the name of the temporary file isn't written through")
check(content(srt).decode() == later and not os.path.islink(srt) and os.listdir(f"{MEDIA}/links") == ["F.pl.srt"], "...and the subtitles are saved all the same")
os.symlink(outside, f"{MEDIA}/links/F.en.srt")
check(refused(lambda: writer.save("radarr", 1, 1, "bazarr", f"{MEDIA}/links/F.en.srt", later)) and content(outside) == b"not yours", "nor is a subtitle file that is a link")

film = put(f"{MEDIA}/links2/F.mkv", b"film")
os.symlink(os.path.dirname(outside), f"{MEDIA}/links2/{writer.BACKUP_DIR}")
behind = put(f"{CFG}/outside/{'9500.F.mkv'}", b"somebody's file")
st = os.stat(film)
cut(9500, film, f"{MEDIA}/links2/{writer.BACKUP_DIR}/9500.F.mkv", [st.st_size, int(st.st_mtime)])
writer.clear_backups()
check(content(behind) == b"somebody's file" and db.q1("SELECT status FROM changes WHERE id=9500")["status"] == "active", "deleting backups doesn't go through a linked folder")
check(refused(lambda: writer.drop_original(9500), writer.CantRestore) and os.path.exists(behind), "nor does deleting one original")
check(refused(lambda: writer.restore(9500), writer.CantRestore) and content(film) == b"film" and os.path.exists(behind), "nor bringing it back")
real = T.mkv(f"{MEDIA}/links3/F.mkv", [("eng", 1, "")])
os.symlink(os.path.dirname(outside), f"{MEDIA}/links3/{writer.BACKUP_DIR}")
was = content(real)
check(refused(lambda: writer.strip_cc("radarr", 1, 1, real), writer.CantCut) and content(real) == was, "nor cutting CC")

seen, fresh = [], writer._fresh
writer._fresh = lambda path: seen.append(path) or fresh(path)
put(f"{MEDIA}/links4/F.mkv", b"x" * 100)
refused(lambda: writer._copy_without(f"{MEDIA}/links4/F.mkv", f"{MEDIA}/links4/t.tmp", lambda part: None))
writer._fresh = fresh
check(seen == [f"{MEDIA}/links4/t.tmp"], "the copy without CC is a new file too")
for a, b in ((f"{CFG}/a.srt", f"{MEDIA}/b.srt"), (f"{MEDIA}/a.srt", f"{CFG}/b.srt")):
    put(a, b"x")
    check(refused(lambda a=a, b=b: writer.rename(a, b), RuntimeError) and os.path.exists(a) and not os.path.exists(b), "renaming stays in the library")
put(f"{CFG}/kept.srt", b"x")
check(refused(lambda: writer._restore_moved({"id": 1, "kind": "bazarr", "path": None}, {"moved": [[f"{CFG}/back.srt", f"{CFG}/kept.srt"]]}), RuntimeError) and not os.path.exists(f"{CFG}/back.srt"), "...bringing back too")

# a folder of the library that is itself a link is an ordinary thing
os.makedirs(f"{MEDIA}/disk2/Film")
os.symlink(f"{MEDIA}/disk2/Film", f"{MEDIA}/linked")
T.write(f"{MEDIA}/linked/F.pl.srt", LINES)
cid = writer.save("radarr", 1, 1, "retime", f"{MEDIA}/linked/F.pl.srt", later)
check(content(f"{MEDIA}/disk2/Film/F.pl.srt").decode() == later, "a film's folder that is a link works as before")
writer.restore(cid)
check(content(f"{MEDIA}/disk2/Film/F.pl.srt").decode() != later, "...undoing too")

# ------------------------------------------------------------------ paths from Sonarr and Radarr
settings.set("path_mappings", f"/movies={MEDIA}")
for path in ("/movies/../../etc/passwd", "/movies/..", "/movies/a/../../../x"):
    got = settings.map_path(path)
    check(os.path.normpath(got).startswith(MEDIA), f"a mapped path stays under its folder -> {got.replace(MEDIA, '')}")
check([settings.map_path(p) for p in ("/movies/A..B/c...mkv", "/movies", "/movies//x")] == [f"{MEDIA}/A..B/c...mkv", MEDIA, f"{MEDIA}//x"], "ordinary ones are as they were")
settings.set("path_mappings", "")
for p in (f"{CFG}/subarr.db", f"{MEDIA}/../{os.path.basename(MEDIA)}/x/F.srt", "/etc/F.srt", os.path.join(os.path.dirname(writer.__file__), "F.srt")):
    check(refused(lambda p=p: writer.save("radarr", 1, 1, "bazarr", p, later)), f"nothing is written there -> {p[-30:]}")
check(not os.path.exists("/etc/F.srt") and db.q1("SELECT 1 FROM settings"), "...really nothing")
check(not db.q("SELECT 1 FROM changes WHERE status='pending'"), "and no half-made change is left behind")

# ------------------------------------------------------------------ somebody saves a file in the very moment it's made
T.write(f"{MEDIA}/race/F.mkv.x", LINES) if os.path.isdir(f"{MEDIA}/race") else os.makedirs(f"{MEDIA}/race")
new, switch = f"{MEDIA}/race/F.pl.srt", os.link


def late(a, b, **kw):
    put(new, b"mine")
    return switch(a, b, **kw)


writer.os.link = late
check(refused(lambda: writer.save("radarr", 1, 1, "bazarr", new, later), writer.Changed) and content(new) == b"mine", "a file that appears just then isn't overwritten")
writer.os.link = switch
os.remove(new)


def twice(a, b, **kw):
    switch(a, b, **kw)
    raise FileExistsError(17, "asked again")


writer.os.link = twice
writer.save("radarr", 1, 1, "bazarr", new, later)
check(content(new).decode() == later, "a share that did it and says it was there already is believed")
os.remove(new)


def never(a, b, **kw):
    raise OSError(95, "not supported")


def unsure(a, b, **kw):
    switch(a, b, **kw)
    raise OSError(5, "input/output error")


writer.os.link = unsure
writer.save("radarr", 1, 1, "bazarr", new, later)
check(content(new).decode() == later and os.listdir(f"{MEDIA}/race") == ["F.pl.srt"], "...whatever error it gives, and nothing is left lying about")
os.remove(new)
writer.os.link = never
writer.save("radarr", 1, 1, "bazarr", new, later)
check(content(new).decode() == later and os.listdir(f"{MEDIA}/race") == ["F.pl.srt"], "a disk without hardlinks works too")
writer.os.link = switch

# ------------------------------------------------------------------ a pipe that calls itself a subtitle
os.makedirs(f"{MEDIA}/pipe")
put(f"{MEDIA}/pipe/F.mkv", b"x")
os.mkfifo(f"{MEDIA}/pipe/F.pl.srt")
check(media.sidecars(f"{MEDIA}/pipe/F.mkv") == [], "a pipe isn't listed as subtitles")
for what, fn in (("read", lambda: subs.read(f"{MEDIA}/pipe/F.pl.srt")), ("written over", lambda: writer.save("radarr", 1, 1, "bazarr", f"{MEDIA}/pipe/F.pl.srt", later))):
    said = []
    th = threading.Thread(target=lambda fn=fn, said=said: said.append(refused(fn)), daemon=True)
    th.start()
    th.join(5)
    check(said == [True], f"...nor {what}, nor waited for")

# ------------------------------------------------------------------ whose subtitles
for name in ("Alien.mkv", "Alien - Covenant.mkv", "Alien.en.srt", "Alien - Covenant.en.srt", "Alien - Lost.en.srt"):
    put(f"{MEDIA}/flat/{name}", b"x")
names = lambda film: [os.path.basename(s["path"]) for s in media.sidecars(f"{MEDIA}/flat/{film}")]      # noqa: E731
for name in ("Film.mkv", "Film.pl.mkv", "Film.pl.srt", "Odd.mkv", "Odd.en.srt.mkv", "Odd.en.srt"):
    put(f"{MEDIA}/flat/{name}", b"x")
check(names("Film.mkv") == ["Film.pl.srt"], f"a second copy named after a language doesn't take them away -> {names('Film.mkv')}")
check(names("Odd.mkv") == ["Odd.en.srt"], "a video named like a subtitle file does no harm")
check(names("Alien.mkv") == ["Alien - Lost.en.srt", "Alien.en.srt"] and names("Alien - Covenant.mkv") == ["Alien - Covenant.en.srt"], f"films in one folder: each has its own -> {names('Alien.mkv')}")

# ------------------------------------------------------------------ subtitles made to keep the only worker busy
vtt = "WEBVTT\n\n00:01.000 --> 00:02.000\n" + "a\n\n" * 400_000
t = took(lambda: subs.parse(vtt, "vtt"))
check(t < 5, f"blank lines inside a WebVTT cue: read in {t:.1f} s")
text = subs.parse("WEBVTT\n\n00:01.000 --> 00:02.000\na\n\nb\n\nc\n\n00:03.000 --> 00:04.000\nd\n\ne\n", "vtt")
check([c.text for c in text.cues] == ["a\nb\nc", "d\ne"], "...and all of the text is there")
many = [subs.Cue(i * 5400 / 60000, i * 5400 / 60000 + 1, "some words") for i in range(60000)]
t = took(lambda: clips.moments(many, 5400))
check(t < 5, f"clips from 60 000 lines: chosen in {t:.1f} s")
few = [subs.Cue(a, b, x) for a, b, x in T.talk(3000)]


def slow(near):
    return max(near, default=None, key=lambda c: sum(min(80, len(x.plain)) for x in near if c.start <= x.start < c.start + clips.LENGTH - 2))


fast, new_way = clips._densest, clips.moments(few, 3000)
clips._densest = slow
check(clips.moments(few, 3000) == new_way, "the same moments as before are chosen in an ordinary film")
clips._densest = fast
check(refused(lambda: subs.parse(subs.dump_srt([subs.Cue(i / 50, i / 50 + .01, "x") for i in range(subs.MAX_CUES + 1)])), subs.Unsure), "more lines than any film has: refused")
dense = sync.np.linspace(0, 300, 50_000)
t = took(lambda: sync.line_gap(dense, dense, 0, 240, 30))
check(sync.line_gap(dense, dense, 0, 240, 30) is None and t < 2, "50 000 lines in 5 minutes aren't compared two by two")

# ------------------------------------------------------------------ Radarr was set up again: the old numbers mean other films
listed = []


class Radarr:
    configured = True

    def tags(self):
        return []

    def items(self):
        return listed

    def files(self, n):
        return [{"id": m["fid"], "path": m["path"] + "/F.mkv", "size": 1} for m in listed if m["id"] == n]


arr.client = lambda app, *a: Radarr()


def title(n, tmdb, name, fid):
    d = f"{MEDIA}/again/{name}"
    if not os.path.isdir(d):
        T.mkv(f"{d}/F.mkv", [("eng", 1, "")])
        T.write(f"{d}/F.pl.srt", LINES)
    return {"id": n, "title": name, "tmdbId": tmdb, "path": d, "hasFile": True, "fid": fid}


db.x("DELETE FROM changes")
db.x("DELETE FROM files")
db.x("DELETE FROM items")
listed[:] = [title(1, 101, "Aaa", 11), title(2, 102, "Bbb", 12), title(3, 103, "Ccc", 13)]
engine.sync_library("radarr")
db.x("UPDATE items SET enabled=1 WHERE item_id IN (1, 3)")
for n in (1, 2, 3):
    engine.sync_files("radarr", n, touch=False)
engine.sync_library("radarr")
check([i["enabled"] for i in db.q("SELECT enabled FROM items ORDER BY item_id")] == [1, 0, 1] and len(db.q("SELECT 1 FROM files")) == 3, "the same titles again: nothing is lost")
sub = f"{MEDIA}/again/Aaa/F.pl.srt"
cid = writer.save("radarr", 1, 11, "retime", sub, later)
results.change("radarr", 11, status="ignored")
listed[:] = [title(1, 102, "Bbb", 13), title(2, 101, "Aaa", 12), title(3, 103, "Ccc", 11)]      # 1 and 2 swapped, all files renumbered
put(f"{CFG}/cache/posters/radarr-1-poster.jpg", b"Aaa")
p = f"{MEDIA}/again/Bbb/F.pl.srt"
swap = writer.Swap("radarr", 2, 12, "bazarr", [p], "pol")
swap.ordered({"since": 0, "names": ["x"], "ids": [], "at": 0})
kept_text = content(p)
put(p, b"")          # Bazarr left it empty, and nobody waited for it any longer
old_rows = db.q("SELECT title, enabled FROM items ORDER BY item_id")
engine.sync_library("radarr")
engine.sync_files("radarr", 1, touch=False)
check(db.q("SELECT title, enabled FROM items ORDER BY item_id") == old_rows and len(db.q("SELECT 1 FROM files")) == 3, "several numbers mean other titles: perhaps a wrong address, so nothing changes before you say so")
check(settings.get("_missing_radarr")["strange"] == 2 and any("other titles under" in a["title"] for a in db.q("SELECT title FROM activity")), "...and it asks")
right, listed[:] = list(listed), [title(1, 101, "Aaa", 11), title(2, 102, "Bbb", 12), title(3, 103, "Ccc", 13)]
engine.sync_library("radarr")
check(not settings.get("_missing_radarr") and db.q("SELECT title, enabled FROM items ORDER BY item_id") == old_rows, "the right address again: all is as it was")
listed[:] = right
engine.sync_library("radarr")
engine.job_confirm_removal("radarr")
check(not settings.get("_missing_radarr") and not os.path.exists(f"{CFG}/cache/posters/radarr-1-poster.jpg"), "you confirm: the list is read anew, without the old pictures")
got = {i["title"]: i["enabled"] for i in db.q("SELECT title, enabled FROM items")}
check(got == {"Aaa": 0, "Bbb": 0, "Ccc": 1}, f"what wasn't chosen isn't monitored; what stayed the same is -> {got}")
for n in (1, 2, 3):
    engine.sync_files("radarr", n, touch=False)
got = {f["file_id"]: os.path.basename(os.path.dirname(f["path"])) + str(f["item_id"]) for f in db.q("SELECT * FROM files")}
check(got == {13: "Bbb1", 12: "Aaa2", 11: "Ccc3"}, f"every file belongs to its own film -> {got}")
check(results.rows("radarr", 11)["pol"]["status"] == "unchecked", "...and has none of the other's results")
engine.job_late(swap.cid)
check(content(p) == kept_text and not db.q("SELECT 1 FROM changes WHERE status='pending'"), "an order to Bazarr from before is settled: the subtitles it emptied are back")
check(any("numbers its titles anew" in a["title"] for a in db.q("SELECT title FROM activity")), "it's said in Activity")
b = history.back(cid)
check(b and not b["blocked"] and history.change(cid)["title"] is None, "an earlier change belongs to no title now, but can still be undone")
engine.enqueue("restore", cid, False)
T.drain()
check(content(sub).decode() != later and db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "restored", "...and is")
T.done()
