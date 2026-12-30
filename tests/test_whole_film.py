"""Doubtful results looked at with everything that is said in the film (heard.py, dense.py, whole.py).

Run:  python -m tests.test_whole_film
"""
import os
import random

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import dense, heard, media, results, subs, sync
from app.engine import Engine

SECONDS = 1500
cues = T.talk(SECONDS)
cues = [c for c in cues if c[1] < SECONDS - 20]
settings.set("second_language", "eng")
settings.set("dry_run", False)
LIMITS = (0.7, 0.3)
rnd = random.Random(4)


def lines(some):
    return subs.Subtitle("srt", [subs.Cue(a, b, t) for a, b, t in some])


def said(some=cues):
    """What Whisper would say: every word with its time, some of them wrong or missing."""
    out, r = [], random.Random(1)
    for a, b, text in some:
        words = text.split()
        step = (b - a) / len(words)
        for i, w in enumerate(words):
            if r.random() > .08:
                out.append([a + i * step + r.gauss(0, .05), a + (i + 1) * step, w if r.random() > .06 else "uh", .9])
    return out


def cut(some, *jumps):
    """jumps: (from this second on, this much later)"""
    return [(a + sum(j for at, j in jumps if a >= at), b + sum(j for at, j in jumps if a >= at), t) for a, b, t in some]


def off(sub, v, some=cues):
    """How many of the lines end up within 0.3 s of where they belong."""
    new = dense.apply(sub, v)
    return sum(abs(c.start - a) <= .3 for c, (a, _, _) in zip(new.cues, some)) / len(some)


words = said()
# ------------------------------------------------------------------ the matching itself
v = dense.judge(lines(cues).cues, SECONDS, LIMITS, words=words)
check(v["kind"] == "in_sync" and v["deep"]["trusted"], f"good subtitles are in sync -> {v['detail']}")
many = lines(cut(cues, (200, .9), (420, -1.6), (700, 2.4), (930, -.8), (1200, 1.3)))
v = dense.judge(many.cues, SECONDS, LIMITS, words=words)
check(v["kind"] == "cut" and len(v["segments"]) == 6 and off(many, v) > .95, f"six parts, each found -> {off(many, v):.0%}, {v['detail']}")
both = lines(T.shifted(cut(cues, (600, 3.0)), 0, 25 / 24))
v = dense.judge(both.cues, SECONDS, LIMITS, words=words)
check(v["kind"] == "cut" and v["fps"] == "25 → 24 fps" and off(both, v) > .95, f"another speed and another cut at once -> {off(both, v):.0%}, {v['detail']}")
odd = lines(T.shifted(cues, 0, 1.0045))
v = dense.judge(odd.cues, SECONDS, LIMITS, words=words)
check(v["kind"] == "drift" and v["fps"] is None and off(odd, v) > .95, f"a speed nobody knows -> {off(odd, v):.0%}, {v['detail']}")
other = lines(T.talk(SECONDS, 77))
v = dense.judge(other.cues, SECONDS, LIMITS, words=words)
check(v["kind"] == "mismatch" and not v["deep"]["trusted"], f"another film's subtitles don't belong here -> {v['detail']}")
loose = lines([(max(0, a + g), max(0, a + g) + b - a, t) for a, b, t in cues for g in [rnd.uniform(-.95, .95)]])
v = dense.judge(loose.cues, SECONDS, LIMITS, words=words)
was = sum(abs(c.start - a) <= .3 for c, (a, _, _) in zip(loose.cues, cues)) / len(cues)
check(bool(v["deep"].get("each")) and off(loose, v) > .8 > was + .3, f"every line off by its own amount: each one is moved -> {was:.0%} before, {off(loose, v):.0%} after")
scene = [(600 + i * 3, 602 + i * 3, f"A scene nobody filmed number {i}") for i in range(20)]
longer = lines(sorted([c for c in cut(cues, (600, 60.0))] + scene))
v = dense.judge(longer.cues, SECONDS, LIMITS, words=words)
new = dense.apply(longer, v)
shown = [c for c in new.cues if c.text.startswith("A scene") and c.end - c.start > .1]
check(len(new.cues) == len(longer.cues) and not shown and [c.text for c in new.cues] == [c.text for c in longer.cues],
      f"lines of a scene that isn't in the film stay in the file, but aren't shown -> {v['detail']}")
