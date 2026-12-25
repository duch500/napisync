"""When only a part of a film is off, and other cases in which the few places listened to could mislead.

Run:  python -m tests.test_parts
"""
import json
import random

import numpy as np

from tests import fixtures
from tests import helpers as T
from tests.helpers import MEDIA, check, engine, movie, settings

from app import asr, db, results, subs, sync  # noqa: E402

CFG = sync.Config()


def sub_of(cues, move=lambda t: 0.0):
    return subs.Subtitle("srt", [subs.Cue(a + move(a), b + move(a), t) for a, b, t in cues])


def long_talk(minutes, seed):
    """A dialogue as long as you like, of words that hardly repeat."""
    rnd, t, out = random.Random(seed), 5.0, []
    while t < minutes * 60 - 10:
        text = " ".join(f"{rnd.choice('bcdfgklmnprst')}{rnd.choice('aeiou')}{rnd.choice('lmnrst')}{rnd.choice('aeiou')}{rnd.choice('kmnst')}" for _ in range(rnd.randint(4, 8)))
        d = .5 + len(text) * .055
        out.append((t, t + d, text))
        t += d + rnd.choice((.3, .6, 1, 2, 3, 6))
    return out


def heard(said, minutes):
    """(clip, voice detection, Whisper) for these lines."""
    at = {"t0": 0.0}

    def clip(start, length):
        at["t0"] = start
        return np.zeros(int(length * T.SR), np.float32)

    def vad(samples):
        n = samples.size / T.SR
        return [(max(0, a - at["t0"]), min(n, b - at["t0"])) for a, b, _ in said if b > at["t0"] and a < at["t0"] + n]
    return dict(clip_fn=clip, vad=vad, transcribe=fixtures.fake_whisper(said, at))


# ------------------------------------------------------------------ PAL speed in long films: lines are minutes away
for name, ratio in (("25 → 23.976 fps", 25 / 23.976), ("23.976 → 25 fps", 23.976 / 25), ("25 → 24 fps", 25 / 24)):
    for minutes in (90, 140):
        said = long_talk(minutes, 1)
        kw = heard(said, minutes)
        v = sync.check(kw.pop("clip_fn"), sub_of(said, lambda t: t * (ratio - 1)), "eng", "eng", minutes * 60, CFG, **kw)
        check(v["kind"] == "drift" and v["fps"] == name, f"{minutes} minutes, {name}: recognised by the words -> {v['kind']} {v['fps']}")
said = long_talk(100, 2)
kw = heard(said, 100)
v = sync.check(kw.pop("clip_fn"), sub_of(said, lambda t: t * (25 / 24 - 1)), "pol", "eng", 6000, CFG, **kw)
check(v["kind"] == "drift" and v["fps"] == "25 → 24 fps", f"...and by the rhythm of speech -> {v['kind']} {v['detail'][:100]}")

# ------------------------------------------------------------------ against another language: the whole film is compared
EN = T.talk(1500, 4)
en = sub_of(EN)
PL = [(a, b, f"Polska kwestia numer {i}") for i, (a, b, _) in enumerate(EN)]


def polish(move, seed=1):
    rnd = random.Random(seed)
    return sub_of(PL, lambda t: move(t) + rnd.gauss(0, .08))


calm = [sync.compare(en, 0.0, polish(lambda t, by=by: by, s), "pol", 1500, CFG)["kind"] for s in range(20) for by in (0.0, 2.0)]
check(calm == ["in_sync", "offset"] * 20, "good or evenly late ones: no false alarm in 40 films")
missed = []
for s in range(30):
    rnd = random.Random(s)
    wide, by = rnd.choice((.08, .1, .15)), rnd.choice((1.5, 4.0, -3.0))
    start = rnd.uniform(0, 1 - wide) * 1500
    v = sync.compare(en, 0.0, polish(lambda t: by * (start < t < start + wide * 1500), s), "pol", 1500, CFG)
    if v["kind"] == "in_sync":
        missed.append((round(start), wide, by))
