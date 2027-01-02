"""TinyASR as the engine for checking: its words made to look like Whisper's, who listens when, and that choosing it
changes no result already there.  Run: python -m tests.test_tinyasr

The library itself isn't needed: the Whisper process is simulated (SUBARR_FAKE_WHISPER), and TinyASR's folder holds empty files."""
import os
import tempfile

TINY = tempfile.mkdtemp(prefix="napisync-tinyasr-")
os.makedirs(os.path.join(TINY, "models"))
for name in ("libtinyasr.so", "models/en-es-it-pt.tzf", "models/pl-cs-sk.tzf", "models/tinylid.bin", "models/silero_vad.onnx"):
    open(os.path.join(TINY, name), "wb").close()
os.environ.update(TINYASR_DIR=TINY, SUBARR_FAKE_WHISPER="1")

from tests.helpers import MEDIA, check, done, engine, engine_mod, movie, state  # noqa: E402

import numpy as np  # noqa: E402

from app import asr, dense, heard, settings, tinyasr  # noqa: E402

# ------------------------------------------------------------------ its words, as Whisper's

# two sentences, a word every 0.3 s, each closed 0.04 s after it starts (as TinyASR does), a pause of 2 s between them
raw, t = [], 10.0
for sentence in (["Our", "whole", "universe", "was", "in", "a", "hot", "dense", "state."], ["Then", "nearly", "fourteen", "billion", "years", "ago."]):
    for w in sentence:
        raw.append({"text": w, "start": round(t, 3), "end": round(t + .04, 3)})
        t += .3
    t += 2.0
as_is = [(w["start"], w["end"], " " + w["text"], 1.0) for w in raw]
starts_raw = sum(1 for _, weight in dense.beginnings(as_is) if weight == 1.0)
check(starts_raw >= len(raw) - 1, f"the bug, reproduced: with TinyASR's own word ends nearly every word starts a sentence ({starts_raw} of {len(raw)})")
words = tinyasr.shape(raw)
starts = [round(s + tinyasr.LAG, 3) for s, weight in dense.beginnings(words) if weight == 1.0]
check(starts == [10.0, round(10.0 + 9 * .3 + 2.0, 3)], f"made like Whisper's, only the two sentences start somewhere: {starts}")
check(all(abs(w[1] - (n[0])) < 1e-9 for w, n in zip(words, words[1:]) if n[0] - w[0] < tinyasr.JOIN),
      "a word lasts until the next one starts")
check(abs(words[8][1] - (raw[8]["end"] - tinyasr.LAG)) < 1e-6, "but not over a pause (2 s): there it ends where TinyASR says")
check(abs(words[0][0] - (10.0 - tinyasr.LAG)) < 1e-6 and tinyasr.LAG == 0.07, "every word 0.07 s earlier: TinyASR hears words later than Whisper")
check(tinyasr.shape([{"text": "a", "start": 0.03, "end": 0.05}])[0][:2] == (0.0, 0.0), "never before the start of the sound")
check(tinyasr.shape([{"text": " ", "start": 1, "end": 2}, {"text": "hello", "start": 3, "end": 3.1}]) == [(2.93, 3.03, " hello", 1.0)],
      "empty words are left out; text as Whisper gives it, with a space in front; sure: 1.0 (it doesn't say)")

# ------------------------------------------------------------------ is it there, which languages

check(tinyasr.available() and tinyasr.languages() == {"en", "es", "it", "pt", "pl", "cs", "sk"}, "its languages come from the names of the model files")
os.remove(os.path.join(TINY, "models", "tinylid.bin"))
check(not tinyasr.available(), "without the language model it isn't there")
open(os.path.join(TINY, "models", "tinylid.bin"), "wb").close()
os.environ["OMP_NUM_THREADS"] = "2"
check(tinyasr.threads(0) == 2 and tinyasr.threads(3) == 3, "threads: the CPU threads setting, else what the container was given")

# ------------------------------------------------------------------ who listens

check(settings.get("speech_engine") == "whisper" and asr.engine_for() == "whisper", "Whisper unless TinyASR is chosen")
settings.set("speech_engine", "tinyasr")
check(asr.engine_for() == "tinyasr", "TinyASR, when chosen, checks")
check(asr.engine_for(full=True) == "whisper", "writing whole subtitles stays with Whisper")
check(asr.engine_for(task="translate") == "whisper", "translating stays with Whisper")
check(asr.engine_for(hotwords="Sheldon") == "whisper", "names to spell stay with Whisper")
check(asr.engine_for(engine="whisper") == "whisper", "Whisper when asked for by name")
os.rename(os.path.join(TINY, "libtinyasr.so"), os.path.join(TINY, "gone"))
check(asr.engine_for() == "whisper", "chosen, but not in the image (the one for NVIDIA cards): Whisper")
os.rename(os.path.join(TINY, "gone"), os.path.join(TINY, "libtinyasr.so"))

second = []
real = asr.backend.transcribe
asr.backend.transcribe = lambda smp, model, language=None, engine=None, **kw: second.append((model, engine)) or real(smp, model, language=language, engine=engine, **kw)
heard.hear(np.zeros(16000, dtype=np.float32), heard.MODEL, "en")
heard.hear(np.zeros(16000, dtype=np.float32), heard.BETTER, "en")
asr.backend.transcribe = real
check(second == [("base", None), ("small", "whisper")], f"a whole film: the first try as chosen, the second (too few words) Whisper small {second}")

# the Whisper process answers for both: TinyASR, or Whisper for what TinyASR doesn't know
one = np.zeros(16000 * 3, dtype=np.float32)
r = asr.backend.transcribe(one, "small", language="en")
check(r.engine == "tinyasr" and r.language == "en", f"English: TinyASR ({r.engine})")
r = asr.backend.transcribe(one, "small", language="pl")
check(r.engine == "tinyasr", "Polish: TinyASR")
r = asr.backend.transcribe(one, "small", language="ja")
check(r.engine == "whisper", f"Japanese: Whisper, with the model for checking ({r.engine})")
os.environ["SUBARR_FAKE_TINYASR_HEARS"] = "ja"
asr.backend._stop("test")       # the process reads its environment when it starts
r = asr.backend.transcribe(one, "small")
check(r.engine == "whisper", "audio without a language that turns out Japanese: Whisper")
r = asr.backend.transcribe(one, "small", full=True, language="en")
check(r.engine == "whisper", "generating: Whisper")
ok, said = asr.selftest()
check(ok, f"diagnostics still work: {said}")
asr.backend._stop("test")

# ------------------------------------------------------------------ results already there stay

p = os.path.join(MEDIA, "Film 1", "film.mkv")
os.makedirs(os.path.dirname(p), exist_ok=True)
open(p, "wb").close()
movie(1, p)
item = engine_mod.db.q1("SELECT * FROM items WHERE app='radarr' AND item_id=1")
settings.set("speech_engine", "whisper")
before = engine.how("radarr", state(1), item), engine_mod.cfg().model
settings.set("speech_engine", "tinyasr")
after = engine.how("radarr", state(1), item), engine_mod.cfg().model
check(before == after, f"choosing TinyASR leaves every result valid: nothing is checked again for it {before} {after}")

done()