polish = lines([(a + rnd.uniform(-.1, .1), b, "zdanie po polsku " + str(i)) for i, (a, b, _) in enumerate(cues) if i % 7])
v = dense.judge(polish.cues, SECONDS, LIMITS, starts=dense.beginnings(words))
check(v["kind"] == "in_sync", f"a translation, by the rhythm of speech alone -> {v['detail']}")
bent = lines(cut([(c.start, c.end, c.text) for c in polish.cues], (500, 1.8), (1000, -3.0)))
v = dense.judge(bent.cues, SECONDS, LIMITS, starts=dense.beginnings(words))
check(v["kind"] == "cut" and off(bent, v, [(c.start, 0, 0) for c in polish.cues]) > .9, f"...and one made for another cut -> {v['detail']}")
v = dense.judge(other.cues, SECONDS, LIMITS, starts=dense.beginnings(words))
check(v["kind"] == "unclear", f"...but not one of another film -> {v['detail']}")
# another edition, with minutes of scenes the film doesn't have: the end is further off than a line is looked for at first
LONG = 5400
long = [c for c in T.talk(LONG, 21) if c[1] < LONG - 20]
edition, long_words = cut(long, (1500, 40.0), (2600, 180.0), (3700, 160.0)), said(long)
v = dense.judge(lines(edition).cues, LONG, LIMITS, words=long_words)
check(off(lines(edition), v, long) > .95, f"a film with minutes of scenes less: right up to its end -> {off(lines(edition), v, long):.0%}, {v['detail']}")
pl_long = [(a + rnd.uniform(-.1, .1), b, f"zdanie {i}") for i, (a, b, _) in enumerate(edition) if i % 6]
v = dense.judge(lines(pl_long).cues, LONG, LIMITS, starts=[(a, 1.0) for a, _, _ in long], far=True)
home = [(a, b, t) for i, (a, b, t) in enumerate(long) if i % 6]
check(off(lines(pl_long), v, home) > .95, f"...the translation, too: a third of it minutes off isn't good enough -> {off(lines(pl_long), v, home):.0%}, {v['detail']}")
v = dense.judge(lines(pl_long).cues, LONG, LIMITS, starts=[(a, 1.0) for a, _, _ in long if a < 2600] + [(a + 40, 1.0) for a in range(3000, LONG, 4)], far=True)
check(not v["deep"]["trusted"] or off(lines(pl_long), v, home) > .95, f"...and when the rest can't be found, it isn't passed off as corrected -> {v['kind']}")
tail = [(a + (30 if a > LONG - 420 else 0), b + (30 if a > LONG - 420 else 0), t) for a, b, t in long]
v = dense.judge(lines(tail).cues, LONG, LIMITS, words=long_words)
check(v["kind"] == "cut" and off(lines(tail), v, long) > .97, f"only the last minutes are half a minute late: a small share, but not in sync -> {v['detail']}")
check(dense.judge(lines(cues[:20]).cues, SECONDS, LIMITS, words=words) is None, "twenty lines are too few to say anything")

# ------------------------------------------------------------------ the engine
PROBE, sound, pieces = media.probe, [], []
media.probe = lambda p, real=PROBE: {**real(p), "duration": SECONDS} if real(p) else None
take, real_audio = heard._take_sound, media.audio
en_cut, pl_cues = cut(cues, (300, 1.1), (650, -1.4), (900, 2.0), (1200, -1.2)), [(a, b, f"Zdanie numer {i} po polsku") for i, (a, b, _) in enumerate(cues)]


