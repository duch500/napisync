"""Line up a whole subtitle with everything that is said in the film (heard.py), instead of with a few short clips.

Only for results the quick check (sync.py) couldn't settle. It knows no engine, no database and no files: lines and words go in, a
verdict of the same kind as sync.py's comes out.

1. Every line votes for the places where it may belong: where its words are heard (the same language), or where somebody starts to
   talk or a line of another, already placed subtitle starts (a translation).
2. The path through all lines with the most votes is found (Viterbi). Moving to another offset costs, so it only happens where many
   lines ask for it: that's another cut. Any number of parts, at any of the known speeds, or at one measured here.
3. The answer is worked out once more from every other line and tried on the lines in between. The share of those that land within the
   limits says how far it can be trusted. Subtitles of another film reach some 0-2% by words and up to 48% by rhythm.
"""
from bisect import bisect
from difflib import SequenceMatcher

import numpy as np

from . import subs, sync
from .words import say

WAY = 1                  # raise it when doubtful files should be looked at again: that costs no reading of the films
STEP = 0.05              # seconds: the grid offsets are looked for on
TRUST = 0.60             # this share of the lines set aside has to land within the limits
HEARD = 0.25             # ...and by words this share of all lines has to be heard at all (subtitles for two episodes: a third)
SAME_FILM = 0.50         # by words: when half of all lines are heard, it's this film beyond doubt, however loosely they are timed
LOOSE = 0.70             # by words: a lower share than this means that every line is off by its own amount
BETTER = 0.10            # a correction has to put at least this many more of the lines set aside in place
FEW = 40                 # fewer lines than this say nothing
SAME = 0.11               # seconds: neighbouring parts closer than this aren't two
SCENE = 1.5              # seconds: a jump this big leaves lines of a scene that isn't in this film
REACH, FAR = 60.0, 300.0         # seconds: how far from its place a line is looked for, and in long films when that wasn't enough
LONG = 4000              # seconds: a film
MISSING = 0.12           # more lines than this from scenes the film doesn't have: that wants a look
HIDDEN = 0.01            # how long such a line is shown: the text stays in the file, but nobody sees it


# ------------------------------------------------------------------ where each line may belong

def by_words(cues, words, ratio, reach):
    """[[(offset, weight)]]: for every line all places near its time where its words are heard."""
    toks, times = [], []
    for w in words:
        for t in subs.normalize(w[2]).split():
            toks.append(t)
            times.append(w[0])
    times, at_word, out = np.array(times), {}, []
    for i, t in enumerate(toks):
        at_word.setdefault(t, []).append(i)
    for c in cues:
        said, at, votes = subs.normalize(c.plain).split(), c.start / ratio, []
        k = len(said)
        if len(toks) and (k >= 3 or (k == 2 and sum(map(len, said)) >= 7)):
            lo, hi = np.searchsorted(times, [at - reach, at + reach])
            places = at_word.get(said[0], [])
            for i in places[bisect(places, lo - 1):bisect(places, hi - 1)]:
                there = toks[i:i + k]
                same = sum(x == y for x, y in zip(said, there))
                if same < 0.6 * k:
                    if len(set(said) & set(there)) < 0.6 * len(set(said)):
                        continue
                    same = SequenceMatcher(None, said, there, autojunk=False).ratio() * k
                if same >= 0.7 * k:
                    votes.append((at - times[i], min(1.0, same / 5) * same / k))
        out.append(votes)
    return out


def beginnings(words):
    """[(time, weight)]: where somebody starts to talk or to say another sentence."""
    out, end, before = [], None, ""
    for w in words:
        start, stop, text = w[0], w[1], w[2].strip()
        if end is None or start - end > 0.25 or before[-1:] in ".?!…-":
            out.append((start, 1.0))
        elif before[-1:] in ",;:" or start - end > 0.12:
            out.append((start, 0.5))
        end, before = stop, text or " "
    return out


def by_starts(cues, starts, ratio, reach):
    t, w, out = np.array([x for x, _ in starts]), np.array([x for _, x in starts]), []
    for c in cues:
        at = c.start / ratio
        lo, hi = np.searchsorted(t, [at - reach, at + reach])
        out.append(list(zip(at - t[lo:hi], w[lo:hi])))
    return out


