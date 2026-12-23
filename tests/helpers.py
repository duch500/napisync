"""Shared by the fork's own tests: a made-up library, no Whisper model, no espeak-ng.

Speech is known from a script, so voice detection and Whisper are simulated; ffmpeg and file handling are real.
Import this before anything from app: it points the app at temporary folders.
"""
import hashlib
import json
import os
import random
import subprocess
import tempfile

# test_restart names both folders: its processes come one after another and share them
CFG = os.environ.get("NAPISYNC_TEST_CFG") or tempfile.mkdtemp(prefix="napisync-cfg-")
MEDIA = (os.environ.get("NAPISYNC_TEST_MEDIA") or tempfile.mkdtemp(prefix="napisync-media-")).replace("\\", "/")
os.environ.update(SUBARR_CONFIG=CFG, SUBARR_NO_WORKER="1", SUBARR_SEARCH_ROOTS=CFG)

import numpy as np  # noqa: E402

from app import asr, db, i18n, settings  # noqa: E402
from app import engine as engine_mod  # noqa: E402
from app.engine import engine  # noqa: E402
from tests import fixtures  # noqa: E402

SR = 16000
failures = 0


def check(cond, msg):
    global failures
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    failures += not cond
    return bool(cond)


def known(cond, bug, msg):
    """The right behaviour, not there yet because of a known bug. Fails once it is: then change it to check()."""
    if cond:
        return check(False, f"{bug} no longer happens, change known() to check(): {msg}")
    print(f"KNOWN {bug} {msg}", flush=True)
    return False


def done():
    print("ALL PASSED" if not failures else f"{failures} FAILED")
    raise SystemExit(1 if failures else 0)


def talk(seconds, seed=1):
    """A made-up dialogue: [(start, end, text)]."""
    rnd, t, out = random.Random(seed), 5.0, []
    for line in fixtures.sentences(1500, seed):
        d = 1.0 + len(line) * 0.04
        if t + d > seconds - 5:
            break
        out.append((t, t + d, line))
        t += d + rnd.choice([.4, .6, .8, 1, 1.5, 2, 3, 6])
    return out


class Speech:
    """What is said on each audio track of the file being checked: stands in for the audio, VAD and Whisper."""

    def __init__(self, *tracks):
        self.tracks, self.t0, self.n, self.used = tracks, 0.0, 0, []
        self.lang = "en"

    def install(self, duration=None):
        engine_mod.Engine.clip_fn = lambda _e, _local, n: self.clip(n)
        asr.backend.vad = self.vad
        asr.backend.transcribe = self.transcribe
        if duration:
            real = engine_mod.media.probe

            def probe(path):
                info = real(path)
                return {**info, "duration": duration} if info else None
            engine_mod.media.probe = probe
        return self

    def clip(self, n):
        def f(t0, length):
            engine.checkpoint()
            self.t0, self.n = t0, n
            self.used.append(n)
            return np.zeros(int(length * SR), dtype=np.float32)
        return f

    def vad(self, samples):
        length = samples.size / SR
        return [(max(0, a - self.t0), min(length, b - self.t0)) for a, b, _ in self.tracks[self.n]
                if b > self.t0 and a < self.t0 + length]

    def transcribe(self, samples, model=None, language=None, **_kw):
        tr = fixtures.fake_whisper(self.tracks[self.n], {"t0": self.t0})(samples, language)
        tr.language = language or self.lang
        return tr


def shifted(cues, by=0.0, ratio=1.0):
    return [(a * ratio + by, b * ratio + by, t) for a, b, t in cues]


def mkv(path, audio, subs=(), seconds=2):
    """A tiny video with silent audio tracks [(language, default, title)] and embedded subtitles [(language, cues)]."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s=64x36:r=1:d={seconds}"]
    for _ in audio:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=r=16000:cl=mono:d={seconds}"]
    for i, (_lang, cues) in enumerate(subs):
        p = os.path.join(CFG, f"sub{i}.srt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(fixtures.srt(cues))
        cmd += ["-i", p]
    for i in range(1 + len(audio) + len(subs)):
        cmd += ["-map", str(i)]
    for i, (lang, default, title) in enumerate(audio):
        cmd += [f"-metadata:s:a:{i}", f"language={lang}", f"-metadata:s:a:{i}", f"title={title}",
                f"-disposition:a:{i}", "default" if default else "0"]
    for i, (lang, _cues) in enumerate(subs):
        cmd += [f"-metadata:s:s:{i}", f"language={lang}"]
    subprocess.run([*cmd, "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-c:s", "srt", "-y", path], check=True)
    return path


def write(path, cues, encoding="utf-8"):
    """"@h" in a line becomes a leftover ASS code, \\h (the app's own writer would clean it away)."""
    with open(path, "wb") as f:
        f.write(fixtures.srt(cues).replace("@h", "\\h").encode(encoding))
    return path


def movie(n, path, original="English", enabled=1, status="unchecked", source=None, files=1):
    db.x("INSERT OR REPLACE INTO items (app, item_id, title, sort_title, path, meta, enabled, file_count) "
         "VALUES ('radarr',?,?,?,?,?,?,?)", (n, f"Film {n}", f"film {n}", os.path.dirname(path),
                                              json.dumps({"original_language": original}), enabled, files))
    db.x("DELETE FROM files WHERE app='radarr' AND file_id=?", (n,))
    db.x("INSERT OR REPLACE INTO files (app, file_id, item_id, label, path, status, source) VALUES "
         "('radarr',?,?,'Movie',?,?,?)", (n, n, path, status, json.dumps(source) if source else None))


def state(n):
    return db.q1("SELECT * FROM files WHERE app='radarr' AND file_id=?", (n,))


def shown(text):
    """A sentence from the database as the (Polish) pages show it."""
    return i18n.tr(text)


def sums(folder=MEDIA):
    """{path: SHA-256} of every file under a folder."""
    out = {}
    for d, _, names in os.walk(folder):
        for name in names:
            p = os.path.join(d, name)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder)] = hashlib.sha256(f.read()).hexdigest()
    return out


def drain(limit=200):
    """Run everything queued through the real job runner, whatever the schedule."""
    n = 0
    while engine.queue_size() and n < limit:
        engine.run_job(engine.take({lane: True for lane in engine.LANES}))
        n += 1
    return n


def login(client):
    from app import auth
    if not auth.has_user():
        auth.create_user("me", "password123")
    client.get("/login")
    token = client.cookies.get("subarr_csrf")
    client.post("/login", data={"csrf": token, "username": "me", "password": "password123"})
    return {"X-CSRF-Token": token}


settings.ensure_bootstrap()
settings.set("ui_language", "pl")     # most tests read the Polish pages; test_i18n checks the English ones
settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
settings.set("home_language", "pol")
settings.set("check_hours", "")      # tests run at any time of day; test_window sets its own hours
settings.set("quiet_hours", "")
settings.set("second_language", "")   # test_languages checks two
engine.media_changed = lambda *a: None
