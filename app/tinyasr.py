"""TinyASR (Telegram, Apache-2.0): a small speech recognizer that checking can use in place of Whisper.

It runs only inside the Whisper process (app/asr_worker.py), so it is stopped with it when idle. The library and its models are
built into the image (/opt/tinyasr, see the Dockerfile); without them everything stays with Whisper.

Two things make its words fit what the rest of Napisync expects from Whisper (measured on 50 films, audyt-tinyasr/RAPORT.md):
- it ends a word a few hundredths of a second after the word starts, so every gap between words looks like a pause and every word
  like the start of a sentence (dense.beginnings): a word lasts until the next one begins, when that is within JOIN;
- its words come about LAG later than Whisper's, which subtitles were measured with until now.
Languages its models don't have go to Whisper (None from Engine.run)."""
import ctypes
import json
import os

import numpy as np

SR = 16000
LAG = 0.07       # seconds taken off every word
JOIN = 0.6       # a word lasts until the next one starts, if that starts within this many seconds of it
ENGINES = ("whisper", "tinyasr")


def folder():
    return os.environ.get("TINYASR_DIR", "/opt/tinyasr")


def packs():
    """Model files there: {"en-es-it-pt": path, ...}. A pack's name lists its languages."""
    d = os.path.join(folder(), "models")
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".tzf"))
    except OSError:
        return {}
    return {n[:-4]: os.path.join(d, n) for n in names}


def languages():
    """The languages the packs there can recognize (Whisper codes: "en", "pl", ...)."""
    return {code for name in packs() for code in name.split("-")}


def available():
    d = folder()
    return bool(packs()) and all(os.path.isfile(os.path.join(d, *p)) for p in (("libtinyasr.so",), ("models", "tinylid.bin"),
                                                                             ("models", "silero_vad.onnx")))


def shape(raw, lag=LAG, join=JOIN):
    """TinyASR's words ({"text", "start", "end"}) as Whisper's: (start, end, text, how sure). It says nothing about how sure it is."""
    raw = [w for w in raw if str(w.get("text", "")).strip()]
    out = []
    for i, w in enumerate(raw):
        start, end = float(w["start"]), float(w["end"])
        if i + 1 < len(raw) and float(raw[i + 1]["start"]) - start < join:
            end = max(end, float(raw[i + 1]["start"]))
        out.append((round(max(0.0, start - lag), 3), round(max(0.0, end - lag), 3), " " + str(w["text"]).strip(), 1.0))
    return out


def threads(setting=0):
    """As many as the CPU threads setting says; 0: what the container was given (OMP_NUM_THREADS), at most 4."""
    if int(setting or 0) > 0:
        return int(setting)
    try:
        n = int(os.environ.get("OMP_NUM_THREADS") or 0)
    except ValueError:
        n = 0
    return max(1, n or min(4, len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)))


class Engine:
    """The library with its models, loaded once per Whisper process."""

    def __init__(self, n_threads=2):
        d = folder()
        lib = ctypes.CDLL(os.path.join(d, "libtinyasr.so"))
        vp, cp, sz, u32, f32p = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)
        for name, res, args in (("tinyasr_load_file", vp, [cp, cp, cp, sz]), ("tinyasr_set_threads", None, [vp, u32]),
                                ("tinyasr_file_new", vp, [vp, cp, u32, cp, sz]), ("tinyasr_file_push", None, [vp, f32p, sz]),
                                ("tinyasr_file_finish", None, [vp]), ("tinyasr_file_next", cp, [vp]), ("tinyasr_file_free", None, [vp]),
                                ("tinyasr_lang_count", u32, [vp]), ("tinyasr_lang", cp, [vp, u32]),
                                ("tinylid_load", vp, [cp, sz]), ("tinylid_set_vad", ctypes.c_int32, [vp, cp, sz]),
                                ("tinylid_set_threads", None, [vp, u32]),
                                ("tinylid_detect", ctypes.c_int32, [vp, f32p, sz, cp, cp, sz, ctypes.POINTER(ctypes.c_float)])):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        self.lib, self.models = lib, {}
        vad = os.path.join(d, "models", "silero_vad.onnx")
        err = ctypes.create_string_buffer(512)
        for path in packs().values():
            m = lib.tinyasr_load_file(path.encode(), vad.encode(), err, 512)
            if not m:
                raise RuntimeError(f"TinyASR couldn't load {os.path.basename(path)}: {err.value.decode(errors='replace')}")
            lib.tinyasr_set_threads(m, int(n_threads))
            for i in range(lib.tinyasr_lang_count(m)):
                self.models.setdefault(lib.tinyasr_lang(m, i).decode().lower(), m)
        with open(os.path.join(d, "models", "tinylid.bin"), "rb") as f:
            blob = f.read()
        self.lid = lib.tinylid_load(blob, len(blob))
        with open(vad, "rb") as f:
            blob = f.read()
        if not self.lid or lib.tinylid_set_vad(self.lid, blob, len(blob)) != 0:
            raise RuntimeError("TinyASR couldn't load its language model")
        lib.tinylid_set_threads(self.lid, int(n_threads))

    def detect(self, a):
        """(language, how sure) among all languages tinylid knows, not only ours: Japanese must come out Japanese. (None, 0.0): no speech."""
        out, p = ctypes.create_string_buffer(32), ctypes.c_float(0.0)
        r = self.lib.tinylid_detect(self.lid, a.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), a.size, b"", out, 32, ctypes.byref(p))
        return (out.value.decode().lower(), float(p.value)) if r == 1 else (None, 0.0)

    def run(self, samples, language=None):
        """What Whisper's process answers for a transcription, or None when this language is for Whisper."""
        a = np.ascontiguousarray(samples, dtype=np.float32)
        sure = 1.0
        if not language:
            language, sure = self.detect(a)
            if language is None:
                return {"words": [], "segments": [], "language": "", "language_probability": 0.0, "engine": "tinyasr"}
        model = self.models.get(language.lower())
        if model is None:
            return None
        err = ctypes.create_string_buffer(512)
        f = self.lib.tinyasr_file_new(model, language.lower().encode(), 0, err, 512)
        if not f:
            raise RuntimeError(f"TinyASR: {err.value.decode(errors='replace')}")
        raw = []
        try:
            self.lib.tinyasr_file_push(f, a.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), a.size)
            self.lib.tinyasr_file_finish(f)
            while (j := self.lib.tinyasr_file_next(f)) is not None:
                raw.extend(json.loads(j))
        finally:
            self.lib.tinyasr_file_free(f)
        words = shape(raw)
        segments = [(0.0, a.size / SR, "".join(w[2] for w in words).strip(), 0.0)] if words else []
        return {"words": words, "segments": segments, "language": language.lower(), "language_probability": sure, "engine": "tinyasr"}
