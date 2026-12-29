"""How early or late still counts as in sync (B8), and what a fix has to achieve (B20).

Run:  python -m tests.test_limits
"""
from tests import helpers as T
from tests.helpers import check, fixtures

import numpy as np

from app import i18n, subs, sync

SAID = T.talk(1500)
CFG = sync.Config()


class Ear:
    """Simulated audio of SAID. exact=False: another language, so only the rhythm of speech can be compared."""

    def __init__(self, text=True):
        self.at, self.clips = {}, 0
        self.lang = "eng" if text else "jpn"
        self.kw = {"transcribe": fixtures.fake_whisper(SAID, self.at), "vad": self.vad}

    def clip(self, start, length):
        self.at["t0"] = start
        self.clips += 1
        return np.zeros(int(length * T.SR), dtype=np.float32)

    def vad(self, samples):
        t0, n = self.at["t0"], samples.size / T.SR
        return [(max(0, a - t0), min(n, b - t0)) for a, b, _ in SAID if b > t0 and a < t0 + n]

    def check(self, cues):
        return sync.check(self.clip, subs.parse(fixtures.srt(cues)), "eng", self.lang, 1500, CFG, **self.kw)

    def verify(self, fixed, before):
        return sync.verify(self.clip, subs.parse(fixtures.srt(fixed)), "eng", self.lang, 1500, CFG,
                           before=subs.parse(fixtures.srt(before)), **self.kw)


def judge(offsets, tolerance=None, timing=True):
    c = sync.Checker(None, subs.Subtitle("srt", []), "pol", "eng", 3000, CFG, transcribe=1, vad=1, timing_only=timing,
                     tolerance=tolerance)
    c.windows = [{"t": 300.0 + 500 * i, "offset": o, "status": "ok", "mode": "timing"} for i, o in enumerate(offsets)]
    return c.classify(c.windows, c.tol)


# ------------------------------------------------------------------ the limits, the same whatever was compared
for text in (True, False):
    how = "words" if text else "rhythm"
    for by, want in ((0.4, "offset"), (0.15, "in_sync"), (-0.5, "in_sync"), (-0.95, "offset")):
        v = Ear(text).check(T.shifted(SAID, by))
        check(v["kind"] == want, f"{how}: {by:+.2f}s is {want} -> {v['kind']}: {v['detail']}")
check(v["accept"] == [0.7, 0.3], "the result says which limits were used")

film_a = judge([-0.32, -0.18, -0.46, -0.62, -0.47], timing=False)
check(film_a["kind"] == "in_sync", f"Film A, English, measured on the real file: fine -> {film_a['detail']}")
series_a = judge([-0.17, -0.14, -0.19, -0.23, -0.59], timing=False)
check(series_a["kind"] == "in_sync", f"Series A S01E02, English, measured on the real file: fine -> {series_a['detail']}")


def jumps(offsets, heard=lambda t: None, text=True, at=None):
    """classify() for spots 500 s apart (or at these seconds); heard(t): the gap measured when the place of a jump is looked for, or None."""
    c = sync.Checker(None, subs.Subtitle("srt", []), "eng", "eng", 3000, CFG, transcribe=1, vad=1, timing_only=not text)
    c.measure = lambda t: {"t": t, "status": "nospeech"} if heard(t) is None else {"t": t, "status": "ok", "offset": heard(t)}
    c.locate_cut = lambda sg, cues: (sg["from"] + sg["to"]) / 2
    c.windows = [{"t": at[i] if at else 300.0 + 500 * i, "offset": o, "status": "ok", "mode": "text"} for i, o in enumerate(offsets)]
    return c.classify(list(c.windows), c.tol)


