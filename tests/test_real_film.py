"""A real film whose Polish subtitles the audio alone can't judge: compared with its English ones instead.

tests/data/film_pl_en.json has numbers only, made by app/timings.py: when somebody speaks, when each line starts and ends and
how many characters it has. No words, no sound.

Run:  python -m tests.test_real_film
"""
import json
import os

import numpy as np

from tests import helpers as T
from tests.helpers import check

from app import asr, subs, sync

with open(os.path.join(os.path.dirname(__file__), "data", "film_pl_en.json"), encoding="utf-8") as f:
    FILM = json.load(f)
CFG = sync.Config()


def subtitle(cues, by=0.0, ratio=1.0):
    """Lines of the right length at the right times; the words don't matter here."""
    return subs.Subtitle("srt", [subs.Cue(a * ratio + by, b * ratio + by, ("abcd " * (n // 5 + 1))[:n].strip()) for a, b, n in cues])


def by_speech(sub):
    """The same measurement as on the server: when somebody speaks against when a line is on screen."""
    at = [0.0]

    def clip(t0, length):
        at[0] = t0
        return np.zeros(int(length * asr.SR), dtype=np.float32)

    def vad(samples):
        n = samples.size / asr.SR
        return [(max(0.0, a - at[0]), min(n, b - at[0])) for a, b in FILM["speech"] if b > at[0] and a < at[0] + n]
    return sync.Checker(clip, sub, "pol", "eng", FILM["duration"], CFG, transcribe=1, vad=vad, timing_only=True).run()


en, gap = subtitle(FILM["eng"]), float(np.median([o for _, o in FILM["eng_spots"]]))


def by_lines(sub):
    return sync.compare(en, gap, sub, "pol", FILM["duration"], CFG)


def spots(v):
    return [(w["t"], w["offset"]) for w in v["windows"] if w["status"] == "ok"]


good = subtitle(FILM["pol"])
v = by_speech(good)
check(v["kind"] in ("review", "in_sync"), f"the audio alone never calls good subtitles bad -> {v['kind']}: {v['detail']}")
v = by_lines(good)
check(v["kind"] == "in_sync", f"compared with the English ones: in sync -> {v['detail']}")
was, now = ([o for _, o in x] for x in (FILM["pol_spots"], spots(v)))      # the places differ: 0.4.x listened later (B39)
check(len(now) == len(was) and all(abs(f(now) - f(was)) < 0.1 for f in (min, np.median, max)),
      f"the same picture as on the server: number of places, middle and both ends -> {spots(v)}")

usual = float(np.median([o for _, o in spots(v)]))
for by in (1.5, -2.0, 12.0):
    bad = subtitle(FILM["pol"], by)
    v = by_lines(bad)
    check(v["kind"] == "offset" and abs(v["offset"] - by - usual) < 0.2, f"moved by {by:+}s -> {v['kind']}: {v['detail']}")
    check(by_lines(sync.apply_fix(bad, v))["kind"] == "in_sync", "...and in sync once fixed")
for name, ratio in sync.FPS:
    bad = subtitle(FILM["pol"], 0.0, ratio)
    v = by_lines(bad)
    found = v["kind"] == "drift" and v["fps"] == name and by_lines(sync.apply_fix(bad, v))["kind"] == "in_sync"
    check(found, f"{name}: found and fixed (B27: translated lines start up to 0.6 s apart by nature) -> {v['kind']}: {v['detail']}")
odd = by_lines(subtitle(FILM["pol"], 0.0, 1.02))
check(odd["kind"] != "drift" or not odd["fps"], f"a ratio that is no framerate mix-up isn't called one -> {odd['kind']}: {odd['detail']}")

alien = [subs.Cue(a, b, t) for a, b, t in T.talk(FILM["duration"], 5)]
check(by_lines(subs.Subtitle("srt", alien))["kind"] in ("review", "mismatch"), "subtitles of another film are never in sync")
back = [[FILM["duration"] - b, FILM["duration"] - a, n] for a, b, n in reversed(FILM["pol"])]
v = by_lines(subtitle(back))
check(v["kind"] in ("review", "mismatch"), f"...nor the same lines in the opposite order -> {v['kind']}")


# ------------------------------------------------------------------ B39: where it listens. A film with little talking (603 s of speech
# in 101 minutes); a person found both subtitles in sync, 0.4.x found no place to measure the Polish one and three for the English one
with open(os.path.join(os.path.dirname(__file__), "data", "quiet_film.json"), encoding="utf-8") as f:
    QUIET = json.load(f)
FILM.update(duration=QUIET["duration"], speech=QUIET["speech"])


def words(n, i):
    return " ".join(f"{'bcdfghjklmnprstwz'[(i * 7 + k) % 17]}{'aeiou'[(i + k * 3) % 5]}{i * 31 % 97}{k}" for k in range(max(1, n // 6)))


lines = [(a, b, words(n, i)) for i, (a, b, n) in enumerate(QUIET["eng"])]
said = [x for x in lines if sum(max(0, min(x[1], b) - max(x[0], a)) for a, b in QUIET["speech"]) > .4 * (x[1] - x[0])]


def by_words(by):
    at = {"t0": 0.0}

    def clip(t0, length):
        at["t0"] = t0
        return np.zeros(int(length * asr.SR), dtype=np.float32)

    def vad(samples):
        n = samples.size / asr.SR
        return [(max(0.0, a - at["t0"]), min(n, b - at["t0"])) for a, b in QUIET["speech"] if b > at["t0"] and a < at["t0"] + n]
    s = subs.Subtitle("srt", [subs.Cue(a + by, b + by, t) for a, b, t in lines])
    return s, sync.Checker(clip, s, "eng", "eng", QUIET["duration"], CFG, transcribe=T.fixtures.fake_whisper(said, at), vad=vad).run()


eng, v = by_words(0)
check(v["kind"] == "in_sync" and len(spots(v)) >= 4, f"English: enough places -> {v['detail']} ({len(v['windows'])} tried)")
check(by_words(2.0)[1]["kind"] == "offset", "...and 2 s late is still found")
v = sync.compare(eng, 0.0, subtitle(QUIET["pol"]), "pol", QUIET["duration"], CFG)
check(v["kind"] == "in_sync", f"Polish compared with it: in sync, as the person said -> {v['detail']}")
v = by_speech(subtitle(QUIET["pol"]))
sought = [w for w in v["windows"] if w.get("sought")]
check(sought and any(w["status"] == "ok" for w in sought), "when the even spots give too little, it goes where most of the talking is")
check(all(abs(w["offset"]) < .7 for w in v["windows"] if w["status"] == "ok") and v["kind"] in ("review", "in_sync"), f"...and what it finds there is right -> {spots(v)}")


class OneScene(sync.Checker):
    """Every place between 800 and 3000 s fits, no other does."""
    def measure(self, t0):
        w = {"t": t0, "at": t0, "len": self.span}
        return {**w, "status": "ok", "offset": 0.0} if 800 <= t0 <= 3000 else {**w, "status": "unclear"}


talk = subs.Subtitle("srt", [subs.Cue(t, t + 2, "a line of dialogue") for t in range(100, 7100, 20)]
                     + [subs.Cue(t, t + 2, "a line of dialogue") for t in range(801, 3100, 5)])
v = OneScene(None, talk, "pol", "eng", 7200.0, CFG, transcribe=None, vad=None, timing_only=True).run()
check(len(spots(v)) >= CFG.min_clips and any(w.get("sought") for w in v["windows"]) and v["kind"] == "review",
      f"places from one part of the film say nothing about the rest -> {v['kind']}: {v['detail']}")
wrong = [by_speech(subtitle(QUIET["pol"], 40.0 * k))["kind"] for k in (3, 5, 8)]
check("in_sync" not in wrong, f"subtitles moved by minutes are never in sync -> {wrong}")

T.done()
