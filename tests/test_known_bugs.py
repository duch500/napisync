"""Bugs reproduced on made-up episodes that once triggered them.

A bug that waits for a later stage is written as known(), the right behaviour the code doesn't have yet: it prints
KNOWN and doesn't fail the run. Once the bug is fixed its known() FAILS: change it to check(), so it guards the fix.

Run:  python -m tests.test_known_bugs
"""
import random

from tests import helpers as T
from tests.helpers import check, fixtures

import numpy as np

from app import subs, sync

TOL, MINUTES, MUSIC = 0.35, 25, (1200, 1320)


# ------------------------------------------------------------------ B25, fixed in 0.2.0
# A clip often starts in the middle of a line. Its first words are missing, and sync.match_text took the first word
# heard for the start of the line, so that line looked up to 0.8 s early. sync.window_offset_text then accepted a spot
# made of that line and a single good one. A good fix was turned down, or an even shift was sent to review.

def episode(seed):
    """Dialogue with a stretch of music, as in fixtures.build, but without making any audio."""
    rnd, t, out = random.Random(seed), 3.0, []
    for text in fixtures.sentences(600, seed):
        if MUSIC[0] <= t < MUSIC[1]:
            t = MUSIC[1] + 2.0
        if t >= MINUTES * 60 - 8:
            break
        d = 0.9 + len(text) * 0.045
        out.append((t, t + d, text))
        t += d + rnd.choice([0.4, 0.6, 0.8, 1.0, 1.5, 2.0, 3.0, 6.0])
    return out


def measure(seed, move):
    """(verdict, fixed subtitle, verdict after the fix) for a subtitle moved by move(time) seconds."""
    said, clip_at = episode(seed), {}
    sub = subs.parse(fixtures.srt([(a + move(a), b + 0.3 + move(a), x) for a, b, x in said]))

    def clip(start, length):
        clip_at["t0"] = start
        return np.zeros(int(length * T.SR), dtype=np.float32)

    def vad(samples):
        t0, n = clip_at["t0"], samples.size / T.SR
        return [(max(0, a - t0), min(n, b - t0)) for a, b, _ in said if b > t0 and a < t0 + n]

    args = ("eng", "eng", MINUTES * 60, sync.Config(tolerance=TOL))
    fakes = {"transcribe": fixtures.fake_whisper(said, clip_at), "vad": vad}
    first = sync.check(clip, sub, *args, **fakes)
    if first["kind"] not in sync.FIXABLE:
        return first, None, None
    fixed = sync.apply_fix(sub, first)
    start = {x: a for a, _, x in said}
    worst = max(abs(c.start - start[c.text]) for c in fixed.cues)
    return first, worst, sync.verify(clip, fixed, *args, before=sub, **fakes)


def late(_t):
    return 2.2


def cut(t):
    return 45.0 if t >= 720 else 0.0


# the bare rule: two lines that disagree by 0.8 s prove nothing
check(sync.window_offset_text([(1193.386, 1194.22, 1.0), (1197.632, 1197.64, 1.0)], TOL) is None,
      "two lines 0.8 s apart are not a usable spot")

for seed, name, move, kind in ((49, "late by 2.2 s", late, "offset"), (49, "different cut", cut, "cut"),
                               (14, "different cut", cut, "cut")):
    first, worst, after = measure(seed, move)
    check(first["kind"] == kind and worst is not None and worst <= TOL,
          f"seed {seed}, {name}: measured as {first['kind']}, and the fix puts every line within {TOL} s")
    check(after is not None and after["kind"] == "in_sync", f"seed {seed}, {name}: this good fix passes the check "
          f"after it (now: {after and after['kind']})")

first, _, _ = measure(23, late)
check(first["kind"] == "offset", f"seed 23, late by 2.2 s: recognised as a constant shift (now: {first['kind']})")

# most episodes are not affected
first, worst, after = measure(1, late)
check(first["kind"] == "offset" and worst <= TOL and after["kind"] == "in_sync", "seed 1, late by 2.2 s: measured, fixed, passes")

# ------------------------------------------------------------------ B39, fixed in 0.5.0
# sync.density added up the dialogue before a moment instead of after it, so the spot chosen for its talking was the one
# where the talking had just ended. Films with a lot of dialogue hid it; in quiet ones most clips had no speech.
line = [subs.Cue(100, 102, "x" * 50)]
starts = [5 * k for k, x in enumerate(sync.density(line, 300)) if x]
check(starts and min(starts) == 75 and max(starts) == 100,
      f"a clip that contains the line starts up to 30 s before it, never after -> {starts}")

T.done()