check(len(missed) <= 1, f"a part of 2 to 4 minutes that is off, anywhere, also at the very beginning or end -> missed {missed}")
v = sync.compare(en, 0.0, polish(lambda t: 0.0 if t < 200 else .9), "pol", 1500, CFG)
check(v["kind"] in ("cut", "review"), f"the first three minutes good, the rest late: not one shift for all -> {v['kind']} {v['detail'][:90]}")
late = polish(lambda t: 4.0 * (700 < t < 820))
ear = [{"status": "ok", "mode": "timing", "t": 760, "at": 700, "len": 120, "offset": 4.1}]
few = sub_of([c for c in PL if not 640 < c[0] < 880] + [(a, b, t) for a, b, t in PL[::9] if 640 < a < 880])
check(sync.compare(en, 0.0, few, "pol", 1500, CFG)["kind"] == "in_sync" and sync.compare(en, 0.0, few, "pol", 1500, CFG, ear)["kind"] == "review",
      "the audio heard a part that is off, and the lines there don't say otherwise: left to you")
check(sync.compare(en, 0.0, polish(lambda t: 0.0), "pol", 1500, CFG, ear)["kind"] == "in_sync", "...when they do say otherwise, the rough measurement was wrong")
check(sync.same_times(en, sub_of(PL)) and not sync.same_times(en, sub_of(PL, lambda t: 5.0 * (700 < t < 830))) and
      sync.same_times(en, sub_of(PL[:200] + PL[203:])), "“the same times” isn't said when a whole part differs, a few single lines don't matter")

# through the whole program
settings.set("second_language", "eng")
settings.set("dry_run", False)
speech = T.Speech(EN)
speech.install(1500)
for n, (move, want) in enumerate(((lambda t: 0.0, "in_sync"), (lambda t: 5.0 * (700 < t < 830), "review"), (lambda t: 5.0 * (t > 1385), "review")), 1):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=12))
    T.write(f"{MEDIA}/{n}/F.en.srt", EN)
    T.write(f"{MEDIA}/{n}/F.pl.srt", [(a + move(a), b + move(a), t) for a, b, t in PL])
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    r = results.rows("radarr", n)
    check(r["pol"]["status"] == want and r["eng"]["status"] == "in_sync", f"Polish with {'nothing' if want == 'in_sync' else 'a part'} off -> {r['pol']['status']}: {T.shown(r['pol']['detail'])[:170]}")
    check(want == "in_sync" or "Około" in T.shown(r["pol"]["detail"]), "...and the page says where")

check("tych napisów" in T.shown(results.rows("radarr", 2)["pol"]["detail"]), "...and whose part it is: the sound was asked once more")
for n, part in ((4, lambda t: 560 < t < 680), (5, lambda t: t > 1385)):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=12))
    T.write(f"{MEDIA}/{n}/F.en.srt", [(a + 4 * part(a), b + 4 * part(a), t) for a, b, t in EN])
    T.write(f"{MEDIA}/{n}/F.pl.srt", PL)
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    r = results.rows("radarr", n)
    check(r["pol"]["status"] == "in_sync" and r["eng"]["status"] == "review" and "te napisy są przesunięte o +" in T.shown(r["eng"]["detail"]), f"the English ones have a part that is off: they are named, not the Polish -> {r['pol']['status']}, {r['eng']['status']}: {T.shown(r['eng']['detail'])}")
from app import clips  # noqa: E402
around = json.loads(results.rows("radarr", 4)["eng"]["verdict"])["around"]
engine.enqueue("clips", "radarr", 4)
T.drain()
m = clips.meta("radarr", 4)
check(m and any(t < around < t + clips.LENGTH for t in m["times"]), f"one of the clips shows that place -> {around:.0f} in {m and m['times']}")
results.put("radarr", 5, "pol", status="in_sync", detail=results.JUDGED)
results.put("radarr", 5, "eng", status="review")
engine.enqueue("check_now", "radarr", 5)
T.drain()
check(results.rows("radarr", 5)["pol"]["detail"] == results.JUDGED and results.rows("radarr", 5)["eng"]["status"] == "review", "what you rated yourself stays")


def film(n, en_off, pl, noise=False, then=()):
    """English moved by en_off(t) and these Polish lines, through the whole program: both results after every step."""
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=12))
    T.write(f"{MEDIA}/{n}/F.en.srt", [(max(0, a + en_off(a)), max(.5, b + en_off(a)), t) for a, b, t in EN])
    T.write(f"{MEDIA}/{n}/F.pl.srt", sorted((max(0, a), max(.5, b), t) for a, b, t in pl))
    asr.backend.vad = (lambda s: [(0., s.size / T.SR)]) if noise else speech.vad       # music everywhere: the rhythm tells nothing
    out = []
    for job in ("check_now", *then):
        engine.enqueue(job, "radarr", n)
        T.drain()
        out.append(results.rows("radarr", n))
    asr.backend.vad = speech.vad
    return out


