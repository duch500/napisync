"""What was once kept stays kept: numbers that come round again, renamed films, files saved at the wrong moment, a disk that
doesn't answer, and small things inside a subtitle that re-timing has to carry along.

Run:  python -m tests.test_keeping
"""
import errno
import json
import os
import shutil
import time

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import engine as engine_module, results, subs, writer

os.environ["SUBARR_SEARCH_ROOTS"] = MEDIA
settings.set("dry_run", False)
EN = T.talk(1500)
BAD = [(a + 40 * (i % 3), b + 40 * (i % 3), f"Zła kwestia {i}") for i, (a, b, _) in enumerate(T.talk(1500, seed=9))]
T.Speech(EN).install(1500)
for k, v in {"bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False, "bazarr_daily_limit": 1000}.items():
    settings.set(k, v)


def read(p):
    with open(p, "rb") as f:
        return f.read()


def put(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return p


def line(x):
    return f"1\n00:00:01,000 --> 00:00:02,000\n{x}\n"


def everywhere(*roots):
    return [read(os.path.join(d, f)) for r in roots for d, _, fs in os.walk(r) for f in fs]


def numbers_again(cid):
    """An older copy of the database was put back: the numbers of changes since then come round again."""
    db.x("DELETE FROM changes WHERE id>=?", (cid,))
    db.x("UPDATE sqlite_sequence SET seq=? WHERE name='changes'", (cid - 1,))


# ------------------------------------------------------------------ a database copy was put back
p = put(f"{MEDIA}/1/F.pl.srt", line("made by hand").encode())
movie(1, f"{MEDIA}/1/F.mkv")
first = read(p)
cid = writer.save("radarr", 1, 1, "bazarr", p, line("from Bazarr"))
numbers_again(cid)
again = writer.save("radarr", 1, 1, "bazarr", p, line("newer"))
check(first in everywhere(writer.originals()), "numbers of changes come round again: the original kept under that number is still there")
check(again > cid, "...because the new change got a number of its own")
writer.restore(again)
check(read(p) == line("from Bazarr").encode(), "...and undoing it brings back the right version")

keep = set(everywhere(writer.originals()))
numbers_again(cid)
swap = writer.Swap("radarr", 1, 1, "bazarr", [p], "pol")
swap.arrived()
swap.cancel([p])
check(keep <= set(everywhere(writer.originals())), "an order that came to nothing deletes no originals of an earlier change")

# the same with a film
real = {k: getattr(writer.cc, k) for k in ("why_not", "without")}
checked = writer._check_copy
writer.cc.why_not = lambda path: None
writer.cc.without = lambda src, size: iter([(src.read().replace(b"CC", b"--"), 1)])
writer._check_copy = lambda *a: None
writer.ROOM = 0
video = put(f"{MEDIA}/2/F.mkv", b"old release CC")
movie(2, video)
cid = writer.strip_cc("radarr", 2, 2, video)
numbers_again(cid)
put(video, b"new release CC")


def refuse(*_a):
    raise writer.CantCut("check failed")


writer._check_copy = refuse
try:
    writer.strip_cc("radarr", 2, 2, video)
except writer.CantCut:
    pass
check(read(video) == b"new release CC", "a cut that was refused leaves the film that was there, not an older original with the same number")
check(b"old release CC" in everywhere(f"{MEDIA}/2"), "...and the older original stays, too")
writer._check_copy = lambda *a: None
cid = writer.strip_cc("radarr", 2, 2, video)
have = everywhere(f"{MEDIA}/2")
check(b"old release CC" in have and b"new release CC" in have, "a cut that worked keeps both originals")
writer.restore(cid)
check(read(video) == b"new release CC", "...and undoing it brings back its own one")
cid = writer.strip_cc("radarr", 2, 2, video)
for name in ("G", "Better"):
    os.rename(f"{MEDIA}/2", f"{MEDIA}/2 {name}")
    os.rename(f"{MEDIA}/2 {name}/F.mkv", f"{MEDIA}/2 {name}/{name}.mkv")
    db.x("UPDATE files SET path=? WHERE file_id=2", (f"{MEDIA}/2 {name}/{name}.mkv",))
    if name == "G":
        writer.restore(cid)
        check(read(f"{MEDIA}/2 G/G.mkv") == b"new release CC" and not os.path.exists(f"{MEDIA}/2"), "the film was renamed after a cut: undoing puts the original under the new name")
        os.rename(f"{MEDIA}/2 G/G.mkv", f"{MEDIA}/2 G/F.mkv")
        os.rename(f"{MEDIA}/2 G", f"{MEDIA}/2")
        cid = writer.strip_cc("radarr", 2, 2, video)
    else:
        put(f"{MEDIA}/2 Better/Better.mkv", b"a better one")
        try:
            writer.restore(cid)
            no = False
        except writer.CantRestore:
            no = True
        check(no and read(f"{MEDIA}/2 Better/Better.mkv") == b"a better one" and b"new release CC" in everywhere(f"{MEDIA}/2 Better"), "...and another release there stays, and so does the original")
long = put(f"{MEDIA}/3/{'ż' * 122}F.mkv", b"long name CC")
movie(3, long)
cid = writer.strip_cc("radarr", 3, 3, long)
writer.restore(cid)
check(read(long) == b"long name CC", "a film with a very long name can be cut and undone")
p = put(f"{MEDIA}/3/{'日本語' * 26}F.pl.srt", line("a").encode())
writer.restore(writer.save("radarr", 3, 3, "bazarr", p, line("b")))
check(read(p) == line("a").encode(), "...and subtitles with one, too")

# ------------------------------------------------------------------ the disk doesn't answer for a moment during a cut
isfile, stat_, replace = os.path.isfile, os.stat, os.replace
video = put(f"{MEDIA}/4/F.mkv", b"a film CC")
movie(4, video)
away = [False]


def no_answer(path, *a, **k):
    if away[0] and isinstance(path, str) and writer.BACKUP_DIR in path:
        raise OSError(errno.EIO, "Input/output error")
    return stat_(path, *a, **k)


def replaced_and_gone(a, b):
    replace(a, b)
    if b == video:
        away[0] = True
        raise OSError(errno.EIO, "Input/output error")


os.stat, os.replace = no_answer, replaced_and_gone
try:
    writer.strip_cc("radarr", 4, 4, video)
except OSError:
    pass
os.stat, os.replace, away[0] = stat_, replace, False
writer.recover()
ch = db.q1("SELECT * FROM changes WHERE item_id=4")
check(read(video) == b"a film CC" or (ch and ch["status"] == "active"), "the disk went quiet in the middle of a cut: the cut film has its line in History, or the original is back")
if ch and ch["status"] == "active":
    writer.restore(ch["id"])
check(read(video) == b"a film CC", "...and the original can be brought back")
writer._check_copy = checked
for k, f in real.items():
    setattr(writer.cc, k, f)

# ------------------------------------------------------------------ you save a file while Bazarr is working
WORSE = [(a, b, f"{t} inaczej") for a, b, t in BAD]
mine = "".join(f"{i + 1}\n00:{i // 60:02d}:{i % 60:02d},000 --> 00:{i // 60:02d}:{i % 60:02d},900\nMoja ręczna praca {i}\n\n" for i in range(200)).encode()
engine.WAIT = engine.WAIT_TRANSLATION = 30
n = 10
for job in ("pick", "bazarr_now"):
    for had in (True, False):
        for theirs in (True, False):
            n += 1
            d = f"{MEDIA}/{n}"
            movie(n, T.mkv(f"{d}/F.mkv", [("eng", 1, "")], seconds=12))
            if had:
                T.write(f"{d}/F.pl.srt", BAD)
            b = FakeBazarr(delay=.2).install()
            b.offers = [offer("0", 90), offer("1", 80)]

            def writes(what, d=d, theirs=theirs):
                if what["subtitle"] == "0":
                    if theirs:
                        T.write(f"{d}/F.pl.srt", WORSE)
                    put(f"{d}/F.pl.srt", mine)
                else:
                    T.write(f"{d}/F.pl.srt", WORSE)
            b.write = writes
            if job == "pick":
                engine.enqueue("offers", "radarr", n, "pol")
                T.drain()
                engine.enqueue("pick", "radarr", n, "pol", engine.offers["radarr", n, "pol"]["at"], 0)
            else:
                results.put("radarr", n, "pol", status="bazarr_queued")
                engine.enqueue("bazarr_now", "radarr", n, False)
            T.drain()
            check(mine in everywhere(d, T.CFG), f"{job}: your file saved while Bazarr worked still exists "
                  f"({'over an old one' if had else 'where there was none'}, Bazarr {'wrote' if theirs else 'did not write'})")
check(os.path.isdir(writer.rejected()) and any("/rejected/" in a["message"] for a in db.q("SELECT message FROM activity")),
      "Activity says where the rejected files are")
folder = writer.rejected()
old = next(os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs)
os.utime(old, (time.time() - 40 * 86400,) * 2)
count = len(everywhere(folder))
engine.enqueue("cleanup")
T.drain()
check(not os.path.exists(old) and len(everywhere(folder)) == count - 1, "rejected files go after 30 days, the newer ones stay")
size = writer.REJECTED_BYTES
writer.REJECTED_BYTES = 0
writer.prune_rejected()
writer.REJECTED_BYTES = size
check(not everywhere(folder), "...and the oldest go when there's too much of them")

# ------------------------------------------------------------------ the film was renamed since
for title, lang_name, ext in (("Old", "Old.pl.srt", ".pl.srt"), ("Old Film (2020)", "Old Film (2020).Poprawione przez Napisync.pl.srt", ".Poprawione przez Napisync.pl.srt")):
    for recorded in (True, False):
        n += 1
        a, b2 = f"{MEDIA}/ren{n}", f"{MEDIA}/ren{n} (2020)"
        p = put(f"{a}/{lang_name}", line("orig").encode())
        put(f"{a}/{title}.mkv", b"x")
        movie(n, f"{a}/{title}.mkv")
        cid = writer.save("radarr", n, n, "bazarr", p, line("fixed"))
        if not recorded:        # as versions before 1.0 wrote it
            x = json.loads(db.q1("SELECT extra FROM changes WHERE id=?", (cid,))["extra"])
            x.pop("film", None)
            db.x("UPDATE changes SET extra=? WHERE id=?", (json.dumps(x), cid))
        os.rename(a, b2)
        os.rename(f"{b2}/{title}.mkv", f"{b2}/New.mkv")
        os.rename(f"{b2}/{lang_name}", f"{b2}/New{ext}")
        db.x("UPDATE files SET path=? WHERE file_id=?", (f"{b2}/New.mkv", n))
        writer.restore(cid)
        check(read(f"{b2}/New{ext}") == line("orig").encode() and sorted(os.listdir(b2)) == sorted(["New.mkv", f"New{ext}"]) and not os.path.exists(a),
              f"a renamed film: undoing finds its subtitles under the new name ({ext}, {'new' if recorded else 'older'} record)")
        back = db.q1("SELECT id FROM changes WHERE undo_of=?", (cid,))["id"]
        writer.restore(back)
        check(read(f"{b2}/New{ext}") == line("fixed").encode(), "...and undoing that works as well")

n += 1
d = f"{MEDIA}/ren{n}"
p = put(f"{d}/Old.pl.srt", line("orig").encode())
put(f"{d}/Old.mkv", b"x")
movie(n, f"{d}/Old.mkv")
cid = writer.save("radarr", n, n, "bazarr", p, line("fixed"))
os.remove(p)
os.rename(f"{d}/Old.mkv", f"{d}/Better.mkv")
put(f"{d}/Better.pl.srt", line("for the better release").encode())
db.x("UPDATE files SET path=? WHERE file_id=?", (f"{d}/Better.mkv", n))
for force in (False, True):
    try:
        writer.restore(cid, force)
        why = None
    except writer.ChangedSince:
        why = "changed"
    except writer.CantRestore as e:
        why = str(e)
    check(why not in (None, "changed") and sorted(os.listdir(d)) == ["Better.mkv", "Better.pl.srt"] and read(f"{d}/Better.pl.srt") == line("for the better release").encode(),
          f"another release with other subtitles: undoing {'by force ' if force else ''}says no and leaves no stray file")

# a file that was put aside, then the film renamed
n += 1
d = f"{MEDIA}/ren{n}"
p = put(f"{d}/Old.pl.srt", line("orig").encode())
put(f"{d}/Old.mkv", b"x")
movie(n, f"{d}/Old.mkv")
cid = writer.remove_sidecar("radarr", n, n, p)
os.rename(f"{d}/Old.mkv", f"{d}/New.mkv")
db.x("UPDATE files SET path=? WHERE file_id=?", (f"{d}/New.mkv", n))
writer.restore(cid)
check(sorted(os.listdir(d)) == ["New.mkv", "New.pl.srt"], "subtitles put aside before the film was renamed come back under its new name")

# ------------------------------------------------------------------ ...while Bazarr was late
for comes in (False, True):
    n += 1
    a, b2 = f"{MEDIA}/late{n}", f"{MEDIA}/late{n} (2020)"
    movie(n, T.mkv(f"{a}/F.mkv", [("eng", 1, "")], seconds=12))
    T.write(f"{a}/F.pl.srt", BAD)
    was = read(f"{a}/F.pl.srt")
    b = FakeBazarr(delay=1.0).install()
    b.offers, b.write, engine.WAIT = [offer("0", 90)], lambda what: None, .7
    engine.enqueue("offers", "radarr", n, "pol")
    T.drain()
    engine.enqueue("pick", "radarr", n, "pol", engine.offers["radarr", n, "pol"]["at"], 0)
    T.drain()
    check(len(writer.waiting_orders()) == 1, "an order nobody waits for any longer")
    os.rename(a, b2)
    db.x("UPDATE files SET path=? WHERE file_id=?", (f"{b2}/F.mkv", n))
    db.x("UPDATE items SET path=? WHERE item_id=?", (b2, n))
    if comes:
        T.write(f"{b2}/F.pl.srt", EN)
    b.idle()
    time.sleep(.3)
    engine.see_to_orders()
    T.drain()
    check(not writer.waiting_orders(), "the folder was renamed meanwhile: the order is settled all the same")
    ch = db.q1("SELECT * FROM changes WHERE file_id=? AND status='active'", (n,))
    if comes:
        writer.restore(ch["id"])
    check((ch is not None) == comes and read(f"{b2}/F.pl.srt") == was and not os.path.exists(a), f"...{'and what came can be undone' if comes else 'nothing came, so there is nothing to undo'}")
engine.WAIT = 30

# you save your own file between two candidates, and the second one comes late: undoing brings yours back
d = f"{MEDIA}/between"
p = f"{d}/F.pl.srt"
movie(90, f"{d}/F.mkv")
put(f"{d}/F.mkv", b"x")
swap = writer.Swap("radarr", 90, 90, "bazarr", [], "pol")
swap.ordered({"at": 0})
put(p, line("candidate 1").encode())
swap.arrived([p], [p])
swap.drop(p)
put(p, line("mine").encode())
swap.protect([p])
swap.ordered({"at": 0})
put(p, line("candidate 2, late").encode())
ch = next(c for c in writer.waiting_orders() if c["file_id"] == 90)
writer.settle_late(ch, [p], [p])
writer.restore(ch["id"])
check(os.path.exists(p) and read(p) == line("mine").encode(), "your file saved between two candidates comes back, it isn't deleted")

# a temporary file that couldn't be deleted isn't forgotten
real_remove = os.remove


def stuck(path, *a, **k):
    if str(path).endswith(".tmp"):
        raise OSError(errno.EIO, "Input/output error")
    return real_remove(path, *a, **k)


p = put(f"{MEDIA}/tmp/F.pl.srt", line("a").encode())
cid = writer._open_change("radarr", 91, 91, "bazarr", p)
writer._describe(cid, [[p, None, writer.sha(line("a").encode()), "?"]])
left = put(writer._tmp(cid, p), b"half")
os.remove = stuck
writer.recover()
os.remove = real_remove
check(os.path.exists(left) and db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"] == "pending", "a leftover that can't be deleted now is seen to later")
writer.recover()
check(not os.path.exists(left), "...and then it's gone")

# ------------------------------------------------------------------ letters
utf = "".join(f"{i + 1}\n00:{i // 60:02d}:{i % 60:02d},000 --> 00:{i // 60:02d}:{i % 60:02d},900\nIt’s me – don’t {i}\n\n" for i in range(60)).encode()
for lang in ("eng", "pol"):
    try:
        text = subs.decode(utf + b"99\n00:24:50,000 --> 00:24:51,000\nSubtitles by Ren\xe9\n", lang)
    except subs.UnsureEncoding:
        text = None
    check(text is None, f"one old letter in a file that is otherwise UTF-8: left alone, not read as something else ({lang})")
check(subs.decode("Café à la crème, garçon! Où êtes-vous né?".encode("cp1252"), "fre") == "Café à la crème, garçon! Où êtes-vous né?", "a file that really is in an old encoding is still read")

# ------------------------------------------------------------------ a read-only disk complains even about a file that isn't there
gone, there = f"{MEDIA}/nothing.srt", put(f"{MEDIA}/there.srt", b"x")
remove = os.remove


def read_only(path, *_a, **_k):
    raise OSError(errno.EROFS, "Read-only file system", path)


os.remove = os.unlink = read_only
said = []
for path in (gone, there):
    try:
        writer._gone(path)
        said.append("fine")
    except OSError:
        said.append("refused")
os.remove = os.unlink = remove
lstat = os.lstat


def away(path, *_a, **_k):
    raise OSError(errno.ESTALE, "Stale file handle", path)


os.remove = os.unlink = os.lstat = away
try:
    writer._gone(there)
    check(False, "a disk that doesn't answer isn't taken for a file that is gone")
except OSError as e:
    check(e.errno == errno.ESTALE, "a disk that doesn't answer isn't taken for a file that is gone")
os.remove = os.unlink = remove
os.lstat = lstat
check(said == ["fine", "refused"], f"taking away what isn't there is fine on a read-only disk, what is there is refused -> {said}")
os.remove(there)

# ------------------------------------------------------------------ what a time line and a line of karaoke carry
vtt = "WEBVTT\n\n00:00:10.000 --> 00:00:14.000 line:0\nOne <00:00:11.000>two <00:12.000><c>three</c>\n"
sub = subs.parse(vtt, "vtt").retime(lambda s, e: (s + 5, e + 5))
check("<00:00:16.000>two <00:00:17.000><c>three</c>" in sub.dumps(), "times of single words in a VTT line move with the line")
srt = "1\n00:00:01,000 --> 00:00:02,000  X1:100 X2:200 Y1:300 Y2:350\nUp here\n"
check("00:00:03,000 --> 00:00:04,000  X1:100 X2:200 Y1:300 Y2:350\n" in subs.parse(srt).retime(lambda s, e: (s + 2, e + 2)).dumps(), "the place on the screen after an SRT time stays")

# ------------------------------------------------------------------ cleaning codes only from the file that was measured
settings.set("clean_codes", True)
settings.set("second_language", "")
settings.set("subtitle_language", "eng")
n += 1
d = f"{MEDIA}/{n}"
movie(n, T.mkv(f"{d}/F.mkv", [("eng", 1, "")], seconds=12))
T.write(f"{d}/F.en.srt", [(a, b, t + "@hx") for a, b, t in EN])
taken = engine_module.Engine.clean_codes
other = line("somebody\\hsaved this").encode()


def saved_first(self, *a, **k):
    put(f"{d}/F.en.srt", other)
    return taken(self, *a, **k)


engine_module.Engine.clean_codes = saved_first
engine.enqueue("check_now", "radarr", n)
T.drain()
engine_module.Engine.clean_codes = taken
check(read(f"{d}/F.en.srt") == other, "codes are only cleaned out of the file that was measured")
engine.enqueue("check_now", "radarr", n)
T.drain()
T.write(f"{d}/F.en.srt", [(a, b, t + "@hx") for a, b, t in EN])
engine.enqueue("check_now", "radarr", n)
T.drain()
check(b"\\h" not in read(f"{d}/F.en.srt"), "...and from that one they are")
shutil.rmtree(writer.rejected(), ignore_errors=True)
T.done()
