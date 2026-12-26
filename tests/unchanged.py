"""Films, subtitles that are off in different ways, and counting what is listened to: for test_unchanged and test_unchanged_fix."""
import hashlib
import json
import os
import random

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import asr, content, results, sync
from app.main import app

settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
settings.set("dry_run", False)
EN, OTHER = T.talk(1300), T.talk(1300, 77)
PROBE = T.engine_mod.media.probe
FPS = 25 / 24
films, count, words = 0, {}, [0]
c = TestClient(app)
H = T.login(c)


def translated(cues, seed=5):
    rnd = random.Random(seed)
    return [(a + rnd.gauss(0, 0.08), b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(cues) if rnd.random() > 0.05]


def same_lines(cues):
    return [(a, b, f"Kwestia numer {i}") for i, (a, b, _) in enumerate(cues)]


def write(n, code, cues):
    T.write(f"{MEDIA}/{n}/F.{code}.srt", cues)


def film(**subs):
    global films
    films += 1
    video = T.mkv(f"{MEDIA}/{films}/F.mkv", [("eng", 1, "")])
    for code, cues in subs.items():
        write(films, code, cues)
    movie(films, video)
    return films


def films_so_far():
    return films


def hear(speech=EN):
    s = T.Speech(speech).install()
    real, words[0] = T.asr.backend.transcribe, 0

    def transcribe(*a, **k):
        words[0] += 1
        return real(*a, **k)
    T.asr.backend.transcribe = transcribe
    T.engine_mod.media.probe = lambda p: {**PROBE(p), "duration": 1300}
    return s


def run(job, n, *more, speech=EN):
    """(spots listened to, of those with words)"""
    s = hear(speech)
    engine.enqueue(job, "radarr", n, *more)
    T.drain()
    return len(s.used), words[0]


def found(n):
    """What a person and the next measurement would see of it."""
    out = {}
    for code, r in results.rows("radarr", n).items():
        v = db.jload(r["verdict"], {}) or {}
        out[code] = (r["status"], v.get("kind"), v.get("ref"), v.get("mode"), bool(v.get("firm")), sync.sure(v), round(v.get("offset") or 0, 2), round(1e4 * (v.get("slope") or 0), 1), r["detail"])
    return out


def scratch(n, job="check", *more, **kw):
    results.forget("radarr", file_ids=[n])
    return run(job, n, *more, **kw)


def texts(n):
    out = {}
    for name in sorted(os.listdir(f"{MEDIA}/{n}")):
        if name.endswith(".srt"):
            with open(f"{MEDIA}/{n}/{name}", "rb") as f:
                out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def jump(cues, by, at=.5):
    cut = 1300 * at
    return [(a + by * (a > cut), b + by * (a > cut), t) for a, b, t in cues]


def part(cues, by, a0, a1):
    return [(a + by * (a0 < a < a1), b + by * (a0 < a < a1), t) for a, b, t in cues]


KINDS = {"right": lambda x: x, "late": lambda x: T.shifted(x, 1.7), "slightly late": lambda x: T.shifted(x, .45), "speed": lambda x: T.shifted(x, 0, 24 / 23.976),
         "pal": lambda x: T.shifted(x, 0, FPS), "cut": lambda x: jump(x, 3.0), "a part": lambda x: part(x, 2.0, 500, 640), "another film": lambda x: T.shifted(OTHER, 0)}