# B37: film B, English, measured on the real file. The subtitle fits (judged by ear), but it was called 3 parts
wick = jumps([-0.01, 0.43, 0.02])
check(wick["kind"] == "review" and "+0.43" in wick["detail"], f"one spot that disagrees is no other cut -> {wick['kind']}: {wick['detail']}")
v = jumps([0.0, 0.0, 0.0, 0.0, 45.0])
check(v["kind"] == "review", f"...however far off it is, when nothing around it says the same -> {v['kind']}: {v['detail']}")
v = jumps([2.0, 2.0, 2.0, 2.0, 47.0])
check(v["kind"] == "review", f"...also when the rest is late -> {v['kind']}: {v['detail']}")
v = jumps([0.0, 0.0, 0.0, 0.0, 45.0], lambda t: 45.0 if t > 2000 else 0.0)
check(v["kind"] == "cut" and len(v["segments"]) == 2, f"a jump heard at a second spot is one -> {v['detail']}")
v = jumps([0.0, 0.0, 45.0, 45.0])
check(v["kind"] == "cut", f"two spots on each side are enough -> {v['detail']}")
# B41: film C, English, measured on the real file. The subtitle fits (judged by ear), but it was called 2 parts
near = {2617: 0.37, 2336: 0.26, 2471: 0.21, 2548: 0.23}
bee = jumps([0.10, -0.17, 0.33, 0.48, 0.20], lambda t: near[min(near, key=lambda s: abs(s - t))], at=[782, 2020, 3191, 4441, 5568])
check(bee["kind"] == "review" and "-0.17" in bee["detail"] and "+0.48" in bee["detail"] and "one spot" not in bee["detail"],
      f"B41: a step of 0.4s is no other cut -> {bee['kind']}: {bee['detail']}")
check(i18n.tr(bee["detail"]).startswith("Różnice wahają się od −0,17 s do +0,48 s"), f"...said in Polish -> {i18n.tr(bee['detail'])}")
v = jumps([0.0, 0.0, 45.0, 45.4, 45.0])
check(v["kind"] == "cut" and len(v["segments"]) == 2, f"B41: a real jump isn't lost because one spot after it is 0.4s off -> {v['kind']}: {v['detail']}")
v = jumps([0.0, 0.55, 0.0, -0.5, 0.0])
check(v["kind"] == "unclear", f"spread too widely to be noise: still no pattern -> {v['kind']}: {v['detail']}")
# B42: a small drift that no framerate mix-up explains is no more certain than a small step
for text in (True, False):
    for os_ in ([0.0, 0.0, 0.5, 0.5], [-0.1, 0.1, 0.25, 0.45], [2.0, 2.0, 2.55, 2.55]):
        v = judge(os_, timing=not text)
        check(v["kind"] == "review", f"B42: {'words' if text else 'rhythm'}, {os_}: nothing to stretch -> {v['kind']}: {v['detail']}")
v = judge([0.0, 0.7, 1.4, 2.1, 2.8])
check(v["kind"] == "drift" and not v["fps"] and not sync.auto_ok(v), f"a large one can still be fixed, by your click -> {v['kind']}: {v['detail']}")
v = judge([500 * i * (24 / 23.976 - 1) + 0.3 for i in range(5)])
check(v["kind"] == "drift" and v["fps"], f"a known framerate mix-up is one -> {v['detail']}")
v = judge([0.05, 0.0, 0.42, 0.02, 0.04])
check(v["kind"] == "review", f"one spot off: nobody knows, and nothing is moved -> {v['kind']}: {v['detail']}")
check(judge([0.6, 0.65, 0.6, 0.62])["kind"] == "offset" and judge([0.6, 0.65, 0.6, 0.62], tolerance=0.75)["kind"] == "in_sync",
      "a dub that is allowed more slack still gets it")

