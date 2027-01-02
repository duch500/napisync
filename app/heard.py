"""Everything that is said in a film, word by word with times: listened to once and kept (cache/heard).

The film itself is read once, in one go: its sound goes into a small file next to the database, and Whisper takes its time with that
one, so the disks with the library can sleep. Interrupted (the working hours end, a restart), it goes on where it stopped. What was
heard is kept under the number and the size of the film: a new name of the file or other subtitles don't cost another reading, and
any subtitles can be compared with it at once.

Only a cache: a deleted file is made again when it's needed."""
import gzip
import json
import logging
import os
import time

from . import asr, db, kept, media

log = logging.getLogger("subarr.heard")

PIECE = 120.0            # seconds listened to at once. All of an episode in one go can derail Whisper: 471 words instead of 2000
SPARE = 60.0             # this much longer, to find a pause to stop in
PAUSE = 0.35
POOR = 1.0               # fewer words than this per second of speech aren't believed: the better model tries again
MODEL, BETTER = "base", "small"   # MODEL: or TinyASR, when it is chosen (asr.engine_for)
KEEP_SOUND = 3 * 86400   # a sound file nobody came back to


def root():
    return os.path.join(db.CONFIG_DIR, "cache", "heard")


def _name(app, file_id, local, audio_n, lang):
    return os.path.join(root(), f"{app}-{int(file_id)}-{os.path.getsize(local)}-{int(audio_n)}-{lang or 'und'}")


def _write(path, data, pack=False):
    raw = json.dumps(data).encode()
    with open(path + ".tmp", "wb") as f:
        f.write(gzip.compress(raw, 6) if pack else raw)
    os.replace(path + ".tmp", path)


def _read(path):
    """None: not there, or half a file."""
    try:
        with (gzip.open if path.endswith(".gz") else open)(path, "rb") as f:
            return json.loads(f.read())
    except (OSError, ValueError, EOFError):
        return None


def known(app, file_id, local, audio_n, lang):
    """[[start, end, word, how sure]] if this film was listened to already. Reads nothing but its size."""
    try:
        got = _read(_name(app, file_id, local, audio_n, lang) + ".json.gz")
    except OSError:
        return None
    return got["words"] if isinstance(got, dict) and isinstance(got.get("words"), list) else None


def _take_sound(local, audio_n, dest, tracks):
    """The sound of the whole film as a small file, and in the same pass the subtitles inside it that will be needed."""
    part = dest + ".part.ogg"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", local, "-map", f"0:a:{int(audio_n)}", "-vn", "-af", "aresample=async=1:first_pts=0",
           "-ac", "1", "-ar", str(media.SR), "-c:a", "libopus", "-b:a", "32k", "-y", part]
    outs = {(n, fmt): f"{dest}.{n}.{fmt}" for n, fmt in tracks if kept.get(local, n, fmt) is None}
    for (n, _), out in outs.items():
        cmd += ["-map", f"0:s:{int(n)}", "-y", out]
    try:
        try:
            r = media.run(cmd, timeout=media.patience(local, 1800), stoppable=True)
        except OSError as e:
            raise media.CantRead(str(e)) from None
        except media.subprocess.TimeoutExpired:
            raise media.CantRead("it took too long") from None
        if r.returncode != 0 or not os.path.isfile(part) or not os.path.getsize(part):
            why = r.stderr.decode(errors="replace").strip().splitlines()
            raise media.CantRead(why[-1][-150:] if why else "ffmpeg")
        for (n, fmt), out in outs.items():
            if os.path.isfile(out):
                with open(out, "rb") as f:
                    kept.put(local, n, fmt, f.read(media.subs.MAX_BYTES + 1))
        os.replace(part, dest)
    finally:
        for p in (part, *outs.values()):
            if os.path.exists(p):
                os.remove(p)


def _piece(sound, at, end, language, transcribe, vad):
    """(words, where the next piece starts)"""
    samples = media.audio(sound, 0, at, min(PIECE + SPARE, end - at), strict=True)
    length = samples.size / media.SR
    if length < 1:
        return [], end
    talk = vad(samples)
    stop = length
    if at + length < end - 1:           # not the last one: stop in a pause, so that no word is cut in two
        pauses = [(a[1] + b[0]) / 2 for a, b in zip(talk, talk[1:]) if b[0] - a[1] >= PAUSE]
        stop = next((p for p in pauses if p >= PIECE), max((p for p in pauses if p > PIECE / 2), default=PIECE))
    said = sum(min(b, stop) - a for a, b in talk if a < stop)
    if said < .5:
        return [], at + stop
    best = []
    for model in (MODEL, BETTER):
        tr = transcribe(samples[:int(stop * media.SR)], model, language)
        words = [[round(at + w.start, 3), round(at + w.end, 3), w.text, round(w.prob, 2)] for w in tr.words]
        if len(words) >= len(best):
            best = words
        if said < 15 or len(words) >= POOR * said:
            break
    return best, at + stop


def hear(samples, model, language):
    """One piece. The second try (too few words) is always Whisper's, also when TinyASR is chosen for the first."""
    return asr.backend.transcribe(samples, model, language=language, engine="whisper" if model == BETTER else None)


def listen(app, file_id, local, audio_n, lang, duration, tracks=(), step=lambda done, of: None, transcribe=None, vad=None):
    """All words of the film. step(seconds done, seconds of) is called between pieces and may raise to stop: nothing is lost then."""
    words = known(app, file_id, local, audio_n, lang)
    if words is not None:
        return words
    transcribe = transcribe or hear
    vad = vad or asr.backend.vad
    os.makedirs(root(), exist_ok=True)
    name = _name(app, file_id, local, audio_n, lang)
    sound, going = name + ".ogg", name + ".going"
    if not kept.room():
        raise media.CantRead("there's no room for its sound")
    step(0, duration)
    if not os.path.isfile(sound):
        _take_sound(local, audio_n, sound, tracks)
    so_far = _read(going) or {"at": 0.0, "words": []}
    at, words = float(so_far["at"]), so_far["words"]
    language = media.languages.whisper_code(lang) if lang else None
    while at < duration - 1:
        step(at, duration)
        more, after = _piece(sound, at, duration, language, transcribe, vad)
        words += more
        at = max(after, at + 1)
        _write(going, {"at": at, "words": words})
    _write(name + ".json.gz", {"words": words, "duration": duration, "made": time.time()}, pack=True)
    for p in (sound, going):
        if os.path.exists(p):
            os.remove(p)
    return words


def prune():
    """What belongs to films that are gone, and sound nobody came back for."""
    try:
        there = list(os.scandir(root()))
    except OSError:
        return
    films = {f"{r['app']}-{r['file_id']}" for r in db.q("SELECT app, file_id FROM files")}
    for e in there:
        old = time.time() - e.stat().st_mtime
        if "-".join(e.name.split("-")[:2]) not in films and old > 7 * 86400 or not e.name.endswith(".json.gz") and old > KEEP_SOUND:
            try:
                os.remove(e.path)
            except OSError:
                pass