def take_sound(local, n, dest, tracks):
    sound.append(local)
    take(local, n, dest, tracks)


def film(n, en, pl, tracks=(("eng", 1, ""),), speech=cues):
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", tracks)
    T.write(f"{MEDIA}/{n}/F.en.srt", en)
    T.write(f"{MEDIA}/{n}/F.pl.srt", pl)
    movie(n, video)
    sp = T.Speech(*[speech for _ in tracks]).install()

    def audio(path, audio_n=0, start=None, length=None, strict=False):
        pieces.append(start)
        sp.t0, sp.n = start, 0
        return T.np.zeros(int(length * T.SR), dtype=T.np.float32)
    media.audio = audio
    engine.enqueue("check", "radarr", n)
    T.drain()
    return video


def rows(n):
    return {k: (r["status"], db.jload(r["verdict"], {}) or {}, r["detail"]) for k, r in results.rows("radarr", n).items()}


def again():
    engine.see_to_doubtful()
    n = engine.queue_size()
    T.drain()
    return n


heard._take_sound = take_sound
settings.set("auto_fix", True)
film(1, en_cut, cut(pl_cues, (300, 1.1), (650, -1.4), (900, 2.0), (1200, -1.2)))
first = rows(1)
check(first["eng"][0] in engine.DOUBTFUL, f"five parts are too many for the quick check -> {first['eng'][0]}: {first['eng'][2]}")
before = T.sums(f"{MEDIA}/1")
settings.set("listen_whole", False)
check(again() == 0, "switched off: nothing is listened to")
settings.set("listen_whole", True)
check(again() == 1 and len(sound) == 1, "a doubtful file gets one job, and its film is read once")
now = rows(1)
check(now["eng"][0] == now["pol"][0] == "out_of_sync" and dense.sure(now["eng"][1]) and dense.sure(now["pol"][1]), f"both languages have a correction ready -> {now['pol'][2]}")
check(T.sums(f"{MEDIA}/1") == before, "nothing is written until you say so")
check(os.listdir(heard.root()) and all(e.endswith(".json.gz") for e in os.listdir(heard.root())),
      "only what was heard is kept, not the sound")
check(again() == 0, "the same file isn't looked at again")
engine.enqueue("check", "radarr", 1)
T.drain()
check(rows(1)["eng"][1].get("deep") and not engine.deep_wanted(), "a scan leaves the answer as it is")
engine.enqueue("fix_now", "radarr", 1)
T.drain()
now = rows(1)
check(now["eng"][0] == now["pol"][0] == "fixed" and len(sound) == 1, f"“Fix” writes both, without reading the film again -> {now['eng'][0]}, {now['pol'][0]}: {now['pol'][2]}")
got = subs.load(f"{MEDIA}/1/F.en.srt").cues
check(sum(abs(c.start - a) <= .3 for c, (a, _, _) in zip(got, cues)) > .95 * len(cues), "...and the lines are where they are said")
engine.enqueue("check", "radarr", 1)
used = len(pieces)
T.drain()
check(rows(1)["eng"][0] == "fixed" and rows(1)["pol"][0] == "fixed" and len(pieces) == used, "the next scan measures nothing")
for cid in [c["id"] for c in db.q("SELECT id FROM changes WHERE file_id=1 AND status='active' ORDER BY id DESC")]:
    engine.enqueue("restore", cid)
T.drain()
check(T.sums(f"{MEDIA}/1") == before, "undone, both files are byte for byte what they were")

