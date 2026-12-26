"""Is a subtitle in sync with the audio, and if not, how do we fix it?

How a check works
-----------------
1. Pick spots spread through the file where the subtitle has a lot of ordinary dialogue (no songs, signs,
   sound descriptions), skipping openings and credits.
2. At each spot, cut a short clip of audio. Voice detection says whether anyone is talking; if not (music,
   a concert, silence) the clip is thrown away and a spot a couple of minutes later/earlier is tried instead.
3. Measure how far off the subtitle is at that spot:
   - text mode (audio and subtitle in the same language): Whisper writes down what is said, with a time for
     every word, and each subtitle line is matched to the words it contains. gap = subtitle time - spoken time.
   - timing mode (e.g. English subtitles over Japanese audio): the pattern of "someone is talking" is lined up
     against the pattern of "a subtitle is on screen" and the shift that fits best is the gap.
4. Read the pattern of gaps across the file:
   all ~0            -> in sync
   all the same      -> constant offset   (shift every line)
   growing steadily  -> framerate drift   (stretch)
   jumps once/twice  -> different cut      (shift each part; the jump is located by checking in between)
   grows and jumps   -> both of these      (only against another subtitle that is in sync: see speed_and_parts)
   words don't match -> wrong subtitle     (generate a new one)
   not enough clips  -> needs review       (nothing is changed)
"""
import logging
import statistics
from difflib import SequenceMatcher

import numpy as np

from . import asr, languages, subs

log = logging.getLogger("subarr.sync")

HZ = 100


# The number of the way subtitles are measured. A result measured in an older way isn't taken for a present one: raise this with
# every change that could give another result (tests/test_unchanged.py notices when the code changes and this doesn't).
MEASURE = 4


def still_holds(v, way):
    """Would today's way of measuring say the same as this older one (its number) did? Then an update costs nobody a night of measuring.
    Only what a change could touch is measured again; an entry is added here with every new number, or all results count as old."""
    if way not in (1, 2, 3):
        return False
    if v["kind"] in FIXABLE and v.get("ref") and heard_words(v.get("audio_windows")):       # 3, 4: heard words may overrule other subtitles
        return False
    # 2: two faults at once are told apart, which concerns doubtful results and different cuts
    return way > 1 or bool(v.get("confirmed")) or v["kind"] in ("in_sync", "mismatch", "offset") and not v.get("unseen") or \
        v["kind"] == "drift" and bool(v.get("fps")) and not v.get("unseen")


class Config:
    def __init__(self, clips=5, min_clips=3, clip_seconds=30, tolerance=0.35, skip_edges=120,
                 model="small", timing_seconds=120, text_search=90, timing_search=120, max_tries=3,
                 accept_late=0.3, accept_early=0.7, on_spot=None):
        self.clips, self.min_clips = clips, min_clips
        self.clip_seconds, self.timing_seconds = clip_seconds, timing_seconds
        self.tolerance, self.skip_edges, self.model = tolerance, skip_edges, model
        self.text_search, self.timing_search, self.max_tries = text_search, timing_search, max_tries
        # Two different questions. accept_*: how late/early may a subtitle be and still count as in sync?
        # tolerance: how closely must the spots agree with each other to call it a shift, a drift or a cut?
        self.accept_late, self.accept_early = accept_late, accept_early
        self.on_spot = on_spot      # called with (number of the spot, how many) while measuring


# ------------------------------------------------------------------ choosing where to listen

