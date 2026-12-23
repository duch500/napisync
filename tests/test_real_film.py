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

T.done()