settings.set("autopilot", True)
film(2, en_cut, cut(pl_cues, (500, 1.2), (800, -1.5), (1000, 1.7), (1300, -1.1)))
again()
now = rows(2)
check(now["eng"][0] == now["pol"][0] == "fixed", f"autopilot writes what is certain -> {now['eng'][0]}, {now['pol'][0]}: {now['pol'][2]}")
got = subs.load(f"{MEDIA}/2/F.pl.srt").cues
check(sum(abs(c.start - a) <= .3 for c, (a, _, _) in zip(got, cues)) > .9 * len(cues), "...also a translation cut elsewhere than the English subtitles")
settings.set("dry_run", True)
film(3, en_cut, pl_cues)
before = T.sums(f"{MEDIA}/3")
again()
check(T.sums(f"{MEDIA}/3") == before and rows(3)["eng"][0] == "out_of_sync", f"dry run holds autopilot back, too -> {rows(3)['eng'][2]}")
settings.set("dry_run", False)
settings.set("autopilot", False)
good = rows(3)["pol"]
check(good[0] == "in_sync", f"good subtitles next to bad ones stay good -> {good[0]}")

# ------------------------------------------------------------------ small differences, many at once
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

client = TestClient(main.app)
head = T.login(client)


def doubt(n, lang, gap, status="review"):
    r = results.rows("radarr", n)[lang]
    v = db.jload(r["verdict"], {})
    v.pop("deep", None)
    v.update(kind="unclear", windows=[{"t": i, "status": "ok", "offset": gap, "mode": "text"} for i in range(5)])
    results.put("radarr", n, lang, status=status, detail="In doubt.", verdict=T.json.dumps(v))


settings.set("listen_whole", False)
doubt(3, "eng", .45)
doubt(3, "pol", -.9)
page = client.get("/queue?tab=review").text
check('data-gap="0.45"' in page and 'data-gap="0.9"' in page and "tol-at" in page and 'id="tol-none" hidden' in page, "the list says how far off each one is")
before = T.sums()
r = client.post("/api/tolerance/accept", json={"limit": .6, "tab": "review"}, headers=head)
now = rows(3)
check(r.status_code == 200 and now["eng"][0] == "in_sync" and now["pol"][0] == "review" and T.sums() == before, f"only those within the limit are accepted, no file changes -> {r.json()}, {now['eng'][2]}")
used = len(pieces)
engine.enqueue("check", "radarr", 3)
T.drain()
check(rows(3)["eng"][0] == "in_sync" and "accepted" in rows(3)["eng"][1], "a scan respects that")
for bad in ({"limit": 9, "tab": "review"}, {"limit": "x", "tab": "review"}, {"limit": .5, "tab": "fixed"}, {}):
    check(client.post("/api/tolerance/accept", json=bad, headers=head).status_code == 400, f"nonsense is refused -> {bad}")
r = client.post("/api/tolerance/back", json={}, headers=head)
now = rows(3)
check(now["eng"][0] == "review" and now["eng"][2] == "In doubt." and "accepted" not in now["eng"][1], "taken back, everything is as it was")
settings.set("listen_whole", True)

# ------------------------------------------------------------------ interrupted
again()
film(4, en_cut, pl_cues)
step, stopped = Engine.on_piece, []


def stop_once(self, done, of):
    if done > 600 and not stopped:
        stopped.append(done)
        raise T.engine_mod.OutOfHours()
    return step(self, done, of)


Engine.on_piece = stop_once
reads = len(sound)
engine.see_to_doubtful()
engine.run_job(engine.take({lane: True for lane in engine.LANES}))
check(engine.queue_size() == 1 and rows(4)["eng"][0] in engine.DOUBTFUL, "the working hours end: the job waits")
pieces.clear()
T.drain()
check(len(sound) == reads + 1 and min(pieces) > 500 and rows(4)["eng"][1]["deep"]["trusted"], f"...and goes on from there, without the film -> from second {min(pieces):.0f}")
Engine.on_piece = step


def broken(*a):
    sound.append("broken")
    raise media.CantRead("disk")


