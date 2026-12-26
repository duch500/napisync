"""Subtitles with two faults at once: they run at another speed and were made for a different cut.

Run:  python -m tests.test_speed_and_cut
"""
import json
import random
import time

import numpy as np

from tests import helpers as T
from tests.helpers import MEDIA, check, engine, movie, settings

from app import results, subs, sync  # noqa: E402

CFG = sync.Config()
PAL = 25 / 23.976


def sub_of(cues):
    return subs.Subtitle("srt", [subs.Cue(a, b, t) for a, b, t in sorted(cues)])


def translated(said, speed=1.0, parts=((None, 0.0),), seed=1, sd=.08, drop=.12):
    """A translation of these lines: some left out, some joined, each a little off; then at another speed and moved part by part.
    parts: [(until this second of the film, by how much)]"""
    rnd, out = random.Random(seed), []
    for i, (a, b, _) in enumerate(said):
        if rnd.random() < drop:
            continue
        by = next(o for until, o in parts if until is None or a < until)
        d = rnd.gauss(0, sd)
        out.append(((a + d) * speed + by, (b + d) * speed + by, f"Polska kwestia numer {i}"))
    return out


def error(v, wrong, right):
    """[how far every line is from its place after this fix, in seconds]"""
    where = {t: a for a, _, t in right}
    return np.array([abs(c.start - where[c.text]) for c in sync.apply_fix(wrong, v).cues])


# ------------------------------------------------------------------ what three real episodes measured, by the sound alone
REAL = {"first": ((436, 24.63), (629, 32.93), (1053, 53.01), (1366, 68.31), (1664, 80.90)),
        "second": ((325, 20.10), (736, 39.66), (1062, 53.59), (1277, 64.60), (1618, 79.33)),
        "third": ((230, 15.83), (850, 44.42), (886, 46.02), (1398, 69.78), (1500, 74.18))}


def by_sound(spots):
    c = sync.Checker(lambda *_a: None, sub_of(T.talk(1800)), "pol", "eng", 1800, CFG, timing_only=True)
    c.measure = lambda t: {"status": "unclear", "t": t, "at": t, "len": 120}
    c.windows = [{"status": "ok", "mode": "timing", "t": t, "at": t - 60, "len": 120, "offset": o} for t, o in spots]
    return c.classify(c.windows, c.tol)


for name, spots in REAL.items():
    v = by_sound(spots)
    check(v["kind"] == "review" and "25 → 23.976 fps" in v["detail"] and "at once" in v["detail"], f"five spots of the {name} one: nothing is guessed, but it says what it looks like -> {v['kind']}: {v['detail']}")
    shown = T.shown(v["detail"])
    check("naraz" in shown and "at once" not in shown, f"...in Polish, too -> {shown}")
rnd, named = random.Random(5), 0
for _ in range(300):
    named += "at once" in by_sound([(t, rnd.uniform(-3, 3)) for t in (230, 520, 850, 1150, 1500)])["detail"]
check(named <= 6, f"spots with no order in them are hardly ever said to look like that -> {named} of 300")

# ------------------------------------------------------------------ compared with another language
for speed in (PAL, 23.976 / 25, 25 / 24, 24 / 23.976, .9979, .9971, 1.0024):
    bad, took = [], 0.0
    for s in range(12):
        said, rnd = T.talk(1800, s + 1), random.Random(s)
        a, b = rnd.uniform(420, 620), rnd.uniform(1000, 1300)
        by = rnd.choice((1.9, -1.9, 4.0))
        parts = ((a, 6.0), (b, 6.0 + by), (None, 6.0 + 2 * by)) if s % 3 else ((b, 1.0), (None, 1.0 + by))
        right, wrong = translated(said, seed=s), sub_of(translated(said, speed, parts, s))
        t0 = time.process_time()
        v = sync.compare(sub_of(said), 0.0, wrong, "pol", 1800, CFG)
        took = max(took, time.process_time() - t0)
        off = error(v, wrong, right) if v["kind"] in sync.FIXABLE else None
        if off is None or np.quantile(off, .97) > .3 or len(v["segments"] or ()) != len(parts) or (off > .5).sum() > 4:
            bad.append((s, v["kind"], v["detail"][:120], None if off is None else (round(float(np.quantile(off, .97)), 2), int((off > .5).sum()))))
    check(not bad, f"speed {speed:.4f} and two or three parts: 12 films put right -> {bad}")
    check(took < 3, f"...quickly: {took:.2f} s at most")
    check(bad or (v["fps"] is not None) == any(abs(speed - r) < 1e-9 for _, r in sync.FPS), f"...and the speed has a name only when it's a known one -> {v['fps']}")