def density(cues, duration, step=5.0, length=30.0):
    """Characters of dialogue starting in [t, t+length) for t every `step` seconds."""
    n = int(duration // step) + 1
    starts = np.zeros(n)
    for c in cues:
        k = int(c.start // step)
        if 0 <= k < n:
            starts[k] += len(c.plain)
    w = max(1, int(length // step))
    return np.convolve(starts, np.ones(w), mode="full")[w - 1:w - 1 + n]


def best_spot(dens, near, radius, lo, hi, step=5.0, used=()):
    """The densest window start within `radius` of `near`, inside [lo, hi], not overlapping `used`."""
    a, b = max(lo, near - radius), min(hi, near + radius)
    best, best_v = None, -1.0
    t = a
    while t <= b:
        if all(abs(t - u) >= 20 for u in used):
            v = dens[min(len(dens) - 1, max(0, int(t // step)))]
            if v > best_v:
                best, best_v = t, v
        t += step
    return best, best_v


def anchors(duration, n, edge, phase=0.5):
    lo, hi = edge, max(edge + 1, duration - edge)
    return [lo + (hi - lo) * (i + phase) / n for i in range(n)], lo, hi


# ------------------------------------------------------------------ measuring one spot

def match_text(words, cues, min_ratio=0.7):
    """Match subtitle lines to Whisper's words. Returns [(subtitle_time, spoken_time, ratio)].

    Only lines whose first word was heard count: a clip often starts in the middle of a line, and then the first word
    heard is not where the line starts."""
    toks, times = [], []
    for w in words:
        for t in subs.normalize(w.text).split():
            toks.append(t)
            times.append(w.start)
    out = []
    if len(toks) < 3:
        return out
    for c in cues:
        ct = subs.normalize(c.plain).split()
        if len(ct) < 2 or (len(ct) == 2 and sum(map(len, ct)) < 7):
            continue  # "yes sir", "oh no": too common to place reliably
        k = len(ct)
        scores = []
        for i in range(0, max(1, len(toks) - k + 2)):
            sl = toks[i:i + k]
            if not sl:
                break
            r = SequenceMatcher(None, ct, sl, autojunk=False).ratio()
            if r >= 0.5:
                # equally alike: the place where most words are in the right order from the start ("the the doctor")
                scores.append((r, sum(x == y for x, y in zip(ct, sl)), i))
        if not scores:
            continue
        scores.sort(reverse=True)
        r, _, i = scores[0]
        if r < min_ratio:
            continue
        # the same line said twice in the clip ("No! No!"): ambiguous, skip it
        if any(r2 >= r - 0.1 and abs(i2 - i) > k for r2, _, i2 in scores[1:]):
            continue
        first = SequenceMatcher(None, ct, toks[i:i + k], autojunk=False).get_matching_blocks()[0]
        if first.a or not first.size:
            continue
        out.append((c.start, times[i + first.b], r))
    return out


def window_offset_text(pairs, tol):
    """Robust gap from matched lines: (offset, n_consistent, spread) or None."""
    if not pairs:
        return None
    offs = [s - p for s, p, _ in pairs]
    med = statistics.median(offs)
    keep = [(p, s - p) for s, p, _ in pairs if abs((s - p) - med) <= max(1.0, 3 * tol)]
    good = [o for _, o in keep]
    if len(good) < 3 and not (len(good) >= 2 and len(pairs) == len(good)):
        return None
    if len(good) == 2 and abs(good[0] - good[1]) > tol:
        return None   # two lines that disagree: no telling which one is right
    med = statistics.median(good)
    spread = statistics.median([abs(o - med) for o in good])
    if spread > max(0.5, tol * 1.5):
        return None
    return med, len(good), spread, keep


# Framerate mix-ups that really happen: (what, subtitle seconds per second of video).
FPS = (("25 → 23.976 fps", 25 / 23.976), ("23.976 → 25 fps", 23.976 / 25), ("24 → 23.976 fps", 24 / 23.976),
       ("23.976 → 24 fps", 23.976 / 24), ("25 → 24 fps", 25 / 24), ("24 → 25 fps", 24 / 25))
# How far a measured ratio may be from one of these. The closest two (1 and 24/23.976) are 0.001 apart; on real
# episodes the measured ratio was within 0.0001 of the true one, 0.0002 with any one spot left out.
FPS_TOL = 0.0003
RATIOS = (1.0, *(r for _, r in FPS))
BETTER = 0.5             # after a fix the typical gap may be at most this much of what it was
MOVED = 0.2              # ...where the fix moved the lines by more than this (a cut leaves some parts where they were)
AUTO_MIN_SPOTS = 4       # fixing without asking needs at least this many good spots...
AUTO_MAX_SHIFT = 30.0    # ...and a constant shift no bigger than this (seconds)


def _xcorr(sig, kernel):
    """Valid-mode cross-correlation via FFT: out[k] = sum(sig[k:k+len(kernel)] * kernel)."""
    n = sig.size + kernel.size
    f = 1 << (n - 1).bit_length()
    r = np.fft.irfft(np.fft.rfft(sig, f) * np.conj(np.fft.rfft(kernel, f)), f)
    return r[: sig.size - kernel.size + 1]


def window_offset_timing(regions, cues, t0, length, search):
    """Line up speech regions with on-screen subtitle intervals.

    Also tries the common framerate ratios, so a drifting subtitle still lines up inside the window.
    Returns (offset_at_window_middle, z, agreement, ratio) or None."""
    speech = asr.speech_mask(regions, t0, t0 + length, HZ).astype(np.float32)
    if speech.mean() < 0.12:
        return None
    a = 2 * speech - 1
    mid = t0 + length / 2
    best = None
    for r in RATIOS:
        # hypothesis: subtitle_time = r * (speech_time - mid) + mid + offset
        sub_regions = [((c.start - mid) / r + mid, (c.end - mid) / r + mid) for c in cues
                       if c.end > t0 - search * 1.2 and c.start < t0 + length + search * 1.2]
        sm = asr.speech_mask(sub_regions, t0 - search, t0 + length + search, HZ).astype(np.float32)
        if sm.mean() < 0.05:
            continue
        corr = _xcorr(2 * sm - 1, a)
        if corr.size < 3:
            continue
        agree = (corr + a.size) / (2 * a.size)
        k = int(np.argmax(agree))
        if best is None or agree[k] > best[0]:
            best = (float(agree[k]), k, agree, r)
    if best is None:
        return None
    p1, k, agree, r = best
    far = np.concatenate([agree[:max(0, k - HZ)], agree[k + HZ + 1:]])
    p2 = float(far.max()) if far.size else 0.0
    z = (p1 - float(agree.mean())) / (float(agree.std()) + 1e-9)
    if p1 < 0.6 or z < 3.5 or p1 - p2 < 0.03:
        return None
    off = (k / HZ - search) * r   # shift found in the stretched frame, back to subtitle seconds
    return off, z, p1, r


# ------------------------------------------------------------------ reading all matched lines at once

# One number per spot is rough (half a dozen lines, each a few tenths off), so five of them can't tell a slow drift from a
# jump. All matched lines of ten spots can: tried on the real noise of 200 episodes, no wrong answer in 450 made-up films.
READ_SPOTS = 8           # fewer spots than this aren't read this way
JUMP_WINS = 0.9          # a jump has one number more to play with, so it has to fit better than any ratio by this much
FREE_WINS = 0.85         # the same for a ratio nobody knows
PLAIN = 0.15             # a spot this far beyond the limits, with lines that agree, isn't rough measuring: that part is off
STEP_WINS = 0.5          # rough spots fit one step at most this badly, compared with a drift: then it's no drift
STRAY = 0.5              # a spot this far (seconds) from what the whole says doesn't belong to it
APART = 1.0              # ...and this far, with lines that agree with each other, it's no noise: that part of the film is off


def _misfit(offs, mid):
    return float(np.minimum(1.0, np.abs(offs - mid)).sum())


def _fit(spots, ratio):
    """(how badly the lines fit, their offset) if the subtitle runs at this ratio."""
    left = np.concatenate([o - (ratio - 1) * t for t, o in spots])
    mid = float(np.median(left))
    return _misfit(left, mid) / left.size, mid


def _guess(spots, ratios=RATIOS):
    """The explanation that fits best: ("ratio", value) or ("jump", time between two spots)."""
    bad, ratio = min((_fit(spots, r)[0], r) for r in ratios)
    jump = None
    for k in range(2, len(spots) - 1):
        parts = [np.concatenate([o for _, o in side]) for side in (spots[:k], spots[k:])]
        mids = [float(np.median(p)) for p in parts]
        if abs(mids[0] - mids[1]) > CONTRADICTION:
            m = sum(map(_misfit, parts, mids)) / sum(p.size for p in parts)
            if jump is None or m < jump[0]:
                jump = (m, (float(np.median(spots[k - 1][0])) + float(np.median(spots[k][0]))) / 2)
    if jump and jump[0] < JUMP_WINS * bad:
        return "jump", jump[1]
    return "ratio", ratio


def read_lines(good, length=None):
    """What all matched lines together say: ("ratio", value), ("jump", when), or None if leaving out a single spot would
    change the answer. good: measured spots in the order of time; length: seconds from the first line to the last."""
    # in a short film some drifts are smaller than the noise: they can't be told from none at all
    ratios = [r for r in RATIOS if r == 1 or length is None or abs(r - 1) * length >= CONTRADICTION]
    spots = [(np.array([p for p, _ in w["pairs"]]), np.array([o for _, o in w["pairs"]])) for w in good]
    kind, value = _guess(spots, ratios)
    for i in range(len(spots)):
        k, v = _guess(spots[:i] + spots[i + 1:], ratios)
        if k != kind or (kind == "ratio" and v != value):
            return None
    return kind, value


def odd_ratio(good):
    """A steady drift at a ratio nobody knows: (offset, slope), only when the lines leave no doubt about it."""
    spots = [(np.array([p for p, _ in w["pairs"]]), np.array([o for _, o in w["pairs"]])) for w in good]

    def slope(some):
        return theil_sen(np.concatenate([t for t, _ in some]), np.concatenate([o for _, o in some]))[1]
    b = slope(spots)
    if abs(b) <= FPS_TOL or any(abs(slope(spots[:i] + spots[i + 1:]) - b) > max(FPS_TOL, abs(b) * .05) for i in range(len(spots))):
        return None
    bad, a = _fit(spots, 1 + b)
    return (a, b) if bad < FREE_WINS * min(_fit(spots, r)[0] for r in RATIOS) else None


# ------------------------------------------------------------------ the check

class Checker:
    """One sync check of one subtitle against one audio track."""

    def __init__(self, clip_fn, sub, sub_lang, audio_lang, duration, cfg, transcribe=None, vad=None, timing_only=False,
                 tolerance=None, strict=False, text_only=False):
        self.clip_fn = clip_fn                    # (start, length) -> float32 samples
        self.sub = sub
        self.cues = sub.speech_cues(strict=strict)
        self.tolerance = tolerance                # None: the configured one (at least 0.5s in timing mode)
        self.sub_lang = sub_lang
        self.audio_lang = audio_lang or ""
        self.duration = duration
        self.cfg = cfg
        self.transcribe = transcribe or (lambda smp, lang: asr.backend.transcribe(smp, cfg.model, language=lang))
        self.vad = vad or asr.backend.vad
        self.windows = []
        self.text_ok = False if timing_only else (True if not self.audio_lang else self.audio_lang == sub_lang)
        self.lang_votes = []
        self.text_only = text_only                # untagged audio: only words can prove it's the right track

    @property
    def tol(self):
        if self.tolerance:
            return float(self.tolerance)
        return self.cfg.tolerance if self.text_ok else max(0.5, self.cfg.tolerance)

    @property
    def limits(self):
        """(early, late): how far off a subtitle may be, in seconds, and still count as in sync."""
        if self.tolerance:
            return float(self.tolerance), float(self.tolerance)
        return float(self.cfg.accept_early), float(self.cfg.accept_late)

    @property
    def reach(self):
        """How far from its place a line may be in a film this long: the worst frame rate mix-up moves it by 4.3%."""
        return self.duration * 0.05 + 30

    def accepted(self, off):
        early, late = self.limits
        return -early <= off <= late

    @property
    def span(self):
        """How long it listens at one spot, in seconds."""
        return self.cfg.clip_seconds if self.text_ok else self.cfg.timing_seconds

    def measure(self, t0):
        """Measure the gap at one spot. Returns a window dict; 'status' is ok / nospeech / nomatch / unclear."""
        cfg = self.cfg
        length = self.span
        samples = self.clip_fn(t0, length)
        w = {"t": round(t0, 1), "at": t0, "len": length}
        if samples is None or samples.size < asr.SR * 2:
            return {**w, "status": "nospeech", "note": "couldn't read audio here"}
        length = samples.size / asr.SR
        regions = [(t0 + s, t0 + e) for s, e in self.vad(samples)]
        talk = sum(e - s for s, e in regions) / max(1.0, length)
        if talk < 0.15:
            return {**w, "status": "nospeech", "note": f"only {talk:.0%} talking (music, silence or effects)"}
        in_range = [c for c in self.cues if t0 - cfg.text_search <= c.start <= t0 + length + cfg.text_search]
        if self.text_ok:
            tr = self.transcribe(samples, languages.whisper_code(self.audio_lang) if self.audio_lang else None)
            want = languages.whisper_code(self.sub_lang)
            if not self.audio_lang and tr.language_prob >= 0.6:
                self.lang_votes.append(tr.language)
            if tr.language and want and tr.language != want and tr.language_prob >= 0.8 and not self.audio_lang:
                if self.text_only:
                    return {**w, "status": "unclear", "mode": "text", "note": f"the audio is in another language ({tr.language})"}
                # untagged audio turned out to be another language: switch to timing for the whole check
                self.text_ok = False
                return self.measure(t0)
            if any(s[3] < 0.6 for s in tr.segments) or tr.words:
                words = [type(x)(x.start + t0, x.end + t0, x.text, x.prob) for x in tr.words]
                spoken = [x for x in words if x.prob >= 0.3]
                if len(spoken) < 6:
                    return {**w, "status": "nospeech", "note": "too few clear words"}
                local = [c for c in in_range if t0 - cfg.text_search <= c.start <= t0 + length + cfg.text_search]
                pairs = match_text(spoken, local)
                res = window_offset_text(pairs, cfg.tolerance)
                if not res and self.reach > cfg.text_search:      # a wrong frame rate moves the lines of a long film by minutes
                    far = match_text(spoken, [c for c in self.cues if t0 - self.reach <= c.start <= t0 + length + self.reach])
                    res = window_offset_text(far, cfg.tolerance)
                    pairs = far if res else pairs       # single lines alike are found anywhere in a long film
                if res:
                    off, n, spread, keep = res
                    # the gap is measured where the matched lines are, not at the clip start
                    w["t"] = round(statistics.median(p for p, _ in keep), 1)
                    return {**w, "status": "ok", "mode": "text", "offset": round(off, 3), "n": n,
                            "pairs": [[round(p, 2), round(o, 3)] for p, o in keep],
                            "spread": round(spread, 3), "note": f"{n} lines matched"}
                near = [c for c in self.cues if t0 - 5 <= c.start <= t0 + length + 5]
                if len(spoken) >= 15 and len(near) >= 4 and len(pairs) <= 1:
                    return {**w, "status": "nomatch", "mode": "text",
                            "note": f"{len(spoken)} words spoken, {len(near)} subtitle lines here, none match"}
                return {**w, "status": "unclear", "mode": "text", "note": f"only {len(pairs)} line(s) matched"}
            return {**w, "status": "nospeech", "note": "Whisper heard no speech"}
        res = window_offset_timing(regions, self.cues, t0, length, cfg.timing_search)
        if not res and self.reach > cfg.timing_search:
            res = window_offset_timing(regions, self.cues, t0, length, self.reach)
        if res:
            off, z, agree, ratio = res
            # report the gap at the middle of the window, so spots compare like in text mode
            w["t"] = round(t0 + length / 2, 1)
            return {**w, "status": "ok", "mode": "timing", "offset": round(off, 3), "n": 0, "ratio": round(ratio, 5),
                    "z": round(z, 1), "note": f"speech/subtitle pattern fit {agree:.0%}"}
        return {**w, "status": "unclear", "mode": "timing", "note": "no clear fit between speech and subtitles"}

    def sample(self, n, phase=0.5):
        """Measure n spots, retrying elsewhere when a spot has no dialogue."""
        cfg = self.cfg
        edge = min(cfg.skip_edges, self.duration * 0.1)
        anc, lo, hi = anchors(self.duration, n, edge, phase)
        hi = max(lo, hi - self.span)
        dens = density(self.cues, self.duration, length=self.span)
        spacing = (hi - lo) / max(1, n)
        used, out = [w["t"] for w in self.windows], []
        for i, a in enumerate(anc, 1):
            if cfg.on_spot:
                cfg.on_spot(i, len(anc))
            tries = [a] + [a + d for d in (120, -120, 240)][:cfg.max_tries]
            missed = 0
            for k, near in enumerate(tries):
                t, v = best_spot(dens, near, min(60, spacing / 2), lo, hi, used=used)
                if t is None:
                    continue
                used.append(t)
                win = self.measure(t)
                win["try"] = k + 1
                out.append(win)
                missed += win["status"] == "nomatch"
                # in a long film at another speed, lines may be too far away to be told at one spot: one more try
                if win["status"] == "ok" or missed > (self.reach > cfg.text_search):
                    break
        self.windows += out
        return out

    def both_ends(self):
        """What is heard close to the beginning and to the end, which the ordinary spots leave out."""
        dens, out = density(self.cues, self.duration, length=self.span), []
        for lo, hi in ((0.0, .06), (.06, .14), (.86, .94), (.94, 1.0)):
            lo, hi = lo * self.duration, max(lo * self.duration + 5, hi * self.duration - self.span)
            t, v = best_spot(dens, (lo + hi) / 2, (hi - lo) / 2, max(0.0, lo), max(0.0, hi))
            if t is not None and v > 0:
                w = self.measure(t)
                w["end"] = True
                if w["status"] == "ok":
                    out.append(w)
        self.windows += out
        return out

    def seek_dialogue(self, most=8):
        """A film with little talking: the even spots found too few places. Go where the most lines are, anywhere in the
        film but away from the spots that worked, until there are enough of them."""
        edge = min(self.cfg.skip_edges, self.duration * 0.1)
        lo, hi = edge, self.duration - edge - self.span
        dens = density(self.cues, self.duration, length=self.span)
        apart = self.duration / 12
        for _ in range(most):
            good = [w["t"] for w in self.windows if w["status"] == "ok"]
            if len(good) >= self.cfg.clips:
                return
            best = None
            for k in np.argsort(-dens, kind="stable"):
                t = float(k) * 5
                if dens[k] <= 0:
                    break
                if lo <= t <= hi and all(abs(t + self.span / 2 - g) >= apart for g in good) and \
                        all(abs(t - w["at"]) >= self.span / 2 for w in self.windows):
                    best = t
                    break
            if best is None:
                return
            win = self.measure(best)
            win["sought"] = True
            self.windows.append(win)

    def run(self):
        return self.strange(self.judge())

    def strange(self, v):
        """v, unless two spots next to each other had talking that isn't in these subtitles at all: a few good spots elsewhere
        don't speak for that part."""
        if v["kind"] not in ("in_sync", "offset"):
            return v
        before = None
        for w in sorted((w for w in self.windows if w["status"] in ("ok", "nomatch")), key=lambda w: w["t"]):
            if w["status"] == "nomatch" and before and not self.in_rhythm(before, w, v["offset"] or 0.0):
                a, b = (f"{int(t // 60)}:{int(t % 60):02d}" for t in (before["t"], w["t"]))
                return {**verdict("review", f"Between {a} and {b} what is said isn't in these subtitles, although they match elsewhere. "
                                  "That part may be from another film or cut.", self), "strange": True, "around": w["t"]}
            before = w if w["status"] == "nomatch" else None
        return v

    def in_rhythm(self, a, b, offset):
        """Do people talk just when the lines between these two spots are shown? Then it's a scene in a foreign language, say, whose
        words nobody can compare, but whose times are right."""
        length = self.cfg.timing_seconds
        for t0 in ((a["at"] + b["at"] + b["len"] - length) / 2, a["at"] - length / 2, b["at"] - length / 2):
            t0 = max(0.0, min(t0, self.duration - length))
            samples = self.clip_fn(t0, length)
            if samples is None or samples.size < asr.SR * 2:
                continue
            res = window_offset_timing([(t0 + s, t0 + e) for s, e in self.vad(samples)], self.cues, t0, samples.size / asr.SR, self.cfg.timing_search)
            if res and abs(res[0] - offset) <= CONTRADICTION:
                return True
        return False

    def judge(self):
        if len(self.cues) < 10:
            return verdict("review", "This subtitle has too few dialogue lines to check.", self)
        self.sample(self.cfg.clips)
        if all(sum(w["status"] == s for w in self.windows) < self.cfg.min_clips for s in ("ok", "nomatch")):
            self.seek_dialogue()
        good = [w for w in self.windows if w["status"] == "ok"]
        nomatch = [w for w in self.windows if w["status"] == "nomatch"]
        tol = self.tol
        if len(nomatch) >= self.cfg.min_clips and len(good) <= 1:
            return verdict("mismatch", f"At {len(nomatch)} spots people are talking but none of it matches the "
                           "subtitle. It's probably for another episode, another cut, or another language.", self)
        if self.text_only and any("another language" in (w.get("note") or "") for w in self.windows):
            return verdict("review", "The audio track has no language tag and turned out to be in another language, so "
                           "it may be a voice-over. Nothing to compare the subtitle with for certain.", self)
        if len(good) < self.cfg.min_clips:
            n_ns = sum(1 for w in self.windows if w["status"] == "nospeech")
            return verdict("review", f"Only {len(good)} usable spot(s) out of {len(self.windows)} tried "
                           f"({n_ns} had no clear dialogue). Not enough to judge, so nothing was changed.", self)
        at = [w["t"] for w in good]
        if any(w.get("sought") for w in good) and max(at) - min(at) < 0.4 * self.duration:
            return verdict("review", f"The {len(good)} usable spots are all in one part of the film. They say nothing about "
                           "the rest, so nothing was changed.", self)
        v = self.classify(good, tol)
        if v["kind"] == "in_sync" or not self.text_ok:
            return self.enough(v)
        # Anything but a clean result: listen at more places, then read all the lines together.
        for phase in (0.0, 0.75):
            self.sample(self.cfg.clips, phase=phase)
            good = sorted((w for w in self.windows if w["status"] == "ok" and w.get("pairs") and not w.get("probe")), key=lambda w: w["t"])
            if len(good) < READ_SPOTS or not self.text_ok:
                return self.enough(self.classify([w for w in self.windows if w["status"] == "ok"], self.tol))
            v = self.classify_lines(good, tol)
            if v["kind"] != "unclear":
                break
        return v

    def enough(self, v):
        """Few spots or only the rhythm of speech: is that enough for a correction?"""
        at = [w["t"] for w in self.windows if w["status"] == "ok"]
        if v["kind"] in ("drift", "cut") and (independent(self.windows) < self.cfg.min_clips or max(at) - min(at) < 0.4 * self.duration):
            return {**v, "kind": "review", "detail": f"{v['detail']} But the usable spots are all in one part of the film, so it isn't certain."}
        if v["kind"] == "drift" and not v["fps"] and not isinstance(self, LineChecker) and abs(v["slope"]) * (max(at) - min(at)) < 5 * self.tol:
            return {**v, "kind": "review", "detail": f"{v['detail']} Measured too roughly to correct it by that."}
        if v["kind"] == "in_sync" and v["mode"] == "text" and len(at) >= 4:
            v["firm"] = True
        return v

    # -------------------------------------------------------------- reading the pattern
    def plainly_off(self, off):
        early, late = self.limits
        return off > late + PLAIN or off < -early - PLAIN

    def but_there(self, v, good):
        """v, unless a spot with several lines that agree says that part of the film would be off all the same."""
        for w in good:
            says = w["offset"] if v["kind"] == "in_sync" else w["offset"] - (moved_at(v, w["t"]) or 0.0)
            if len(w.get("pairs") or ()) >= 3 and w.get("spread", 0) <= .25 and self.plainly_off(says) and \
                    not (v["kind"] == "cut" and any(abs(w["t"] - x) < 120 for x in cut_times(v))):
                return verdict("review", f"Around {int(w['t'] // 60)}:{int(w['t'] % 60):02d} the gap is {w['offset']:+.2f}s, unlike in the rest "
                               f"of the film ({float(np.median([x['offset'] for x in good])):+.2f}s). That part may come from another cut.", self)
        return v

    def classify_lines(self, good, tol):
        good = list(good)
        v = self.read_all(good, tol)
        return self.but_there(v, good) if v["kind"] in ("in_sync",) + FIXABLE else v

    def read_all(self, good, tol):
        """The same, from every matched line of at least READ_SPOTS spots. Such a result is `firm`: words were heard."""
        ts, os_ = np.array([w["t"] for w in good]), np.array([w["offset"] for w in good])
        few = len(good) // 5         # spots that may be off: noise, a joke said by somebody else

        def firm(v):
            return {**v, "firm": True}
        def far(w, x):
            return abs(x) > APART and len(w["pairs"]) >= 3 and w.get("spread", 0) <= STRAY
        said = read_lines(good, self.cues[-1].start - self.cues[0].start)
        if said is None or said[0] == "ratio":
            b = said[1] - 1 if said else 0.0
            a = _fit([(np.array([p for p, _ in w["pairs"]]), np.array([o for _, o in w["pairs"]])) for w in good], 1 + b)[1]
            left = os_ - b * ts - a
            apart = [far(w, x) for x, w in zip(left, good)]
            if any(apart):
                parts, last = [], None
                for w, off in zip(good, apart):
                    if parts and off == last and abs(w["offset"] - parts[-1][-1]["offset"]) <= APART:
                        parts[-1].append(w)
                    else:
                        parts.append([w])
                    last = off
                astray = sum(abs(w["offset"] - statistics.median(x["offset"] for x in p)) > STRAY for p in parts for w in p)
                segs = self.find_cuts(good, tol, parts=parts) if 2 <= len(parts) <= 3 and astray <= few // 2 else None
                if segs:
                    return firm(verdict("cut", f"Subtitles were timed for a different cut: {len(segs)} parts "
                                        f"({', '.join('%+.1fs' % s['offset'] for s in segs)}).", self, segments=segs))
                w = good[apart.index(True)]
                return verdict("unclear", f"Around {int(w['t'] // 60)}:{int(w['t'] % 60):02d} the gap is {w['offset']:+.2f}s, unlike in the rest "
                               f"of the film ({float(np.median(os_)):+.2f}s). That part may come from another cut.", self)
            if said and (np.abs(left) > STRAY).sum() <= few:
                ends = [a + b * t for t in (self.cues[0].start, self.cues[-1].start)]
                off = float(np.median(os_))
                if all(map(self.accepted, ends)) and sum(not self.accepted(o) for o in os_) <= few:
                    worst = max(os_, key=abs)
                    return firm(verdict("in_sync", f"In sync: typically {off:+.2f}s, at most {worst:+.2f}s at {len(good)} spots.", self, offset=off))
                if b:
                    name = known_fps(b)[0]
                    return firm(verdict("drift", f"Subtitles drift from {a + b * ts.min():+.2f}s to {a + b * ts.max():+.2f}s "
                                        f"({fps_hint(b, (name, 1 + b))}).", self, offset=a, slope=b, fps=name))
                if not self.accepted(a):
                    return firm(verdict("offset", f"Subtitles are {abs(a):.2f}s {'late' if a > 0 else 'early'} all the way through.", self, offset=a))
        else:
            parts = [[w for w in good if (w["t"] < said[1]) == first] for first in (True, False)]
            mids = [statistics.median(o for w in p for _, o in w["pairs"]) for p in parts]
            gaps = [(w, w["offset"] - m) for p, m in zip(parts, mids) for w in p]
            if sum(abs(x) > STRAY for _, x in gaps) <= few and not any(far(w, x) for w, x in gaps):
                segs = self.find_cuts(good, tol, parts=parts)
                if segs:
                    return firm(verdict("cut", f"Subtitles were timed for a different cut: {len(segs)} parts "
                                        f"({', '.join('%+.1fs' % s['offset'] for s in segs)}).", self, segments=segs))
        odd = odd_ratio(good)
        if odd:
            a, b = odd
            if (np.abs(os_ - a - b * ts) > STRAY).sum() <= few:
                return firm(verdict("drift", f"Subtitles drift from {a + b * ts.min():+.2f}s to {a + b * ts.max():+.2f}s "
                                    f"({fps_hint(b)}).", self, offset=a, slope=b))
        if said:                           # it fits badly, but the same one every time: more than one jump?
            v = self.classify(good, tol)
            if v["kind"] == "cut" and len(v["segments"]) > 2:
                return firm(v)
        return verdict("unclear", f"The gap goes from {os_.min():+.2f}s to {os_.max():+.2f}s, and even {len(good)} spots don't "
                       "tell what kind of change would correct it.", self)

    def classify(self, good, tol):
        good = sorted(good, key=lambda w: w["t"])
        ts = np.array([w["t"] for w in good])
        os_ = np.array([w["offset"] for w in good])
        if all(self.accepted(o) for o in os_):
            return verdict("in_sync", f"In sync: within {np.abs(os_).max():.2f}s at all {len(good)} spots.", self,
                           offset=float(np.median(os_)))
        a, b = theil_sen(ts, os_)
        fps = known_fps(b)
        if one_step(ts, os_, a, b):
            segs = self.find_cuts(good, tol)
            if segs:
                return verdict("cut", f"Subtitles were timed for a different cut: {len(segs)} parts "
                               f"({', '.join('%+.1fs' % s['offset'] for s in segs)}).", self, segments=segs)
            return verdict("review", f"The gap goes from {os_[0]:+.2f}s to {os_[-1]:+.2f}s, more like in one step than steadily, "
                           "so it isn't certain what would correct it.", self)
        if fps and len(good) >= AUTO_MIN_SPOTS:
            # With the exact ratio taken out, what's left has to be as even as a subtitle that is in sync: a translation's
            # lines start a little earlier here and there by nature, so the limits are those, not `tol`.
            left = os_ - (fps[1] - 1) * ts
            off = float(np.median(left))
            if all(self.accepted(o - off) for o in left):
                a, b = off, fps[1] - 1
                return verdict("drift", f"Subtitles drift from {a + b * ts.min():+.2f}s to {a + b * ts.max():+.2f}s "
                               f"({fps_hint(b, fps)}).", self, offset=a, slope=b, fps=fps[0])
        resid = os_ - (a + b * ts)
        if np.all(np.abs(resid) <= tol):
            span = ts.max() - ts.min()
            if abs(b) * span <= tol or abs(b) <= FPS_TOL:
                off = float(np.median(os_))
                if np.any(np.abs(os_ - off) > tol):   # a ratio of 1 is never a framerate mix-up
                    return verdict("review", f"The gap changes slowly, from {os_[0]:+.2f}s to {os_[-1]:+.2f}s, but no "
                                   "framerate mix-up does that.", self)
                if self.accepted(off):   # moving it would only bring the same doubt along
                    return self.all_but_one(off, ts, os_)
                late = "late" if off > 0 else "early"
                return verdict("offset", f"Subtitles are {abs(off):.2f}s {late} all the way through.", self,
                               offset=off)
            pts = [pp for w in good for pp in w.get("pairs", [])]
            if len(pts) >= 8:  # text mode: fit every matched line, not just one number per spot
                a, b = theil_sen(np.array([p for p, _ in pts]), np.array([o for _, o in pts]))
            fps = known_fps(b)
            if fps:   # use the exact ratio: a measured one that's off by 0.0003 is 1.6s off after 90 minutes
                b = fps[1] - 1
                a = float(np.median(os_ - b * ts))
                if np.any(np.abs(os_ - (a + b * ts)) > tol):
                    fps = None
                    a, b = theil_sen(ts, os_)
            both = None if fps else self.both_at_once(ts, os_, tol)
            if both:
                return verdict("review", both, self)
            if not fps and os_.max() - os_.min() <= max(tol, CONTRADICTION):   # may be nothing but rough measuring
                return verdict("review", f"The gap changes slowly, from {os_[0]:+.2f}s to {os_[-1]:+.2f}s, but no "
                               "framerate mix-up does that.", self)
            return verdict("drift", f"Subtitles drift from {a + b * ts.min():+.2f}s to {a + b * ts.max():+.2f}s "
                           f"({fps_hint(b, fps)}).", self, offset=float(a), slope=float(b), fps=fps[0] if fps else None)
        segs = self.find_cuts(good, tol)
        if segs:
            desc = ", ".join(f"{s['offset']:+.1f}s" for s in segs)
            return verdict("cut", f"Subtitles were timed for a different cut: {len(segs)} parts ({desc}).", self,
                           segments=segs)
        if segs is not None:       # no jump that is certain
            off = float(np.median(os_))
            if self.accepted(off) and sum(not self.accepted(o) for o in os_) == 1:
                return self.all_but_one(off, ts, os_)
            if os_.max() - os_.min() <= 2 * tol:
                return verdict("review", f"The gap varies from {os_.min():+.2f}s to {os_.max():+.2f}s: too much to call it in "
                               "sync, too little for another cut.", self)
            return verdict("review", f"The gap jumps (from {os_.min():+.2f}s to {os_.max():+.2f}s), but a part of the film was "
                           "measured at one spot only, so it isn't certain.", self)
        kind = "unclear" if self.text_ok else "review"
        return verdict(kind, self.both_at_once(ts, os_, tol) or "The gaps don't follow a pattern that can be fixed by shifting or stretching.", self)

    def both_at_once(self, ts, os_, tol):
        """Do these few spots look like a known wrong speed and a different cut at once? Too few to correct anything by them, but it can
        be said. None: no, or not clearly."""
        if isinstance(self, LineChecker) or len(ts) < AUTO_MIN_SPOTS:
            return None
        for name, ratio in FPS:
            if abs(ratio - 1) * (ts.max() - ts.min()) < 10:       # so slow that rough spots can't tell it from the jumps
                continue
            left = os_ - (ratio - 1) * ts
            runs = np.split(left, np.flatnonzero(np.abs(np.diff(left)) > CONTRADICTION) + 1)
            if 2 <= len(runs) <= 3 and sum(x.size == 1 for x in runs) <= 1 and all(np.ptp(x) <= tol for x in runs):
                return (f"It looks like two faults at once: another speed ({name}) and a different cut of the film. That can only be corrected "
                        "by comparing with subtitles in another language that are in sync.")
        return None

    def all_but_one(self, off, ts, os_):
        """Which spot is beyond the limit, and what the limit is: a difference that is within it is no reason to worry."""
        early, late = self.limits
        o, t = max(((o, t) for o, t in zip(os_, ts) if not self.accepted(o)), key=lambda x: max(x[0] - late, -early - x[0]))
        return verdict("review", f"In sync at most spots ({off:+.2f}s), but {o:+.2f}s at {int(t // 60)}:{int(t % 60):02d}. "
                       f"The limit is {late if o > 0 else -early:+.2f}s.", self)

    def find_cuts(self, good, tol, max_parts=3, max_probes=5, parts=None):
        """Group spots into runs with the same gap; locate each jump by checking in between.
        None: no such runs. []: nothing certain, either because a run was seen at a single spot, which proves nothing,
        or because the steps are no bigger than two rough measurements may differ anyway."""
        step = max(tol, CONTRADICTION)
        if parts is None:
            parts = [[good[0]]]
            for w in good[1:]:
                if abs(w["offset"] - parts[-1][-1]["offset"]) <= step:
                    parts[-1].append(w)
                else:
                    parts.append([w])
            if len(parts) > max_parts:
                return None
            for p in parts:
                if max(x["offset"] for x in p) - min(x["offset"] for x in p) > tol * 2:
                    return None
            mids = [statistics.median(x["offset"] for x in p) for p in parts]
            if len(parts) < 2 or any(abs(a - b) <= step for a, b in zip(mids, mids[1:])):
                return []
        segs, seen = [], [len(p) for p in parts]
        for i, (left, right) in enumerate(zip(parts, parts[1:])):
            oa, ob = statistics.median(x["offset"] for x in left), statistics.median(x["offset"] for x in right)
            lo, hi = left[-1]["t"], right[0]["t"]
            probes = 0
            while hi - lo > 90 and probes < max_probes:
                mid = (lo + hi) / 2
                win = self.measure(mid)
                win["probe"] = True
                self.windows.append(win)
                probes += 1
                if win["status"] != "ok":
                    # no dialogue right there: nudge and keep going
                    lo_n = mid + 30 if mid + 30 < hi else lo
                    if lo_n == lo:
                        break
                    win2 = self.measure(lo_n)
                    win2["probe"] = True
                    self.windows.append(win2)
                    probes += 1
                    if win2["status"] != "ok":
                        break
                    win, mid = win2, lo_n
                if abs(win["offset"] - oa) <= tol:
                    lo = mid
                    seen[i] += 1
                elif abs(win["offset"] - ob) <= tol:
                    hi = mid
                    seen[i + 1] += 1
                else:
                    return None  # a third gap: more than a simple cut
            segs.append({"from": lo, "to": hi, "offset": oa, "next": ob})
        if min(seen) < 2:
            return []
        # where exactly is the jump? try every pause between lines in the uncertain stretch and keep the one
        # whose re-timed subtitles line up best with the speech actually heard there
        out = []
        all_cues = sorted(self.sub.cues, key=lambda c: c.start)
        for sg in segs:
            out.append({"until": round(self.locate_cut(sg, all_cues), 3), "offset": round(sg["offset"], 3)})
        out.append({"until": None, "offset": round(segs[-1]["next"], 3)})
        return out

    def locate_cut(self, sg, all_cues):
        oa, ob = sg["offset"], sg["next"]
        a, b = sorted((sg["from"] + oa, sg["to"] + ob))
        inside = [c for c in all_cues if a - 10 <= c.start <= b + 10]
        if len(inside) < 2:
            return (a + b) / 2
        cands = [(inside[i].end + inside[i + 1].start) / 2 for i in range(len(inside) - 1)]
        fallback = max((inside[i + 1].start - inside[i].end, cands[i]) for i in range(len(cands)))[1]
        t0 = max(0.0, min(sg["from"], sg["to"]) - 20)
        t1 = max(sg["from"], sg["to"]) + 20
        if t1 - t0 > 600:
            return fallback
        samples = self.clip_fn(t0, t1 - t0)
        if samples is None or samples.size < asr.SR * 5:
            return fallback
        regions = [(t0 + s, t0 + e) for s, e in self.vad(samples)]
        speech = 2 * asr.speech_mask(regions, t0, t1, HZ).astype(np.float32) - 1
        if (speech > 0).mean() < 0.1:
            return fallback
        sc = [c for c in self.cues if t0 - 60 <= c.start - min(oa, ob) and c.start - max(oa, ob) <= t1 + 60]
        best, best_score = fallback, None
        for x in cands:
            moved = [((c.start - (oa if c.start <= x else ob)), (c.end - (oa if c.start <= x else ob))) for c in sc]
            m = 2 * asr.speech_mask(moved, t0, t1, HZ).astype(np.float32) - 1
            score = float((m * speech).sum())
            if best_score is None or score > best_score:
                best, best_score = x, score
        return best


# ------------------------------------------------------------------ against another subtitle of the same file

def line_gap(ref, mine, t0, length, search, ratios=RATIOS):
    """How far `mine` (line start times) is from `ref` (those of a subtitle known to be in sync) around one spot.

    Lines aren't matched one to one: a translation often joins two lines or splits one. The gap is the shift at which
    the most line starts fall together, and it has to stand out clearly from every other shift and from chance.
    Returns (gap at the middle of the spot, starts together, starts compared) or None."""
    mid = t0 + length / 2
    a = ref[(ref >= t0) & (ref <= t0 + length)]
    if a.size < 8:
        return None
    best = None
    for r in ratios:
        moved = (mine - mid) / r + mid
        near = moved[(moved >= t0 - search) & (moved <= t0 + length + search)]
        if near.size < 8 or near.size * a.size > MOST_PAIRS:
            continue
        d = np.sort((near[:, None] - a[None, :]).ravel())
        d = d[np.abs(d) <= search]
        if d.size < 8:
            continue
        hits = np.searchsorted(d, d + 2 * TOGETHER, "right") - np.arange(d.size)   # pairs in [d, d + 2 * TOGETHER]
        k = int(np.argmax(hits))
        if best is None or hits[k] > best[0]:
            best = (int(hits[k]), d[k] + TOGETHER, d, hits, near, r, k)
    if best is None:
        return None
    n1, at, d, hits, near, r, k = best
    n = min(a.size, int(((near >= t0 + at) & (near <= t0 + length + at)).sum()))
    away = np.abs(d + TOGETHER - at) > 1.5
    n2 = int(hits[away].max()) if away.any() else 0
    chance = a.size * near.size / (length + 2 * search) * 2 * TOGETHER
    if n1 < 8 or n1 < 0.5 * n or n1 < 1.5 * n2 or (n1 - chance) / max(1.0, chance) ** 0.5 < 4:
        return None
    return float(np.median(d[k:k + n1])) * r, min(n1, n), n       # pairs were counted, a line can be in two; by number: identical times may sit exactly on the edge


SCAN = (60.0, 90.0)         # seconds in one stretch when the whole film is compared: short ones see more, long ones where few people talk
UNSEEN = 12                 # this many lines in a row that nothing speaks for: some two minutes of a film
STRANGE = 30, .1, .4        # ...and this many, this share of all, with this little in common (0: by chance, 1: like the rest): that part doesn't belong here
MOST_PAIRS = 4_000_000      # some 100 by 200 lines in a real film; every pair takes memory
CONTRADICTION = 0.6  # the audio and the other subtitle may differ by this much (seconds): both are measured roughly
SPEEDS = 1.0, 1.0422, .9595      # one near every known speed: over a stretch the rest is nothing
REACH = 60.0        # with the speed taken out, a part is at most this far (seconds) from its place
MIN_LINES = 20      # a part needs this many lines that fall together
MOST_LINES = 800    # more of them don't make its speed any more exact
TOGETHER = 0.3      # line starts this close (seconds) count as the same moment


class LineChecker(Checker):
    """Checks a subtitle against another one of the same file that is in sync, by when lines start. For translations
    where the audio alone can't decide. `ref_gap`: how far that other subtitle itself is from the speech."""

    def __init__(self, ref, ref_gap, sub, sub_lang, duration, cfg):
        span = max(60.0, min(240.0, (duration - 2 * min(cfg.skip_edges, duration * 0.1)) / 6))
        own = Config(clips=8, min_clips=4, clip_seconds=span, tolerance=cfg.tolerance, skip_edges=cfg.skip_edges,
                     timing_search=max(cfg.timing_search, duration * 0.05),    # 25 fps drifts away by 4%
                     accept_late=cfg.accept_late, accept_early=cfg.accept_early)
        ref_cues = ref.speech_cues()
        self.ref = np.unique([c.start for c in ref_cues])
        self.gap, self.probing, self._t0 = ref_gap, False, 0.0

        def clip(start, length):
            self._t0 = start
            return np.zeros(int(length * asr.SR), dtype=np.float32)

        def on_screen(samples):      # stands in for voice detection when the exact place of a cut is looked for
            n = samples.size / asr.SR
            return [(max(0.0, c.start - self._t0), min(n, c.end - self._t0)) for c in ref_cues
                    if c.end > self._t0 and c.start < self._t0 + n]
        super().__init__(clip, sub, sub_lang, "", duration, own, transcribe=None, vad=on_screen, timing_only=True)
        self.mine = np.unique([c.start for c in self.cues])

    @property
    def tol(self):
        return self.cfg.tolerance       # line starts are exact, unlike a speech pattern

    @property
    def span(self):
        return self.cfg.clip_seconds

    def measure(self, t0):
        length = self.span
        start = t0
        if self.probing:                # looking for a cut: a short stretch around this moment
            length = min(length, 120.0)
            start = max(0.0, t0 - length / 2)
        w = {"t": round(start + length / 2, 1), "at": t0, "len": length, "mode": "lines"}
        res = line_gap(self.ref, self.mine, start, length, self.cfg.timing_search)
        if res is None:
            return {**w, "status": "unclear", "note": "line starts don't fall together"}
        gap, n1, n = res
        return {**w, "status": "ok", "offset": round(gap + self.gap, 3), "n": n1, "note": f"{n1} of {n} line starts together"}

    def spoken(self, v):
        """When this subtitle's lines are said, if v is right about them."""
        t = self.mine
        if v["kind"] == "drift":
            return (t - v["offset"]) / (1 + v["slope"])
        if v["kind"] == "cut":
            return (t - np.array([next(x["offset"] for x in v["segments"] if x["until"] is None or s <= x["until"]) for s in t])) / speed_of(v)
        return t - (v["offset"] or 0.0)

    def scan(self, stretch):
        """[(time, how far off v's claim)] along the whole film, beginning and end included: comparing line starts costs no
        listening. self.there: the lines where v puts them, so even minutes of drift don't lead the search astray."""
        out = []
        for t in np.arange(0.0, max(1.0, self.duration - stretch / 2), stretch / 3):
            res = line_gap(self.ref - self.gap, self.there, float(t), stretch, 120.0)
            if res:
                out.append((float(t) + stretch / 2, res[0]))
        return out

    def elsewhere(self, v, heard=()):
        """v, unless some part of the film doesn't follow it: two neighbouring stretches that agree with each other say so, or
        the audio does (heard: its spots) and the lines there don't prove it wrong. The five or eight spots can miss such a part."""
        self.there = np.sort(self.spoken(v))
        self.scans = scans = [(stretch, self.scan(stretch)) for stretch in SCAN]
        cuts = cut_times(v)
        early, late = self.limits

        def off(t, rest):
            if any(abs(t - x) < SCAN[-1] for x in cuts):
                return False
            left = rest + (v["offset"] or 0.0) if v["kind"] == "in_sync" else rest
            return abs(rest) > STRAY and (left > late + PLAIN or left < -early - PLAIN)
        self.odd = any(off(t, x) for _, gaps in scans for t, x in gaps)
        places = []       # every part that is off: [when, how far]
        for stretch, (t, x), (t2, y) in ((s, a, b) for s, gaps in scans for a, b in zip(gaps, gaps[1:])):
            if off(t, x) and off(t2, y) and abs(x - y) <= TOGETHER and t2 - t <= stretch and not (
                    # far away: maybe only a scene with a similar rhythm, while the lines are where they should be
                    abs(x) > 30 and self.common(np.abs(self.there - (t + t2) / 2) <= stretch / 2) > .5):
                places.append(((t + t2) / 2, x))
        if not places:
            for w in heard:
                t = w["at"] + w["len"] / 2
                # half a minute away: the rhythm of speech was matched with another scene, that happens
                if w["status"] == "ok" and APART < abs(x := w["offset"] - moved_at(v, t)) < 30 and not \
                        any(abs(g) <= STRAY for s, gaps in scans for u, g in gaps if abs(u - t) <= s / 2):
                    places.append((t, x))
                    break
        alone = self.alone() if v["kind"] == "in_sync" else None
        if not places and not alone:
            return v
        found, runs = [], []
        for at, x in sorted(places):          # the same part was seen by several stretches: its middle is the best place to listen
            run = next((r for r in runs if at - r[-1][0] <= 2 * SCAN[-1] and abs(x - r[-1][1]) <= STRAY), None)
            if run:
                run.append((at, x))
            else:
                runs.append([(at, x)])
        for run in runs:
            at, x = run[len(run) // 2]
            rest = moved_at(v, at) or 0.0
            found.append({"at": at, "gap": x, "detail": f"Around {int(at // 60)}:{int(at % 60):02d} the gap is {x + rest:+.2f}s, unlike in the rest of the film "
                          f"({rest:+.2f}s). That part of one of the two subtitles may come from another cut."})
        if alone and not places:
            a, b = (f"{int(t // 60)}:{int(t % 60):02d}" for t in alone)
            found.append({"at": sum(alone) / 2, "gap": None, "detail": f"Between {a} and {b} the lines don't fall together, unlike in the rest of the film. "
                          "That part of one of the two subtitles may come from another cut."})
        return {**verdict("review", found[0]["detail"], self), "part": {**found[0], "places": found, "whole": v}}

    def unseen(self):
        """Is there a longer part of these subtitles for which no comparison speaks? Then a correction may be right, but it isn't
        certain: a scene could be hidden there that was in its place all along."""
        a, b = self.silent()
        return b - a >= UNSEEN

    def silent(self):
        """The longest run of lines that no stretch speaks for: (first, one after the last)."""
        seen = np.zeros(self.there.size, dtype=bool)
        for stretch, gaps in self.scans:
            for t, rest in gaps:
                if abs(rest) <= STRAY:
                    seen |= np.abs(self.there - t) <= stretch / 2
        most, start = (0, 0), 0
        for i, x in enumerate(seen):
            if x:
                start = i + 1
            elif i + 1 - start > most[1] - most[0]:
                most = (start, i + 1)
        return most

    def common(self, some):
        """What these lines have in common with the other subtitles where they are: 0 as much as by chance, 1 as much as the rest."""
        ref = self.ref - self.gap
        if not some.any() or some.all():
            return 1.0

        def near(t):
            i = np.clip(np.searchsorted(ref, t), 1, ref.size - 1)
            return float((np.minimum(np.abs(t - ref[i - 1]), np.abs(t - ref[i])) <= STRAY).mean())
        chance = statistics.mean(near(self.there[some] + x) for x in (-23, -17, -11, 11, 17, 23))
        return (near(self.there[some]) - chance) / max(.05, near(self.there[~some]) - chance)

    def alone(self):
        """A long run of lines that have no more to do with the other subtitles than chance would have it, as (from, to) in seconds,
        or None. A loose translation, too, can have a long run no stretch speaks for, but its lines are still close to theirs."""
        a, b = self.silent()
        many, share, common = STRANGE
        if b - a < max(many, share * self.there.size) or b - a == self.there.size:
            return None
        run = np.zeros(self.there.size, dtype=bool)
        run[a:b] = True
        # lines where the others have none at all contradict nothing: a scene in a foreign language, translated in the picture
        ref = self.ref - self.gap
        i = np.clip(np.searchsorted(ref, self.there), 1, ref.size - 1)
        run &= np.minimum(np.abs(self.there - ref[i - 1]), np.abs(self.there - ref[i])) <= 10
        if run.sum() < many or self.common(run) >= common:
            return None
        return float(self.there[a]), float(self.there[b - 1])

    def speed_and_parts(self):
        """Two faults at once: the subtitles run at another speed and were made for a different cut. A handful of spots can't tell
        them apart, all lines of the film can: within each part the gap grows evenly, between the parts it jumps.
        A known speed is taken as it is. One nobody knows (subtitles once stretched over the jumps) only counts when every part shows
        the same, whichever tenth of the lines is left out. Returns a verdict, or None when it isn't certain."""
        ref, best = self.ref - self.gap, None
        for base in SPEEDS:
            mine, gaps = self.mine / base, []
            for t in np.arange(0.0, max(1.0, self.duration - SCAN[-1] / 2), SCAN[-1] / 3):
                res = line_gap(ref, mine, float(t), SCAN[-1], REACH, (1.0,))
                if res:
                    gaps.append((float(t) + SCAN[-1] / 2, res[0] * base, res[1]))
            many = sum(n for _, _, n in gaps)
            if gaps and (best is None or many > best[0]):
                best = (many, base, gaps)
        if best is None:
            return None
        _, base, gaps = best
        runs = [[gaps[0]]]
        for g in gaps[1:]:
            if abs(g[1] - runs[-1][-1][1]) <= CONTRADICTION:
                runs[-1].append(g)
            else:
                runs.append([g])
        runs = [run for run in runs if len(run) > 1]      # a single stretch, right at a jump or by chance
        if not 2 <= len(runs) <= 3 or min(map(len, runs)) < 3:
            return None
        parts = []
        for run in runs:
            at, gap = (np.array(x) for x in list(zip(*run))[:2])
            a, b = theil_sen(at, gap)          # gap of the lines at self.mine / base
            for _ in range(2):
                said = (self.mine - a) / (base + b)
                some = (said >= at[0]) & (said <= at[-1])
                i = np.clip(np.searchsorted(ref, said[some]), 1, ref.size - 1)
                i -= np.abs(said[some] - ref[i - 1]) <= np.abs(said[some] - ref[i])
                near = np.abs(said[some] - ref[i]) <= TOGETHER
                x, y = ref[i][near], self.mine[some][near] - base * ref[i][near]
                if x.size < MIN_LINES:
                    return None
                b = even_slope([(x, y)])
                a = float(np.median(y - b * x))
            parts.append((x, y, b))
        slope = even_slope([(x, y) for x, y, _ in parts])
        fps = known_fps(base + slope - 1)
        ratio = fps[1] if fps else base + slope
        if abs(ratio - 1) <= FPS_TOL:             # the speed is right: what the spots said stays
            return None
        lasts = [float(np.ptp(x)) for x, _, _ in parts]
        if any(abs(base + b - ratio) * n > TOGETHER for (_, _, b), n in zip(parts, lasts)):
            return None
        if not fps:
            if sum(abs(b + base - 1) * n >= 2 * TOGETHER for (_, _, b), n in zip(parts, lasts)) < 2:
                return None
            every = np.sort(np.concatenate([x for x, _, _ in parts]))
            for lot in np.array_split(every, 10):
                rest = [(x[keep], y[keep]) for x, y, _ in parts for keep in ((x < lot[0]) | (x > lot[-1]),)]
                if abs(even_slope(rest) - slope) > FPS_TOL:
                    return None
        offs = [float(np.median(y + (base - ratio) * x)) for x, y, _ in parts]
        if any(abs(a - b) <= CONTRADICTION for a, b in zip(offs, offs[1:])):
            return None
        segs = [{"until": round(self.border(ref, ratio, *offs[i:i + 2], parts[i][0][-1], parts[i + 1][0][0]), 3), "offset": round(offs[i], 3)}
                for i in range(len(parts) - 1)] + [{"until": None, "offset": round(offs[-1], 3)}]
        what = fps[0] if fps else fps_hint(ratio - 1)
        return verdict("cut", f"Subtitles run at another speed ({what}) and were timed for a different cut: {len(segs)} parts "
                       f"({', '.join('%+.1fs' % s['offset'] for s in segs)}).", self, slope=ratio - 1, segments=segs, fps=fps and fps[0])

    def border(self, ref, ratio, before, after, lo, hi):
        """Where one part ends, in time of the subtitles: the pause between two lines that leaves the most of them, on both sides,
        where the other subtitles have theirs. Of equal ones the longest pause."""
        lo, hi = lo * ratio + before - 60, hi * ratio + after + 60
        lines = sorted((c.start, c.end) for c in self.sub.cues if lo <= c.start <= hi)
        if len(lines) < 2:
            return (lo + hi) / 2
        starts = np.array([a for a, _ in lines])

        def fits(off):
            t = (starts - off) / ratio
            i = np.clip(np.searchsorted(ref, t), 1, ref.size - 1)
            return np.maximum(0.0, 1 - np.minimum(np.abs(t - ref[i - 1]), np.abs(t - ref[i])) / TOGETHER)
        left, right = np.cumsum(fits(before)), np.cumsum(fits(after)[::-1])[::-1]
        k = max(range(1, len(lines)), key=lambda k: (round(left[k - 1] + right[k], 1), lines[k][0] - lines[k - 1][1]))
        return (max(lines[k - 1][0], min(lines[k - 1][1], lines[k][0])) + lines[k][0]) / 2

    def find_cuts(self, *a, **kw):
        self.probing = True
        try:
            return super().find_cuts(*a, **kw)
        finally:
            self.probing = False

    def run(self):
        if len(self.cues) < 10 or self.ref.size < 10:
            return verdict("review", "Too few dialogue lines to compare the two subtitles.", self)
        self.sample(self.cfg.clips)
        good = [w for w in self.windows if w["status"] == "ok"]
        if len(good) < self.cfg.min_clips:
            return verdict("review", f"The two subtitles line up at only {len(good)} of {len(self.windows)} spots: "
                           "one of them may be for another film or cut.", self)
        return self.classify(good, self.tol)


def same_times(a, b):
    """Do nearly all lines of two subtitles start at the very same moment? Then one was made from the other."""
    x, y = (np.unique([round(c.start, 2) for c in s.cues]) for s in (a, b))
    if min(x.size, y.size) < 20:
        return False
    near = np.abs(y[np.clip(np.searchsorted(y, x), 1, y.size - 1)] - x) <= .02
    near |= np.abs(y[np.clip(np.searchsorted(y, x) - 1, 0, y.size - 1)] - x) <= .02
    if np.convolve(~near, np.ones(12), "valid").max() > 6:       # the others all in one place: a part was moved, or comes from elsewhere
        return False
    return near.mean() >= .9 and abs(x.size - y.size) <= .1 * max(x.size, y.size)


def independent(windows):
    """How many of the good spots don't overlap: two that share most of their sound are one measurement."""
    n, end = 0, -1.0
    for w in sorted((w for w in windows if w["status"] == "ok"), key=lambda w: w["at"]):
        if w["at"] >= end:
            n, end = n + 1, w["at"] + w["len"] / 2
    return n


def compare(ref, ref_gap, sub, sub_lang, duration, cfg, heard=()):
    """Check `sub` against `ref`, another subtitle of the same file that is in sync. heard: what the audio said (its spots)."""
    c = LineChecker(ref, ref_gap, sub, sub_lang, duration, cfg)
    v = said = c.run()
    if v["kind"] in ("in_sync",) + FIXABLE:
        w = c.elsewhere(v, heard)
        if w["kind"] in FIXABLE and (c.odd or c.unseen()):       # a single stretch that says otherwise is no proof, but it's a doubt
            w["unseen"] = True
        if w["kind"] in ("in_sync", "offset", "drift") and not w.get("unseen"):      # a cut may hide a slow drift, too
            return w
        said = w
    both = c.speed_and_parts()
    if both:
        w = c.elsewhere(both, heard)
        if w["kind"] in FIXABLE:
            if c.odd or c.unseen():
                w["unseen"] = True
            if not w.get("unseen") or said["kind"] not in FIXABLE:
                return w
    if v["kind"] not in ("in_sync",) + FIXABLE:
        # a few spots that stand out may be a part that is off, seen from the rest of the film
        good = [w for w in c.windows if w["status"] == "ok"]
        most = statistics.median(w["offset"] for w in good) if good else 0.0
        rest = [w for w in good if abs(w["offset"] - most) <= STRAY]
        if c.cfg.min_clips <= len(rest) < len(good):
            whole = c.classify(rest, c.tol)
            if whole["kind"] in ("in_sync", "offset"):
                w = c.elsewhere(whole, heard)
                return w if w.get("part") else v
    return said


def speed_of(v):
    """Seconds of these subtitles per second of the film, for a verdict that they were made for a different cut."""
    return 1 + (v.get("slope") or 0.0)


def cut_times(v):
    """When its parts end, in time of the film."""
    return [(s["until"] - s["offset"]) / speed_of(v) for s in v["segments"] or () if s["until"] is not None]


def moved_at(v, t):
    """How far off verdict v says the subtitle is at second t, or None."""
    if v["kind"] in ("in_sync", "offset"):
        return v["offset"] or 0.0
    if v["kind"] == "drift":
        return v["offset"] + v["slope"] * t
    if v["kind"] == "cut":
        fast = speed_of(v)
        return next((s["offset"] + (fast - 1) * t for s in v["segments"] if s["until"] is None or t * fast + s["offset"] <= s["until"]), None)
    return None


def heard_words(windows):
    """The spots where words were heard, if there are enough of them to have a say."""
    said = [w for w in windows or () if w["status"] == "ok" and len(w.get("pairs") or ()) >= 3 and w.get("spread", 0) <= STRAY]
    return said if len(said) >= AUTO_MIN_SPOTS else []


def words_against(v, windows, accepted):
    """Would the correction v push lines away from the words that were heard? (spots that speak against it, spots) or None. windows: what
    the audio said; accepted: is a gap within the limits?"""
    said = heard_words(windows)
    if v["kind"] not in FIXABLE or not said:
        return None
    n = sum(not accepted(w["offset"] - (moved_at(v, w["t"]) or 0.0)) for w in said)
    return (n, len(said)) if n > len(said) // SPARE else None


def disagree(a, b):
    """Do two verdicts about the same subtitle contradict each other? One that couldn't decide contradicts nothing."""
    if a["kind"] not in ("in_sync",) + FIXABLE or b["kind"] not in ("in_sync",) + FIXABLE:
        return False
    ts = [w["t"] for v in (a, b) for w in v["windows"] if w["status"] == "ok"]
    gaps = sorted(abs(moved_at(a, t) - moved_at(b, t)) for t in ts)
    return gaps[int(len(gaps) * 0.75)] > CONTRADICTION


def one_step(ts, offs, a, b):
    """Do these spots look like one step rather than a steady drift? Each side of the step has to be seen twice."""
    if len(offs) < AUTO_MIN_SPOTS or abs(b) <= FPS_TOL:
        return False
    drift = np.abs(offs - a - b * ts).sum()
    step = min(sum(np.abs(p - np.median(p)).sum() for p in (offs[:k], offs[k:])) for k in range(2, len(offs) - 1))
    return drift > .1 * len(offs) and step <= STEP_WINS * drift


def theil_sen(x, y):
    if len(x) < 2:
        return float(np.median(y)), 0.0
    slopes = [(y[j] - y[i]) / (x[j] - x[i]) for i in range(len(x)) for j in range(i + 1, len(x)) if x[j] != x[i]]
    b = float(np.median(slopes)) if slopes else 0.0
    a = float(np.median(y - b * x))
    return a, b


def even_slope(parts):
    """The slope all these parts [(x, y)] have in common, whatever the jumps between them. Only lines well apart are compared."""
    slopes = []
    for x, y in parts:
        if x.size > MOST_LINES:         # every pair takes memory
            some = np.linspace(0, x.size - 1, MOST_LINES).astype(int)
            x, y = x[some], y[some]
        if x.size > 1:
            i, j = np.triu_indices(x.size, 1)
            dx = x[j] - x[i]
            far = dx > max(1.0, np.ptp(x) / 4)
            slopes.append((y[j] - y[i])[far] / dx[far])
    slopes = np.concatenate(slopes) if slopes else np.zeros(0)
    return float(np.median(slopes)) if slopes.size else 0.0


def known_fps(slope):
    """(name, exact ratio) of the framerate mix-up this drift comes from, or None."""
    r = 1 + slope
    if abs(r - 1) <= FPS_TOL:
        return None
    return next(((name, val) for name, val in FPS if abs(r - val) <= FPS_TOL), None)


def fps_hint(b, fps=None):
    if fps:
        return f"looks like a {fps[0]} framerate mismatch"
    return f"{b * 3600:+.1f}s per hour, no known framerate mismatch"


def auto_ok(v):
    """May this be fixed without asking? Only a small constant shift or a known framerate mix-up, seen at enough
    spots. Different cuts and odd ratios can be fixed too, but only when you press Fix."""
    spots = sum(1 for w in v.get("windows") or [] if w.get("status") == "ok")
    if spots < AUTO_MIN_SPOTS or v.get("ref"):   # ref: another subtitle decided, not the audio
        return False
    if v["kind"] == "offset":
        return abs(v["offset"]) <= AUTO_MAX_SHIFT
    return v["kind"] == "drift" and bool(v.get("fps"))


def sure(v):
    """May this be corrected together with others, by one click? Only what words were heard for, here or in the subtitle of
    another language it was compared with. Everything else is worth a look of its own."""
    return bool(v) and not v.get("unseen") and not v.get("refused") and bool(v.get("firm") or (v.get("ref") and v.get("strong"))) and auto_ok({**v, "ref": None})


def verdict(kind, detail, chk, offset=None, slope=None, segments=None, fps=None):
    modes = {w.get("mode") for w in chk.windows if w.get("status") == "ok"}
    return {"kind": kind, "detail": detail, "offset": offset, "slope": slope, "segments": segments, "fps": fps,
            "mode": "lines" if isinstance(chk, LineChecker) else "text" if modes == {"text"} else "timing" if modes == {"timing"} else
            ("mixed" if modes else ("text" if chk.text_ok else "timing")),
            "windows": chk.windows, "cues": len(chk.cues), "accept": list(chk.limits)}


FIXABLE = ("offset", "drift", "cut")


def apply_fix(sub, v):
    """A re-timed copy of sub according to verdict v."""
    new = sub.copy()
    if v["kind"] == "offset":
        o = v["offset"]
        return new.retime(lambda s, e: (s - o, e - o))
    if v["kind"] == "drift":
        a, b = v["offset"], v["slope"]
        return new.retime(lambda s, e: ((s - a) / (1 + b), (e - a) / (1 + b)))
    if v["kind"] == "cut":
        segs, fast = v["segments"], speed_of(v)

        def fn(s, e):
            o = next(x["offset"] for x in segs if x["until"] is None or s <= x["until"])
            return (s - o) / fast, (e - o) / fast
        return new.retime(fn)
    raise ValueError(f"can't fix a '{v['kind']}' result")


def check(clip_fn, sub, sub_lang, audio_lang, duration, cfg, **kw):
    return Checker(clip_fn, sub, sub_lang, audio_lang, duration, cfg, **kw).run()


class Ears:
    """Remembers what was heard at each spot, so measuring a second subtitle there costs next to nothing."""

    def __init__(self, clip_fn, transcribe, vad):
        self._clip, self._transcribe, self._vad, self._at, self._known = clip_fn, transcribe, vad, None, {}

    def _once(self, what, fn):
        key = (what, self._at)
        if key not in self._known:
            self._known[key] = fn()
        return self._known[key]

    def clip(self, start, length):
        self._at = (start, length)
        return self._once("clip", lambda: self._clip(start, length))

    def vad(self, samples):
        return self._once("vad", lambda: self._vad(samples))

    def transcribe(self, samples, lang):
        return self._once(("words", lang), lambda: self._transcribe(samples, lang))


def verify(clip_fn, sub, sub_lang, audio_lang, duration, cfg, before=None, make=None, **kw):
    """Re-check a fixed subtitle at fresh spots (not the ones the fix was worked out from).

    It has to be in sync there, and (before = the subtitle as it was) clearly better than before: measured at the
    same spots, the typical gap is at most half of what it was. One spot alone is rough, even when words are compared (some 0.2 s
    either way), so a few that say no aren't the last word: then it listens at more places and judges all of them together."""
    if make is None:
        ears = Ears(clip_fn, kw.pop("transcribe", None) or
                    (lambda smp, lang: asr.backend.transcribe(smp, cfg.model, language=lang)), kw.pop("vad", None) or asr.backend.vad)

        def make(s):
            return Checker(ears.clip, s, sub_lang, audio_lang, duration, cfg, transcribe=ears.transcribe, vad=ears.vad, **kw)
    c = make(sub)
    c.sample(max(3, c.cfg.min_clips), phase=0.25)
    c.sample(2, phase=0.8)
    v = confirmed(c, before, make)
    words = c.text_ok and not isinstance(c, LineChecker)
    if v["kind"] == "in_sync" or not words or sum(not c.accepted(w["offset"]) for w in heard_well(c)) > MORE_SPOTS // SPARE:
        return v
    c.sample(MORE_SPOTS, phase=0.4)
    good = heard_well(c)
    return confirmed(c, before, make, len(good) // SPARE) if c.text_ok and len(good) >= READ_SPOTS else v


MORE_SPOTS = 5           # listened to as well when the first five don't confirm a fix
SPARE = 5                # of so many spots one may be beyond the limits: as when a subtitle is measured (read_all)


def heard_well(c):
    return sorted((w for w in c.windows if w["status"] == "ok" and not w.get("end")), key=lambda w: w["t"])


def confirmed(c, before, make, few=0):
    """What the spots of c say of a fix. few: so many of them may be beyond the limits. Then the rest has to leave no doubt."""
    good = heard_well(c)
    if len(good) < 2:
        return verdict("review", "Couldn't confirm the fix (not enough dialogue at the check spots).", c)
    offs = [w["offset"] for w in good]
    middle = verdict("in_sync", "", c, offset=float(np.median(offs)))
    if sum(not c.accepted(o) for o in offs) > few:
        return verdict("unclear", "The re-timed subtitle still doesn't line up.", c)
    if few:
        said = read_lines(good, c.cues[-1].start - c.cues[0].start) if all(w.get("pairs") for w in good) else None
        if c.but_there(middle, good)["kind"] != "in_sync" or any(abs(o - middle["offset"]) > APART for o in offs) or said not in (None, ("ratio", 1.0)):
            return verdict("unclear", "The re-timed subtitle still doesn't line up.", c)
    if c.text_ok and not isinstance(c, LineChecker):       # a change of cut near the beginning or the end escapes the other spots
        ends = [w for w in c.windows if w["status"] == "ok" and w.get("end")] or c.both_ends()
        v = c.but_there(middle, ends)
        if v["kind"] != "in_sync":
            return v
    if before is not None:
        old = make(before)
        old.text_ok = c.text_ok
        pairs = []
        for w in good:
            o = old.measure(w["at"])
            if o["status"] == "ok" and abs(o["offset"] - w["offset"]) > MOVED:
                pairs.append((abs(o["offset"]), abs(w["offset"])))
        if not pairs:
            return verdict("review", "Couldn't compare the re-timed subtitle with the original one.", c)
        was, now = (float(np.median(x)) for x in zip(*pairs))
        if now > was * BETTER:
            return verdict("unclear", f"The re-timed subtitle isn't clearly better: typically {now:.2f}s off, "
                           f"{was:.2f}s before.", c)
    return verdict("in_sync", f"Confirmed at {len(good)} new spots.", c, offset=middle["offset"])