film(5, en_cut, pl_cues)
heard._take_sound = broken
reads = len(sound)
again()
check(again() == 0 and len(sound) == reads + 1 and rows(5)["eng"][0] in engine.DOUBTFUL, "a film that can't be read is left alone until tomorrow")
engine.resting.clear()
heard._take_sound = take_sound
engine.see_to_doubtful()
engine.cancel(kind="deep")
engine.see_to_doubtful()
check(engine.queue_size() == 0, "taken off the queue by you, it doesn't come back at once")
engine.resting.clear()
db.x("UPDATE items SET enabled=0 WHERE item_id=5")
check(not engine.deep_wanted(), "titles that aren't monitored are left alone")
db.x("UPDATE items SET enabled=1 WHERE item_id=5")
results.put("radarr", 5, "eng", status="ignored")
results.put("radarr", 5, "pol", status="ignored")
check(not engine.deep_wanted(), "...and so is what you told it to ignore")

# ------------------------------------------------------------------ what 1.2.0a1 left lying about
from app import i18n  # noqa: E402

old = "Every line is off by its own amount, so each one is moved to where it is said. 73% of the lines were heard. Re-timed and confirmed: Tried on lines all over the film."
check("Usłyszane linie: 73%." in i18n.tr(old) and i18n.tr(old).startswith("Każda linia"), f"sentences stay in their order -> {i18n.tr(old)}")
old = "Subtitles were timed for a different cut: 3 parts (+0.6s, +2.3s, +4.1s). 12 lines belong to scenes that aren't in this film: they stay in the file, but aren't shown. Of the lines checked, 76% are in their place after the correction, 32% before it."
check("filmie: 12. Zostają" in i18n.tr(old), f"...these, too -> {i18n.tr(old)}")

film(6, en_cut, pl_cues, tracks=(("und", 1, ""),))
now = rows(6)
check(now["pol"][0] == "review" and not now["pol"][1], f"an untagged track says nothing about the Polish subtitles at first -> {now['pol'][2]}")
again()
check(rows(6)["pol"][0] == "in_sync", f"...but once English words were heard on it, it's the right one -> {rows(6)['pol'][2]}")
used, reads = len(pieces), len(sound)
T.write(f"{MEDIA}/6/F.pl.srt", T.shifted(pl_cues, 2.5))
engine.enqueue("check", "radarr", 6)
T.drain()
now = rows(6)["pol"]
check(now[0] == "out_of_sync" and abs(now[1]["offset"] - 2.5) < .15, f"new subtitles for a film that was listened to: judged by that -> {now[2]}")
check(len(sound) == reads, "...without reading the film as a whole")

film(7, en_cut[:60], [c for c in pl_cues if c[0] < 60], speech=cues[:4])
again()
now = rows(7)
check(now["eng"][0] == now["pol"][0] == "na", f"hardly anything is said: nothing to measure, nothing to review -> {now['eng'][0]}, {now['pol'][0]}: {now['eng'][2]}")
film(8, cues[::14], pl_cues)
again()
check(rows(8)["eng"][0] == "bad", f"a handful of lines in a film full of talk: not real subtitles -> {rows(8)['eng'][2]}")

# ------------------------------------------------------------------ each line on its own, in both languages
settings.set("autopilot", True)
gaps = [rnd.uniform(-.9, .9) for _ in cues]
bent_en = [(max(0, a + g), max(0, a + g) + b - a, t) for (a, b, t), g in zip(cut(cues, (300, 1.1), (900, -1.4)), gaps)]
bent_pl = [(a, b, t) for i, ((a, b, _), (_, _, t)) in enumerate(zip(bent_en, pl_cues)) if i % 5]
film(9, bent_en, bent_pl)
again()
now = rows(9)
where = {t: a for (a, _, _), (_, _, t) in zip(cues, pl_cues)}
fits = lambda n: sum(abs(c.start - where[c.text]) <= .3 for c in subs.load(f"{MEDIA}/{n}/F.pl.srt").cues) / len(bent_pl)      # noqa: E731
check(now["eng"][0] == now["pol"][0] == "fixed" and now["pol"][1]["deep"].get("each") and fits(9) > .8, f"a translation made from loose subtitles follows them line by line -> {fits(9):.0%}, {now['pol'][2]}")
settings.set("autopilot", False)
results.put("radarr", 2, "eng", verdict=T.json.dumps({**rows(2)["eng"][1], "deep": {**rows(2)["eng"][1]["deep"], "way": 1, "key": "1:x:1"}}))
check(not any(at[1] == 2 for at in engine.deep_wanted()), "corrections by an older way are left alone without autopilot")
settings.set("autopilot", True)
check(("radarr", 2) in engine.deep_wanted(), "...with it they are looked at again")
before, reads = T.sums(f"{MEDIA}/2"), len(sound)
again()
check(T.sums(f"{MEDIA}/2") == before and len(sound) == reads and rows(2)["eng"][0] == "fixed" and ("radarr", 2) not in engine.deep_wanted(), "...a good one stays as it is, no film is read, and it's asked only once")
settings.set("autopilot", False)