said = T.talk(1800, 3)
v = sync.compare(sub_of(said), 0.4, sub_of(translated(said, PAL, ((700, 2.0), (None, 5.0)))), "pol", 1800, CFG)
check(v["kind"] == "cut" and abs(v["segments"][0]["offset"] - 2.4) < .1, f"the other subtitles are 0.4 s late themselves: that counts -> {v['segments']}")
two = sub_of(translated(said, PAL, ((700, 2.0), (None, 5.0))))
v = sync.compare(sub_of(said), 0.0, two, "pol", 1800, CFG)
check(v["slope"] and v["fps"] == "25 → 23.976 fps" and not sync.auto_ok(v) and not sync.sure({**v, "ref": "eng", "strong": True}),
      "never by itself, nor with many others: only “Fix” at that file")
check(abs(sync.moved_at(v, 100) - (2 + 100 * (PAL - 1))) < .1 and abs(sync.moved_at(v, 1500) - (5 + 1500 * (PAL - 1))) < .15, "how far off they are at a given moment")
check(abs(sync.cut_times(v)[0] - 700) < 8, f"where one part ends, in time of the film -> {sync.cut_times(v)}")
check("speed" in v["detail"] and "2 parts" in v["detail"] and "speed" not in T.shown(v["detail"]) and "2 części" in T.shown(v["detail"]), f"in Polish -> {T.shown(v['detail'])}")
odd = sync.compare(sub_of(said), 0.0, sub_of(translated(said, .9975, ((600, 0.0), (1200, 1.9), (None, 3.8)))), "pol", 1800, CFG)
check("known" not in T.shown(odd["detail"]) and "3 części" in T.shown(odd["detail"]), f"...also at a speed nobody knows -> {T.shown(odd['detail'])}")

x = np.linspace(0, 6000, 40_000)
t0 = time.process_time()
b = sync.even_slope([(x, .002 * x), (x + 9000, .002 * x)])
check(abs(b - .002) < 1e-6 and time.process_time() - t0 < 2, "a file with tens of thousands of lines takes neither time nor memory")

heard = [(241, .05), (660, .07), (928, .07), (1299, 0), (1600, .54), (165, .09), (407, .06), (783, .06), (1081, .04), (1394, .09)]        # a real episode
bent = {"kind": "cut", "offset": None, "slope": .00297, "segments": [{"until": 502.0, "offset": -.9}, {"until": 1277.0, "offset": -2.8}, {"until": None, "offset": -4.8}]}
for spread in (.1, .3, .5):
    w = [{"status": "ok", "t": t, "offset": o, "pairs": [[t, o]] * 9, "spread": spread} for t, o in heard]
    got = sync.words_against(bent, w, lambda gap: -.7 <= gap <= .3)
    check(got and got[0] >= 5, f"words heard in place speak against a correction, also when single lines vary by {spread} s -> {got}")
check(sync.words_against(bent, [{**x, "offset": sync.moved_at(bent, x["t"])} for x in w], lambda gap: -.7 <= gap <= .3) is None, "...and not against one they confirm")

# ------------------------------------------------------------------ what isn't that must not be taken for it
wrong = {}
for s in range(20):
    said, rnd = T.talk(1800, s + 1), random.Random(s)
    other = T.talk(1800, s + 60)
    a, w = rnd.uniform(300, 1100), rnd.uniform(130, 300)
    films = {"good": translated(said, seed=s), "late": translated(said, 1.0, ((None, 3.0),), s), "PAL": translated(said, PAL, ((None, 1.0),), s),
             "cut only": translated(said, 1.0, ((a, 0.0), (None, 4.0)), s),
             "a part off": translated(said, 1.0, ((a, 0.0), (a + w, 4.0), (None, 0.0)), s),
             "another film": translated(other, seed=s), "half another film": [x for x in translated(said, PAL, seed=s) if x[0] < 900] + [x for x in translated(other, seed=s) if x[0] >= 900],
             "very rough": translated(said, seed=s, sd=.6), "one speed, then another": [x for x in translated(said, seed=s) if x[0] < 900] +
             [(p + (p - 900) * .003, q + (p - 900) * .003, t) for p, q, t in translated(said, seed=s) if p >= 900]}
    for name, cues in films.items():
        v = sync.compare(sub_of(said), 0.0, sub_of(cues), "pol", 1800, CFG)
        if v["kind"] == "cut" and v["slope"]:
            wrong.setdefault(name, []).append((s, v["detail"]))