# ------------------------------------------------------------------ after a fix
for text in (True, False):
    how, e = "words" if text else "rhythm", Ear(text)
    late = T.shifted(SAID, 1.0)
    check(e.verify(SAID, late)["kind"] == "in_sync", f"{how}: a good fix passes")
    v = e.verify(late, late)
    check(v["kind"] != "in_sync", f"{how}: a fix that did nothing doesn't -> {v['detail']}")
    for left in (0.33, 0.4):
        v = e.verify(T.shifted(SAID, left), late)
        check(v["kind"] != "in_sync", f"{how}: {left}s late after the fix isn't good enough -> {v['detail']}")
    v = e.verify(T.shifted(SAID, -0.6), late)
    check(v["kind"] != "in_sync", f"{how}: within the limits, but hardly better than before -> {v['detail']}")
e = Ear()
e.verify(SAID, late)
once = e.clips
e.verify(SAID, SAID)
check(once <= 12, f"the old subtitle is measured on what was already heard -> {once} clips")
half = [(a + 45 * (a > 720), b + 45 * (a > 720), t) for a, b, t in SAID]
check(Ear().verify(SAID, half)["kind"] == "in_sync", "a cut: the part that was right all along doesn't spoil the comparison")


# ------------------------------------------------------------------ one rough spot doesn't undo a good fix (B52)
def heard(left, was=lambda t: 1.0, text=True, film=1240):
    """verify() of a fix that leaves left(n, t) seconds at the n-th spot listened to, at the time t. was(t): how far off it was before."""
    seen = {}

    class Known(sync.Checker):
        def __init__(self, before):
            super().__init__(None, subs.Subtitle("srt", [subs.Cue(t, t + 2, "a line of talk here") for t in range(20, film - 20, 4)]), "eng", "eng", film, CFG,
                             transcribe=1, vad=1, timing_only=not text)
            self.before = before

        def measure(self, t0):
            t = t0 + 15
            off = seen.setdefault(t0, left(len(seen), t)) if not self.before else was(t) + seen[t0]
            return {"t": t, "at": t0, "len": 30, "status": "ok", "mode": "text" if text else "timing", "offset": off, "spread": .1, "n": 8,
                    "pairs": [[t - 14 + 4 * i, off] for i in range(8)]}
    v = sync.verify(None, None, "eng", "eng", film, CFG, before=True, make=lambda s: Known(s is True))
    return v, len(seen)


v, n = heard(lambda n, t: .05)
check(v["kind"] == "in_sync" and n == 9, f"a good fix takes no longer than in 1.0.0: five spots and both ends -> {n}")
v, n = heard(lambda n, t: .36 if n == 2 else .05)
check(v["kind"] == "in_sync" and n >= 10, f"season 7: one spot of five says +0.36 s, five more say it's fine -> {v['kind']} after {n}: {v['detail']}")
v, n = heard(lambda n, t: .36 if n in (1, 3) else .05)
check(v["kind"] != "in_sync" and n == 5, f"two of five: refused at once -> {v['detail']}")
v, _ = heard(lambda n, t: .36 if n in (2, 6, 8) else .05)
check(v["kind"] != "in_sync", "three of ten: refused")
v, _ = heard(lambda n, t: 2.0 if n == 2 else .05)
check(v["kind"] != "in_sync", "one spot that is far off isn't noise: refused")
v, n = heard(lambda n, t: .5 if n == 2 else .05, text=False)
check(v["kind"] != "in_sync" and n == 5, "by the rhythm of speech: as strict as it was")
for what, left in (("0.35 s late all through", lambda n, t: .35), ("0.8 s early all through", lambda n, t: -.8), ("the second half 0.7 s late", lambda n, t: .7 * (t > 620)),
                   ("the last quarter 0.8 s late", lambda n, t: .8 * (t > 930)), ("the beginning 1 s late", lambda n, t: 1.0 * (t < 124)), ("a drift of 1.2 s left", lambda n, t: (t - 620) / 1000)):
    check(heard(left)[0]["kind"] != "in_sync", f"still refused: {what}")
v, _ = heard(lambda n, t: .25 if n != 2 else .31, was=lambda t: -.5)
check("clearly better" in v["detail"], f"hardly better than before: refused -> {v['detail']}")

T.done()