# ------------------------------------------------------------------ nothing fits: an answer, not an error
errors = lambda: db.q1("SELECT COUNT(*) n FROM activity WHERE title='Internal error'")["n"]      # noqa: E731
film(10, cues, [(a, b, f"Inny film {i}") for i, (a, b, _) in enumerate(T.talk(SECONDS, 55)) if b < SECONDS - 20])
bad = errors()
results.put("radarr", 10, "pol", status="review")
again()
now = rows(10)["pol"]
check(errors() == bad and now[0] == "review" and "All of the film was listened to" in now[2] and ("radarr", 10) not in engine.deep_wanted(), f"Polish subtitles of another film: said so, once -> {now[2]}")

# ------------------------------------------------------------------ a dub without a tag tells nothing about the English subtitles
film(11, cues, pl_cues, tracks=(("und", 1, ""),), speech=[(a, b, f"kompletnie inne słowa tutaj {i}") for i, (a, b, _) in enumerate(cues)])
results.put("radarr", 11, "eng", status="review")
again()
now = rows(11)["eng"]
check(now[0] == "review" and "All of the film" not in now[2] and ("radarr", 11) not in engine.deep_wanted(), f"not called wrong, and no other subtitles are looked for -> {now[0]}: {now[2]}")

# ------------------------------------------------------------------ up to 1.2.0a3 the end of a film could be left minutes off
settings.set("autopilot", True)
kept, dense.LONG, dense.FAR, dense.WAY = (dense.LONG, dense.FAR, dense.WAY, dense.FILM), 1000, 60.0, 2
dense.FILM = 200
film(12, cut(cues, (200, 1.4), (1000, 200.0)), cut(pl_cues, (200, 1.4), (1000, 200.0)))
again()
end = lambda lang: sum(abs(c.start - a) <= .3 for c, (a, _, _) in zip(subs.load(f"{MEDIA}/12/F.{lang}.srt").cues, cues)) / len(cues)      # noqa: E731
was = rows(12)["eng"][0], end("en")
dense.FAR, dense.WAY = kept[1:3]
reads = len(sound)
check(was[0] == "fixed" and was[1] < .8 and ("radarr", 12) in engine.deep_wanted(), f"corrected, but not to its end: looked at again -> {was}, {len(cues)} lines")
again()
check(end("en") > .95 and end("pl") > .95 and len(sound) == reads, f"now it is, without reading the film -> {end('en'):.0%}, {end('pl'):.0%}")
check(again() == 0, "...once")
dense.LONG, dense.FILM = kept[0], kept[3]
settings.set("autopilot", False)

# ------------------------------------------------------------------ Whisper gone astray
calls = []


def astray(samples, model, language):
    calls.append(model)
    n = 2 if model == "base" else 200
    return T.asr.Transcript([T.asr.Word(i * .5, i * .5 + .4, "word") for i in range(n)], [], "en", 1)


got, _ = heard._piece("x", 0.0, 100.0, "en", astray, lambda s: [(0, 90)])
check(calls == ["base", "small"] and len(got) == 200, "hardly a word where people talk all the time: the better model tries again")
T.done()