check(not wrong, f"20 films in nine other ways: never said to have both faults -> {wrong}")

# ------------------------------------------------------------------ through the whole program
settings.set("second_language", "eng")
settings.set("dry_run", False)
EN = T.talk(1800, 4)
speech = T.Speech(EN)
speech.install(1800)
THREE = ((560, 6.0), (1160, 7.95), (None, 9.9))


def put(n, pl, en=EN):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=2))
    if en:
        T.write(f"{MEDIA}/{n}/F.en.srt", en)
    T.write(f"{MEDIA}/{n}/F.pl.srt", pl)


def job(n, what, *args):
    engine.enqueue(what, "radarr", n, *args)
    T.drain()
    return results.rows("radarr", n)["pol"]


for n, speed in ((1, PAL), (2, .9975)):
    put(n, translated(EN, speed, THREE))
    before = T.sums(f"{MEDIA}/{n}")
    settings.set("auto_fix", True)
    r = job(n, "check_now")
    v = json.loads(r["verdict"])
    check(r["status"] == "out_of_sync" and v["kind"] == "cut" and v["slope"] and T.sums(f"{MEDIA}/{n}") == before,
          f"speed {speed:.4f}: found, and not touched by the automatic fix -> {r['status']}: {T.shown(r['detail'])}")
    settings.set("auto_fix", False)
    settings.set("dry_run", True)
    r = job(n, "fix_now")
    check(T.sums(f"{MEDIA}/{n}") == before and "Dry run" in r["detail"], f"dry run: worked out, nothing is written -> {T.shown(r['detail'])[-90:]}")
    settings.set("dry_run", False)
    r = job(n, "fix_now")
    right = {t: a for a, _, t in translated(EN)}
    off = np.array([abs(c.start - right[c.text]) for c in subs.load(f"{MEDIA}/{n}/F.pl.srt").cues])
    check(r["status"] == "fixed" and np.quantile(off, .97) < .3 and (off > .5).sum() <= 4, f"“Fix”: right after one click -> {r['status']}, {np.quantile(off, .97):.2f} s, {(off > .5).sum()} lines further off")
    check(len(subs.load(f"{MEDIA}/{n}/F.pl.srt").cues) == len(translated(EN)), "...and not a line is lost")
    r = job(n, "check_now")
    v = sync.compare(sub_of(EN), 0.0, subs.load(f"{MEDIA}/{n}/F.pl.srt"), "pol", 1800, CFG)
    check(r["status"] in ("in_sync", "fixed") and v["kind"] == "in_sync", f"measured again: in sync -> {r['status']}, {v['detail']}")

# ------------------------------------------------------------------ the good ones mustn't be bent to fit the bad ones you approved
put(5, translated(EN))
job(5, "check_now")
last = json.loads(results.rows("radarr", 5)["eng"]["verdict"])["windows"][-1]["at"]
at = lambda t: .55 * (last - 5 < t < last + 35)      # noqa: E731
rough = [(a + at(a), b + at(a), t) for a, b, t in EN]        # heard as good at every spot but one: left to you
put(4, translated(EN, .9971, ((500, .8), (1260, 2.7), (None, 4.6))), en=rough)
job(4, "check_now")
before, r = results.rows("radarr", 4)["eng"], None
check(before["status"] == "review", f"the English ones fit, but for one place -> {before['status']}: {T.shown(before['detail'])}")
results.put("radarr", 4, "pol", status="in_sync", detail=results.JUDGED)        # five short clips may well look fine
job(4, "compare_judged")
r = results.rows("radarr", 4)["eng"]
check(r["status"] == "review" and "Usłyszane słowa" in T.shown(r["detail"]), f"compared with those you approved, they'd have to be moved, but their words were heard in place -> {r['status']}: {T.shown(r['detail'])}")
was = T.sums(f"{MEDIA}/4")
job(4, "fix_now", "eng")
check(T.sums(f"{MEDIA}/4") == was, "...and “Fix” leaves them alone")
results.put("radarr", 4, "pol", status="unchecked", detail="")
results.put("radarr", 4, "eng", status="in_sync", detail=results.JUDGED)
r = job(4, "check_now")
check(r["status"] == "out_of_sync" and "3 części" in T.shown(r["detail"]), f"once the English ones are approved, the Polish ones are found out -> {r['status']}: {T.shown(r['detail'])}")

put(3, translated(EN, PAL, THREE), en=None)
r = job(3, "check_now")
check(r["status"] == "review", f"no subtitles in another language to compare with: left to you -> {r['status']}: {T.shown(r['detail'])}")
T.done()