def rough(seed, move=0.0):
    r = random.Random(seed)
    return [(a + move + d, b + move + d, t) for a, b, t in PL if r.random() > .08 for d in [r.gauss(0, .1)]]


for n, (seed, at, w, by, noise) in enumerate(((79, 841, 89, 30, True), (2027, 113, 81, -8, False), (2138, 436, 106, 45, True)), 20):
    r = film(n, lambda t: by * (at < t < at + w), rough(seed), noise)[0]        # noqa: B023
    check(r["eng"]["status"] == "review" and r["pol"]["status"] != "out_of_sync", f"English with {w} s off by {by}: it stays with you, later comparisons don't make it green -> {r['eng']['status']}, {r['pol']['status']}")
r = film(26, lambda t: 30 * (1046 < t < 1231), rough(5))[0]
check("in_sync" != r["eng"]["status"] and r["pol"]["status"] == "in_sync", f"three minutes that only one spot of the comparison falls on: seen, too -> {r['eng']['status']}, {r['pol']['status']}")
r = film(23, lambda t: 4 * (741 < t < 911), rough(48))[0]
check(r["pol"]["status"] == "in_sync" and r["eng"]["status"] == "review", f"good Polish isn't offered a cut because of a part of the English -> {r['pol']['status']} {T.shown(r['pol']['detail'])}; {r['eng']['status']}")
a, b = film(24, lambda t: 4 * (560 < t < 680), [(a + 1.5, b + 1.5, t) for a, b, t in PL], True, ["fix_now"])
check(a["pol"]["status"] == "out_of_sync" and b["pol"]["status"] == "fixed", f"Fix works after the language it was compared with was named -> {a['pol']['status']}, {b['pol']['status']} {T.shown(b['pol']['detail'])}")
check(b["eng"]["status"] == "review", "...and that one still waits for you")
seen = db.q1("SELECT COUNT(*) AS n FROM activity WHERE file_id=24 AND kind='review'")["n"]
check(seen >= 1, f"...which is announced -> {seen}")
a, b = film(25, lambda t: 1.5 + 4 * (560 < t < 680), PL, False, ["fix_now"])
check("1,51" in T.shown(a["eng"]["detail"]) and "Około" in T.shown(a["eng"]["detail"]), f"late as a whole and a part that is off: both are said -> {T.shown(a['eng']['detail'])}")
check("1,51" not in T.shown(b["eng"]["detail"]) and "Około" in T.shown(b["eng"]["detail"]), f"...once it's re-timed, only the part is left -> {T.shown(b['eng']['detail'])}")

# two parts of the English are off, the Polish are good; and both have one
off = lambda t: -3 * (531 < t < 742) + 2 * (1264 < t < 1395)        # noqa: E731
a, b = film(27, off, rough(10), True, ["fix_now"])
now = subs.parse(open(f"{MEDIA}/27/F.pl.srt", encoding="utf-8").read())
check(a["pol"]["status"] != "out_of_sync" and b["pol"]["status"] != "fixed" and all(abs(c.start - x[0]) < .02 for c, x in zip(now.cues, rough(10))),
      f"two parts of the English are off: good Polish aren't “corrected” by them -> {a['pol']['status']}, {b['pol']['status']}, {b['eng']['status']}")
r = film(28, lambda t: 4 * (554 < t < 708), sorted((a + 3 * (902 < a < 1062), b + 3 * (902 < a < 1062), t) for a, b, t in rough(15)), True)[0]
check(r["pol"]["status"] in ("review", "out_of_sync"), f"each has a part of its own that is off: neither is green because of the other -> {r['pol']['status']} {T.shown(r['pol']['detail'])[:170]}; {r['eng']['status']}")