def nearest(votes, off, within):
    near = [o for o, _ in votes if abs(o - off) <= within]
    return min(near, key=lambda o: abs(o - off)) if near else None


# ------------------------------------------------------------------ the path

def _slide(x, h, block=16):
    """For every place the best one within about h steps: (its value, its index)."""
    n = len(x)
    y = np.concatenate([x, np.full((-n) % block, -1e18)]).reshape(-1, block)
    k = y.argmax(1)
    v, k = y[np.arange(len(y)), k], k + np.arange(len(y)) * block
    hb = max(1, h // block)
    pad = np.full(hb, -1e18)
    b = np.lib.stride_tricks.sliding_window_view(np.concatenate([pad, v, pad]), 2 * hb + 1).argmax(1)
    at = np.arange(len(y)) + b - hb
    return np.repeat(v[at], block)[:n], np.repeat(k[at], block)[:n]


def path(votes, reach, width, near, far):
    """(score, the offset of every line). near, far: what a jump costs, up to 5 seconds and beyond."""
    n, half = int(2 * reach / STEP) + 1, int(width / STEP)
    kernel = np.maximum(0, 1 - np.abs(np.arange(-half, half + 1)) * STEP / width)
    total, back, stay_at = np.zeros(n), np.empty((len(votes), n), dtype=np.int32), np.arange(n)
    for i, vs in enumerate(votes):
        best = int(np.argmax(total))
        jump, src = np.full(n, total[best] - far), np.full(n, best)
        v, k = _slide(total, int(5 / STEP))
        closer = v - near > jump
        jump, src = np.where(closer, v - near, jump), np.where(closer, k, src)
        stay = total >= jump
        back[i] = np.where(stay, stay_at, src)
        total = np.where(stay, total, jump)
        if vs:
            e = np.zeros(n + 2 * half)
            for o, w in vs:
                j = int(round((o + reach) / STEP))
                if 0 <= j < n:
                    np.maximum(e[j:j + 2 * half + 1], w * kernel, out=e[j:j + 2 * half + 1])
            total = total + e[half:n + half]
    j, score, out = int(np.argmax(total)), float(total.max()), []
    for i in range(len(votes) - 1, -1, -1):
        out.append(j)
        j = back[i][j]
    return score, np.array(out[::-1]) * STEP - reach


def _runs(p):
    a = 0
    for i in range(1, len(p) + 1):
        if i == len(p) or p[i] != p[a]:
            yield a, i
            a = i


class Fit:
    """Where every line of a subtitle belongs, by the votes `make(cues, ratio, reach)` gives."""

    def __init__(self, cues, make, exact, reach, ratios=sync.RATIOS):
        self.cues, self.make, self.exact, self.reach = cues, make, exact, reach
        self.width, self.near, self.far = (0.5, 2.5, 4.0) if exact else (0.35, 5.0, 14.0)
        tried = [self._try(r) for r in ratios]
        top = max(tried, key=lambda x: x[0])
        for _ in range(2):          # a speed nobody knows: the slope all parts have in common
            slope = self._slope(top)
            ratio = top[1] * (1 + slope)
            if not 0.0003 <= abs(slope) < 0.02 or abs(ratio - 1) < 0.0003 or any(abs(ratio - x[1]) < 0.0002 for x in tried):
                break
            more = self._try(ratio)
            if more[0] <= top[0] + 6:
                break
            tried.append(more)
            top = more
        plain = next((x for x in tried if x[1] == 1.0), top)
        self.score, self.ratio, self.votes, p = plain if top[0] < plain[0] + 3 and plain[0] >= top[0] * .97 else top
        self.parts, runs = [], list(_runs(p))
        while len(runs) > 1:        # two parts that hardly differ are one
            k = min(range(len(runs) - 1), key=lambda i: abs(p[runs[i][0]] - p[runs[i + 1][0]]))
            (a, b), (c, d) = runs[k], runs[k + 1]
            if abs(p[a] - p[c]) > SAME:
                break
            p[a:d] = p[a] if b - a >= d - c else p[c]
            runs[k:k + 2] = [(a, d)]
        for a, b in runs:
            off = p[a]
            for within in (0.6, 1.0):
                g = [x for x in (nearest(self.votes[i], off, within) for i in range(a, b)) if x is not None]
                off = float(np.median(g)) if g else off
            self.parts.append({"a": a, "b": b, "off": float(off), "n": len(g)})
        self.off = np.concatenate([np.full(x["b"] - x["a"], x["off"]) for x in self.parts])

    def _try(self, ratio):
        votes = self.make(self.cues, ratio, self.reach)
        return (*(lambda s: (s[0], ratio, votes, s[1]))(path(votes, self.reach, self.width, self.near, self.far)),)

    def _slope(self, tried):
        _, ratio, votes, p = tried
        slopes, weights = [], []
        for a, b in _runs(p):
            pts = [(self.cues[i].start / ratio, g) for i in range(a, b) if (g := nearest(votes[i], p[a], 0.6)) is not None]
            if len(pts) < 8:
                continue
            x, y = np.array(pts).T
            i, j = np.triu_indices(len(x), 1)
            wide = x[j] - x[i] > 20
            if wide.any():
                slopes.append(np.median((y[j] - y[i])[wide] / (x[j] - x[i])[wide]))
                weights.append(len(x) * np.ptp(x) ** 2)
        return float(np.average(slopes, weights=weights)) if slopes else 0.0

    @property
    def heard(self):
        return sum(p["n"] for p in self.parts) / max(1, len(self.cues))

    def starts(self):
        """The beginning of every line where it belongs."""
        return np.array([c.start for c in self.cues]) / self.ratio - self.off


def aside(cues, make, exact, reach, ratios, limits):
    """(share after the correction, share as they are): of every other line, by a correction worked out from the rest."""
    fit, rest = Fit(cues[::2], make, exact, reach, ratios), cues[1::2]
    known = [c.start for c in cues[::2]]
    early, late = limits
    within = 2.0 if exact else 1.0

    def share(ratio, off_at):
        good = n = 0
        for c, votes in zip(rest, make(rest, ratio, reach)):
            if votes:
                n += 1
                off = off_at(c)
                gap = nearest(votes, off, within)
                good += gap is not None and -early <= gap - off <= late
        return good / max(1, n)
    return share(fit.ratio, lambda c: fit.off[max(0, bisect(known, c.start) - 1)]), share(1.0, lambda c: 0.0)


# ------------------------------------------------------------------ the verdict

def _segments(fit):
    """The parts as sync.apply_fix knows them, with the stretch that belongs to neither: a scene this film doesn't have.
    `until` is where a part ends and `after` where the next one starts, in the subtitle's own time."""
    r, cues, out = fit.ratio, fit.cues, []
    for k, p in enumerate(fit.parts):
        seg = {"offset": p["off"] * r, "until": None, "lines": p["b"] - p["a"], "heard": p["n"]}
        if k + 1 < len(fit.parts):
            q = fit.parts[k + 1]
            jump = (q["off"] - p["off"]) * r
            # only what was heard is certain to be on its side: the border lies somewhere between
            left = max((i for i in range(p["a"], p["b"]) if nearest(fit.votes[i], p["off"], 1.0) is not None), default=p["b"] - 1)
            right = min((i for i in range(q["a"], q["b"]) if nearest(fit.votes[i], q["off"], 1.0) is not None), default=q["a"])
            if jump > SCENE:        # `jump` seconds of the subtitle have no place here: where do the fewest lines get in each other's way?
                lo, hi = cues[left].start, max(cues[left].start, cues[right].start - jump)
                edges = [lo, hi] + [cues[i].start for i in range(left, right) if lo <= cues[i].start <= hi]
                until = min(edges, key=lambda t: (sum(t < c.start < t + jump for c in cues[left + 1:right]) * -1, t))
                seg["until"], seg["after"] = until, until + jump
            else:                   # the longest pause
                k2 = max(range(left, right), key=lambda i: cues[i + 1].start - cues[i].end, default=left)
                seg["until"] = (cues[k2].start + cues[min(k2 + 1, len(cues) - 1)].start) / 2
        out.append(seg)
    return out


def _each(fit):
    """[[old start, new start]]: every line where its own first word is heard; the others between their neighbours."""
    new, gaps = fit.starts(), np.full(len(fit.cues), np.nan)
    for i, votes in enumerate(fit.votes):
        g = nearest(votes, fit.off[i], 1.6)
        if g is not None:
            gaps[i] = g - fit.off[i]
    there = new - np.nan_to_num(gaps)
    known = ~np.isnan(gaps)
    for i in np.flatnonzero(known):         # a line that wants to go past its neighbours was matched to the wrong words
        if (i and there[i] <= there[i - 1] + .1) or (i + 1 < len(new) and there[i] >= there[i + 1] - .1):
            known[i] = False
    if not known.any():
        return None
    at = np.flatnonzero(known)
    between = np.interp(np.arange(len(new)), at, gaps[at]) / 2
    there = np.maximum.accumulate(new - np.where(known, np.nan_to_num(gaps), between))
    return [[round(c.start, 3), round(max(0.0, float(t)), 3)] for c, t in zip(fit.cues, there)]


def judge(cues, duration, limits, words=None, starts=None, far=False):
    """A verdict like those of sync.py, or None when there are too few lines. words: what is heard in the language of these subtitles;
    starts: otherwise, [(time, weight)] at which lines may begin; far: they were placed in another edition of the film.
    `deep` in it says how it was reached."""
    cues = sorted(cues, key=lambda c: c.start)
    if len(cues) < FEW:
        return None
    exact = words is not None

    def make(some, ratio, reach):
        return by_words(some, words, ratio, reach) if exact else by_starts(some, starts, ratio, reach)
    best = None
    for reach in (REACH, FAR) if (exact and duration >= LONG) or far else (REACH,):         # another edition of the film may have minutes of scenes more
        fit = Fit(cues, make, exact, reach)
        held, before = aside(cues, make, exact, reach, (1.0, fit.ratio) if fit.ratio != 1 else (1.0,), limits)
        if best is None or held * fit.heard > best[1] * best[0].heard * 1.1:
            best = fit, held, before
        if best[1] >= TRUST and best[0].heard >= SAME_FILM:
            break
    fit, held, before = best
    early, late = limits
    trusted = held >= (SAME_FILM if exact and fit.heard >= SAME_FILM else TRUST) and (not exact or fit.heard >= HEARD)
    deep = {"way": WAY, "held": round(held, 3), "before": round(before, 3), "heard": round(fit.heard, 3), "parts": len(fit.parts), "by": "words" if exact else "starts",
            "trusted": trusted, "lines": len(cues), "far": fit.reach > REACH}
    v = {"kind": "unclear", "offset": None, "slope": None, "segments": None, "fps": None, "mode": "text" if exact else "timing", "windows": [], "cues": len(cues),
         "accept": [early, late], "deep": deep}
    if not trusted:
        if exact and fit.heard < .1:
            return {**v, "kind": "mismatch", "detail": say("All of the film was listened to, and only {heard}% of the lines are said in it. These subtitles belong to something else.", heard=round(fit.heard * 100))}
        return {**v, "detail": say("All of the film was listened to, but no correction puts enough lines in their place: at best {held}%.", held=round(held * 100))}
    moved = np.array([c.start for c in cues]) - fit.starts()
    deep["gap"] = round(float(np.percentile(np.abs(moved), 95)), 2)
    inside = float(np.mean((moved >= -early) & (moved <= late)))
    if exact and held < LOOSE and before < LOOSE and fit.heard >= SAME_FILM and max(p["n"] for p in fit.parts) >= FEW:
        each = _each(fit)
        if each:
            deep["each"] = each
            deep["gap"] = round(float(np.percentile([abs(a - b) for a, b in each], 95)), 2)
    if inside >= .97 and "each" not in deep:
        return {**v, "kind": "in_sync", "offset": float(np.median(moved)), "detail": say("In sync: all of the film was listened to, and {n}% of the lines checked are in their place.", n=round(before * 100))}
    if "each" not in deep and held < before + BETTER:
        if before >= TRUST:      # not perfect, but no correction makes it better
            return {**v, "kind": "in_sync", "offset": float(np.median(moved)), "detail": say("In sync as far as it goes: all of the film was listened to, {n}% of the lines checked are in their place, and no correction would do better.", n=round(before * 100))}
        return {**v, "detail": say("All of the film was listened to, but no correction puts enough lines in their place: at best {held}%.", held=round(held * 100))}
    r = fit.ratio
    fps = next((name for name, x in sync.FPS if abs(x - r) <= sync.FPS_TOL), None)
    v.update(slope=r - 1 if r != 1 else None, fps=fps)
    if len(fit.parts) == 1:
        v.update(kind="offset" if r == 1 else "drift", offset=fit.parts[0]["off"] * r)
    else:
        v.update(kind="cut", segments=_segments(fit))
        deep["scenes"] = sum(1 for c in cues if hidden(v["segments"], c.start))
    beyond = float(np.mean(fit.starts() > duration + 60))
    return {**v, "detail": _said(v, fit) + (" " + say("The film ends before {n}% of the lines: this file probably has subtitles for more than one episode.", n=round(beyond * 100)) if beyond > .2 else "")}


def _said(v, fit):
    """What was found, in words."""
    deep = v["deep"]
    share = say("Of the lines checked, {after}% are in their place after the correction, {before}% before it.", after=round(deep["held"] * 100), before=round(deep["before"] * 100))
    if deep.get("each"):
        return say("Every line is off by its own amount, so each one is moved to where it is said.") + " " + \
            say("{heard}% of the lines were heard.", heard=round(deep["heard"] * 100))
    if v["kind"] == "offset":
        return f"Subtitles are {abs(v['offset']):.2f}s {'late' if v['offset'] > 0 else 'early'} all the way through." + " " + share
    speed = say("The speed differs: {fps}.", fps=v["fps"] or f"{(fit.ratio - 1) * 100:+.2f}%") + " " if fit.ratio != 1 else ""
    if v["kind"] == "drift":
        return speed + share
    offs = [f"{s['offset']:+.1f}s" for s in v["segments"]]
    shown = ", ".join(offs[:4]) + (", …" if len(offs) > 4 else "")
    text = say("Subtitles were timed for a different cut: {n} parts ({offs}).", n=len(offs), offs=shown) + " " + speed
    if deep.get("scenes"):
        text += say("{n} lines belong to scenes that aren't in this film: they stay in the file, but aren't shown.", n=deep["scenes"]) + " "
    return text + share


def sure(v):
    """May this be corrected without a look of its own: together with others, or by itself when you have allowed that?"""
    deep = (v or {}).get("deep") or {}
    if not deep.get("trusted"):
        return sync.sure(v)
    if v["kind"] not in sync.FIXABLE:
        return False
    if deep.get("each"):         # each line on its own: only when most of them were heard
        return deep["heard"] >= TRUST
    return deep.get("scenes", 0) <= deep["lines"] * MISSING


# ------------------------------------------------------------------ the correction

def hidden(segments, start):
    """Is this a line from a scene the film doesn't have?"""
    return any(s.get("after") is not None and s["until"] < start < s["after"] for s in segments or ())


def apply(sub, v):
    """A re-timed copy of sub. Every line stays in the file."""
    each = (v.get("deep") or {}).get("each")
    if each:
        old, new = np.array([a for a, _ in each]), np.array([b for _, b in each])

        def fn(s, e):
            t = float(np.interp(s, old, new)) if old[0] <= s <= old[-1] else s + float((new[0] - old[0]) if s < old[0] else (new[-1] - old[-1]))
            return t, t + e - s
    elif v["kind"] == "cut":
        fast, segments = sync.speed_of(v), v["segments"]

        def fn(s, e):
            if hidden(segments, s):
                g = next(x for x in segments if x.get("after") is not None and x["until"] < s < x["after"])
                t = (g["until"] - g["offset"]) / fast
                return t, t + HIDDEN
            o = next(x["offset"] for x in segments if x["until"] is None or s <= x["until"])
            return (s - o) / fast, (e - o) / fast
    else:
        return sync.apply_fix(sub, v)
    was = sorted((c.start, c.end) for c in sub.cues)
    apart = {a: b[0] for a, b in zip([x for x, _ in was], was[1:]) if b[0] >= dict(was)[a]}      # lines that didn't overlap before mustn't now
    places = {c.start: fn(c.start, c.end)[0] for c in sub.cues}

    def tidy(s, e):
        a, b = fn(s, e)
        after = places.get(apart.get(s))
        if after is not None and a < after < b:
            b = max(a + min(.3, b - a), after - .01)
        return a, b
    return sub.copy().retime(tidy)
