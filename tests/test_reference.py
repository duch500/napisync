"""What subtitles are measured against (B3), framerate mix-ups (B9) and what may be fixed without asking (B15).

Run:  python -m tests.test_reference
"""
from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import sync

LEKTOR, ORIG = ("pol", 1, "Lektor"), ("eng", 0, "")
cues = T.talk(1500)
late = T.shifted(cues, 1.2)          # a voice-over: the same lines, read 1.2 s after the actors
settings.set("subtitle_language", "pol")
settings.set("dry_run", False)
settings.set("auto_fix", True)
n = 0


def run(tracks, speech, sub, original="English", lang="pol", heard="en", job="check"):
    """Check one film with these audio tracks and this subtitle; returns (file row, was the subtitle changed)."""
    global n
    n += 1
    settings.set("subtitle_language", lang)
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", tracks)
    T.write(f"{MEDIA}/{n}/F.{'pl' if lang == 'pol' else 'en'}.srt", sub)
    movie(n, video, original=original)
    run.speech = T.Speech(*speech)
    run.speech.lang = heard
    run.speech.install()
    T.engine_mod.media.probe = lambda p, real=PROBE: {**real(p), "duration": 1500}
    before = T.sums(f"{MEDIA}/{n}")
    engine.enqueue(job, "radarr", n)
    T.drain()
    after = T.sums(f"{MEDIA}/{n}")
    return state(n), any(after.get(k) != v for k, v in before.items())


PROBE = T.engine_mod.media.probe

# ------------------------------------------------------------------ voice-over
f, changed = run([LEKTOR, ORIG], [late, cues], cues)
check(f["status"] == "in_sync" and not changed, f"good subtitles, voice-over 1.2s late: left alone -> {f['status']}: {f['detail']}")
check(set(run.speech.used) == {1}, "only the original track was listened to")
f, changed = run([LEKTOR, ORIG], [late, cues], T.shifted(cues, 1.2))
check(f["status"] == "fixed" and abs(db.jload(f["verdict"])["offset"] - 1.2) < .2,
      f"subtitles timed to the voice-over are moved to the original -> {f['detail'][:90]}")
f, changed = run([LEKTOR], [late], cues)
check(f["status"] == "na" and not changed and not run.speech.used, f"Polish audio only: doesn't apply, nothing measured -> {f['detail']}")
f, changed = run([("und", 1, "")], [late], cues)
check(f["status"] == "review" and not changed, f"one untagged track, Polish subtitles: review -> {f['detail']}")
f, changed = run([LEKTOR], [late], cues, original="")
check(f["status"] == "na" and not changed and not run.speech.used, f"original language unknown, Polish track only: doesn't apply -> {f['detail']}")
f, changed = run([("pol", 1, "")], [cues], cues, original="Polish", heard="pl")
check(f["status"] == "na" and not run.speech.used, f"a Polish production needs no subtitles -> {f['status']}: {f['detail']}")
pick = T.engine_mod.Engine.reference_audio([{"lang": "pol", "default": True, "title": ""}], "pol", "pol")
check(len(pick[0]) == 1, "...but its Polish track would be a valid reference")
f, changed = run([("eng", 1, "Director's commentary"), ("eng", 0, "")], [T.talk(1500, 9), cues], cues, lang="eng")
check(f["status"] == "in_sync" and set(run.speech.used) == {1}, "a commentary track isn't the reference")
f, changed = run([LEKTOR, ORIG], [late, cues], cues, lang="eng")
check(f["status"] == "in_sync" and set(run.speech.used) == {1}, "English subtitles are checked too when there's a voice-over")
f, changed = run([("und", 1, "")], [cues], cues, lang="eng")
check(f["status"] == "in_sync", f"English film, one untagged track: Whisper hears English, so it counts -> {f['status']}")
f, changed = run([("und", 1, "")], [late], cues, lang="eng", heard="pl")
check(f["status"] == "review" and not changed, f"...and hears Polish, so it doesn't -> {f['detail']}")

# ------------------------------------------------------------------ what may be fixed on its own
drift = 24 / 23.976
f, changed = run([ORIG], [cues], T.shifted(cues, 0, drift))
v = db.jload(f["verdict"])
check(f["status"] == "fixed" and v["fps"] == "24 → 23.976 fps" and v["slope"] == drift - 1, f"a known framerate mix-up is fixed exactly -> {f['detail'][:110]}")
f, changed = run([ORIG], [cues], T.shifted(cues, 0, 1.006))
check(f["status"] == "out_of_sync" and not changed, f"an odd ratio waits for you -> {f['detail']}")
f, changed = run([ORIG], [cues], T.shifted(cues, 0, 1.006), job="fix_now")
check(f["status"] == "fixed", f"...and Fix still does it -> {f['status']}")
cut = [(a + 20 * (a > 700), b + 20 * (a > 700), t) for a, b, t in cues]
f, changed = run([ORIG], [cues], cut)
check(f["status"] == "out_of_sync" and db.jload(f["verdict"])["kind"] == "cut" and not changed, f"a different cut waits for you -> {f['detail']}")
f, changed = run([ORIG], [cues], cut, job="fix_now")
check(f["status"] == "fixed", f"...and Fix still does it -> {f['status']}")