# the end comes from another film
other = [(a, b, f"Inna kwestia {t}") for a, b, t in T.talk(1500, 77)]
for share in (.8, .6):
    r = film(29, lambda t: 0.0, [x for x in rough(3) if x[0] < 1500 * share] + [x for x in other if x[0] >= 1500 * share], True)[0]
    check(r["pol"]["status"] == "review" and r["eng"]["status"] == "in_sync", f"the last {1 - share:.0%} of the Polish belong to another film -> {r['pol']['status']} {T.shown(r['pol']['detail'])[:170]}")
    for minutes in (45, 100):
        said, strange = long_talk(minutes, 3), long_talk(minutes, 33)
        kw = heard(said, minutes)
        lines = [x for x in said if x[0] < minutes * 60 * share] + [x for x in strange if x[0] >= minutes * 60 * share]
        v = sync.check(kw.pop("clip_fn"), sub_of(lines), "eng", "eng", minutes * 60, CFG, **kw)
        check(v["kind"] != "in_sync" or share == .8, f"...by the words, {minutes} minutes -> {v['kind']} {v['detail'][:120]}")

loud = 0        # loose translations: many lines missing or added, starts that wander
for s in range(40):
    r = random.Random(s)
    ref = T.talk(1500, s + 1)
    lines = [(a + d, b + d, t) for a, b, t in ref if r.random() > .4 for d in [r.gauss(.1, .3)]] + [(x, x + 1.5, "(noise) here") for _, b, _ in ref if r.random() < .3 for x in [b + r.uniform(.1, 6)]]
    loud += "part" in sync.compare(sub_of(ref), 0.0, sub_of(sorted(lines)), "pol", 1500, CFG)
check(not loud, f"loose translations of the right film aren't taken for another film's -> {loud} of 40")

# a scene in a foreign language: Whisper hears other words, and the English file may leave its lines out (they're in the picture)
for minutes, seed in ((25, 1), (25, 4), (45, 2)):
    said, strange = long_talk(minutes, seed), long_talk(minutes, seed + 700)
    scene = lambda x: 400 < x[0] < 820        # noqa: E731
    kw = heard([(a, b, s[2] if scene((a,)) else t) for (a, b, t), s in zip(said, strange + strange)], minutes)
    v = sync.check(kw.pop("clip_fn"), sub_of(said), "eng", "eng", minutes * 60, CFG, **kw)
    check(v["kind"] == "in_sync", f"{minutes} minutes, a long scene in a foreign language, its times are right -> {v['kind']} {v['detail'][:120]}")
    r = random.Random(seed)
    lines = [(a + d, b + d, t) for a, b, t in said if r.random() > .08 for d in [r.gauss(0, .1)]]
    v = sync.compare(sub_of([c for c in said if not scene(c)]), 0.0, sub_of(lines), "pol", minutes * 60, CFG)
    check(v["kind"] == "in_sync", f"...the English file leaves it out: no reason to doubt the Polish -> {v['kind']} {v['detail'][:120]}")

# an unmonitored title is only reported on
seen = db.q1("SELECT COUNT(*) AS n FROM activity WHERE kind='review'")["n"]
db.x("UPDATE items SET enabled=0 WHERE item_id=25")
engine.enqueue("check_once", "radarr", 25)
T.drain()
check(db.q1("SELECT COUNT(*) AS n FROM activity WHERE kind='review'")["n"] == seen, "an unmonitored film: a part that is off is only shown on its page")

# ------------------------------------------------------------------ another film's subtitles, and a rough measurement far away
for minutes in (100, 160):
    said, other = long_talk(minutes, 3), long_talk(minutes, 33)
    common = ["what are you talking about", "i do not know what you mean", "come on we have to go now"]
    mix = lambda cues, s: [(a, b, common[i % 3] if random.Random(s * i).random() < .05 else t) for i, (a, b, t) in enumerate(cues)]     # noqa: E731
    kw = heard(mix(said, 5), minutes)
    v = sync.check(kw.pop("clip_fn"), sub_of(mix(other, 7)), "eng", "eng", minutes * 60, CFG, **kw)
    check(v["kind"] == "mismatch", f"{minutes} minutes, subtitles of another film: said to be so -> {v['kind']} {v['detail'][:80]}")
far = [{"status": "ok", "mode": "timing", "t": 760, "at": 700, "len": 120, "offset": -95.0}]
check(sync.compare(en, 0.0, few, "pol", 1500, CFG, far)["kind"] == "in_sync", "the rhythm matched with a scene far away is no reason to doubt")
pal = polish(lambda t: 0.0)
for x in pal.cues:
    x.start, x.end = x.start * 25 / 24, x.end * 25 / 24
v = sync.compare(en, 0.0, pal, "pol", 1500, CFG)
check(v["kind"] == "drift" and not v.get("unseen") and sync.sure({**v, "ref": "eng", "strong": True}), f"PAL speed against the English: certain -> {v['kind']} {v['detail'][:80]}")
v = sync.compare(en, 0.0, sub_of([c for c in PL if not 500 < c[0] < 800] + [(a, b, t) for a, b, t in [(500 + i * 11.3, 502 + i * 11.3, "x y z") for i in range(26)]], lambda t: 1.5), "pol", 1500, CFG)
check(v["kind"] != "offset" or not sync.sure({**v, "ref": "eng", "strong": True}), f"five minutes that nothing speaks for: not among the certain ones -> {v['kind']}, {v.get('unseen')}")


# ------------------------------------------------------------------ by the words: a spot that says it plainly isn't outvoted
def spot(t, off, n=6, spread=.1):
    return {"status": "ok", "mode": "text", "t": t, "at": t - 15, "len": 30, "offset": off, "n": n, "spread": spread,
            "pairs": [[t + 4 * i, off + spread * (-1) ** i] for i in range(n)]}


def read(offsets, film=1300, **last):
    w = [spot(100 + i * (film - 200) / (len(offsets) - 1), o) for i, o in enumerate(offsets)]
    w[-2] |= last
    c = sync.Checker(lambda *_a: None, sub_of(T.talk(film)), "eng", "eng", film, CFG)
    c.measure = lambda t: {"status": "unclear", "t": t, "at": t, "len": 30}
    c.windows = w
    return c.classify_lines(w, c.tol)


v = read([0, .05, 0, -.1, 0, .1, 0, 0, .91, .05])
check(v["kind"] == "review" and "+0.91s" in v["detail"], f"nine good spots and one plainly late: left to you -> {v['kind']} {v['detail']}")
check(read([0, .05, 0, -.1, 0, .1, 0, 0, .1, .05])["kind"] == "in_sync", "ten good ones are in sync")
check(read([1, 1.05, 1, .9, 1, 1.1, 1, 1, .05, 1.05])["kind"] != "offset", "a shift that would push a good part out isn't offered")
wrong = {}
for s in range(40):
    rnd = random.Random(s)
    k = read([1 + rnd.gauss(0, .12) for _ in range(10)], 330)["kind"]
    wrong[k] = wrong.get(k, 0) + 1
check(wrong.get("offset", 0) >= 38, f"five and a half minutes, 1 s late: said to be so -> {wrong}")

# ------------------------------------------------------------------ one step isn't a slow drift
step = [(318, .709), (457, .74), (681, -.21), (895, -.02), (970, .10)]        # a real episode
true = [(t, t * (24 / 23.976 - 1) + e) for t, e in zip((200, 420, 640, 860, 1080), (.05, -.08, .02, .09, -.04))]
for spots, want in ((step, {"review", "cut"}), (true, {"drift"})):
    c = sync.Checker(lambda *_a: None, en, "pol", "eng", 1240, CFG, timing_only=True)
    c.measure = lambda t: {"status": "unclear", "t": t, "at": t, "len": 120}
    c.windows = [{"status": "ok", "mode": "timing", "t": t, "at": t - 60, "len": 120, "offset": o} for t, o in spots]
    v = c.classify(c.windows, c.tol)
    check(v["kind"] in want, f"by the rhythm: {[o for _, o in spots]} -> {v['kind']} {v['detail'][:90]}")

# ------------------------------------------------------------------ before a fix is approved, the beginning and the end are heard, too
said = T.talk(1500, 6)
for good_part in (lambda t: False, lambda t: t < 110, lambda t: t > 1400):
    was = sub_of(said, lambda t: 0.0 if good_part(t) else 1.5)
    new = was.copy().retime(lambda a, b: (a - 1.5, b - 1.5))
    kw = heard(said, 25)
    v = sync.verify(kw.pop("clip_fn"), new, "eng", "eng", 1500, CFG, before=was, **kw)
    even = not any(good_part(t) for t in (50, 1450))
    check((v["kind"] == "in_sync") == even, f"a shift of 1.5 s {'for the whole film is approved' if even else 'that would push the beginning or the end out is refused'} -> {v['kind']} {v['detail'][:80]}")
T.done()