def verdict(kind, spots, **kw):
    return {"kind": kind, "windows": [{"status": "ok"}] * spots + [{"status": "nospeech"}] * 3, **kw}


for want, v, what in ((True, verdict("offset", 4, offset=-30.0), "4 spots, 30s"), (False, verdict("offset", 3, offset=2.0), "3 spots"),
                      (False, verdict("offset", 5, offset=30.1), "more than 30s"), (True, verdict("drift", 4, fps="x"), "known ratio, 4 spots"),
                      (False, verdict("drift", 3, fps="x"), "known ratio, 3 spots"), (False, verdict("drift", 5, fps=None), "odd ratio"),
                      (False, verdict("cut", 5), "different cut"), (False, verdict("mismatch", 5), "not fixable")):
    check(sync.auto_ok(v) == want, f"fix without asking? {what}: {'yes' if want else 'no'}")

# ------------------------------------------------------------------ measurements from a real series (numbers only)
REAL = {
    "S01E01": [(403.3, -0.529), (1039.8, -1.119), (1621.3, -1.658), (1992.8, -2.132), (2554.3, -2.65)],
    "S01E02": [(525.2, 0.541), (1015.7, 0.949), (1601.1, 1.54), (2281.6, 2.322)],
    "S01E03": [(577.1, -0.15), (786.2, -0.09), (1330.3, 0.0), (1889.4, -0.05)],
    "S01E04": [(527.4, 0.01), (957.1, 0.09), (1666.9, 0.02)],
    "S01E06": [(413.2, -0.04), (959.7, 0.02), (1431.1, 0.02), (1942.6, -0.07)],
    "S02E01": [(472.6, -0.06), (867.7, -0.25), (1397.9, -0.09), (1868.0, -0.08)],
    "S02E02": [(431.9, -0.14), (935.6, -0.06), (1559.4, -0.15), (2023.2, -0.05)],
    "S02E03": [(442.3, 0.0), (1076.8, -0.02), (1606.3, -0.04), (2405.9, -0.02)],
    "S02E04": [(475.2, -0.06), (925.5, -0.08), (1475.9, -0.07), (2431.5, -0.07)],
    "S02E05": [(673.6, -0.02), (865.9, -0.09), (1343.2, -0.05), (1830.5, -0.03)],
    "S02E06": [(587.7, -0.2), (1173.0, -0.14), (1798.4, -0.02), (2643.7, -0.08)],
}
WANT = {"S01E01": "23.976 → 24 fps", "S01E02": "24 → 23.976 fps"}


def classify(points, tol=0.35):
    c = sync.Checker(None, T.engine_mod.subs.Subtitle("srt", []), "pol", "eng", 3000, sync.Config(tolerance=tol),
                     transcribe=1, vad=1, timing_only=True)
    c.windows = [{"t": t, "offset": o, "status": "ok", "mode": "timing"} for t, o in points]
    return c.classify(c.windows, tol)


for ep, pts in REAL.items():
    v = classify(pts)
    if ep in WANT:
        check(v["kind"] == "drift" and v["fps"] == WANT[ep] and sync.auto_ok(v), f"{ep}: {v['detail']}")
    else:
        check(v["kind"] == "in_sync", f"{ep}: {v['kind']}")
    for i in range(len(pts)):   # any one spot missing: the same answer, or at least never a wrong ratio
        v = classify(pts[:i] + pts[i + 1:])
        if (v["kind"] == "drift" and v["fps"] != WANT.get(ep)) or (ep not in WANT and v["kind"] != "in_sync"):
            check(False, f"{ep} without spot {i + 1}: {v['kind']} {v['fps']}")
slow = [(t, 0.00028 * t) for t in range(300, 6000, 900)]
v = classify(slow)
check(v["kind"] not in sync.FIXABLE, f"a ratio of 1 is never a framerate mix-up -> {v['kind']}: {v['detail']}")
near = [r for _, r in sync.FPS] + [1.0]
check(min(abs(a - b) for a in near for b in near if a != b) > 2 * sync.FPS_TOL, "no measured ratio can match two known ones")

T.done()
