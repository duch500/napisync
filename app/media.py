"""ffprobe/ffmpeg helpers: what's in a file, where its subtitles are, and pulling audio out for Whisper."""
import json
import logging
import os
import re
import subprocess
import tempfile
import threading

import numpy as np

from . import kept, languages, subs

log = logging.getLogger("subarr.media")

VIDEO_EXTS = (".mkv", ".mp4", ".m4v", ".avi", ".ts", ".m2ts", ".mov", ".wmv", ".webm")
SUB_EXTS = (".srt", ".ass", ".ssa", ".vtt")
TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}
IMAGE_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub", "pgssub", "vobsub"}
SDH_WORDS = re.compile(r"\b(sdh|cc|hi|hoh|hearing|deaf|closed caption)")
FLAG_WORDS = {"forced": "forced", "foreign": "forced", "sdh": "sdh", "hi": "sdh", "cc": "sdh", "default": "default"}
TMP_DIR = os.environ.get("SUBARR_TMP") or None
SR = 16000
NOTHING = np.zeros(0, dtype=np.float32)
SLOWEST = 20 * 1000 ** 2        # bytes a second: a NAS slower than this, or one asleep for good, isn't waited for
CLIP_WAIT = 90         # seconds for ffmpeg to read a short piece of sound; the disks may have to spin up first
LONGEST = 24 * 3600     # seconds: nothing in a library lasts longer, whatever its header says


MOST_SAID = 64 * 1024 * 1024       # bytes of answer from ffprobe: every packet of a long film is some 10 MB
_ENV = {k: v for k, v in os.environ.items() if k in ("PATH", "LD_LIBRARY_PATH", "LANG", "LC_ALL", "SYSTEMROOT")}


def _only_files(cmd):
    """Films come from strangers: one that is really a playlist must not make ffmpeg open anything else than files."""
    at = cmd.index("-i") if "-i" in cmd else 1
    return [*cmd[:at], "-protocol_whitelist", "file", *cmd[at:]]


def patience(path, least):
    """How long ffmpeg may read all of this film, in seconds: a 4K remux has 60-90 GB, and a home network brings some 100 MB a second."""
    try:
        return max(least, os.path.getsize(path) / SLOWEST)
    except OSError:
        return least


class CantRead(RuntimeError):
    """ffmpeg couldn't do it now. That says nothing about the subtitles."""


_going = {}         # {thread: the ffmpeg that reads sound for it}


def stop(thread):
    """The Stop button: nobody waits for that thread's ffmpeg any longer."""
    p = _going.get(thread)
    if p:
        p.kill()


def run(cmd, timeout=600, stoppable=False):
    """ffmpeg or ffprobe: without the app's environment (it has the keys), and with an end to what it may say."""
    p = subprocess.Popen(_only_files(cmd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=_ENV)
    late, said = threading.Event(), bytearray()

    def end():
        late.set()
        p.kill()

    def complaints():      # a damaged film can bring out millions of them: the last ones tell enough
        while data := p.stderr.read1(65536):
            said.extend(data)
            del said[:-65536]
    if stoppable:
        _going[threading.get_ident()] = p
    timer, reader = threading.Timer(timeout, end), threading.Thread(target=complaints, daemon=True)
    timer.start()
    reader.start()
    try:
        out = p.stdout.read(MOST_SAID + 1)
        if len(out) > MOST_SAID:
            p.kill()
            log.warning("%s said more than %s MB: stopped", cmd[0], MOST_SAID // 1024 // 1024)
            out = b""
        p.wait()
    finally:
        timer.cancel()
        _going.pop(threading.get_ident(), None)
        if p.poll() is None:
            p.kill()
            p.wait()
        reader.join(10)
        p.stdout.close()
        p.stderr.close()
    if late.is_set():
        raise subprocess.TimeoutExpired(cmd, timeout)
    return subprocess.CompletedProcess(cmd, p.returncode, out, bytes(said))


# ------------------------------------------------------------------ probing

def probe(path):
    """{'duration': s, 'audio': [...], 'subs': [...]} or None if the file can't be read."""
    if not path or not os.path.isfile(path):
        return None
    try:
        out = run(["ffprobe", "-v", "error", "-show_entries",
                   "format=duration:stream=index,codec_type,codec_name:stream_tags=language,title:"
                   "stream_disposition=default,forced,hearing_impaired",
                   "-of", "json", path], timeout=120)
        data = json.loads(out.stdout or b"{}")
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        log.warning("ffprobe failed for %s: %s", path, e)
        return None
    res = {"duration": float((data.get("format") or {}).get("duration") or 0), "audio": [], "subs": []}
    na = ns = 0
    for s in data.get("streams", []):
        tags = s.get("tags") or {}
        disp = s.get("disposition") or {}
        title = tags.get("title") or tags.get("TITLE") or ""
        lang = languages.canonical(tags.get("language") or tags.get("LANGUAGE") or "")
        if not languages.known(lang) and title:
            for word in re.split(r"[\s\-_()\[\].]+", title.lower()):
                if languages.known(word):
                    lang = languages.canonical(word)
                    break
        rec = {"index": s.get("index"), "lang": lang if languages.known(lang) else "", "title": title,
               "codec": s.get("codec_name") or "", "default": bool(disp.get("default"))}
        if s.get("codec_type") == "audio":
            rec["n"] = na
            na += 1
            res["audio"].append(rec)
        elif s.get("codec_type") == "subtitle":
            rec["n"] = ns
            ns += 1
            low = title.lower()
            rec["forced"] = bool(disp.get("forced")) or "forced" in low or "signs" in low
            rec["sdh"] = bool(disp.get("hearing_impaired")) or bool(SDH_WORDS.search(low))
            rec["text"] = rec["codec"] in TEXT_CODECS
            res["subs"].append(rec)
    return res


def readable_name(path):
    """False for a name that isn't valid UTF-8: it can't be stored in the database or shown."""
    try:
        path.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def sidecars(video_path):
    """Subtitle files next to the video: [{'path', 'lang', 'forced', 'sdh', 'fmt'}]."""
    folder, name = os.path.split(video_path)
    stem = os.path.splitext(name)[0]
    out = []
    try:
        entries = os.listdir(folder or ".")
    except OSError:
        return out
    longer = [s for s, ext in map(os.path.splitext, entries) if ext.lower() in VIDEO_EXTS and s != stem and s.startswith(stem)]
    longer = [s for s in longer if not all(t in FLAG_WORDS or languages.known(t) for t in re.split(r"[._ \-]+", s[len(stem):].lower()) if t)]      # Film.pl.mkv is the same film
    for f in sorted(entries):      # the order on disk must not decide anything
        low = f.lower()
        if not low.endswith(SUB_EXTS) or not f.startswith(stem):
            continue
        if any(f.startswith(s) and f[len(s):][:1] in tuple("._ -") for s in longer) or not os.path.isfile(os.path.join(folder, f)):
            continue  # "Alien - Covenant.en.srt" isn't for "Alien.mkv" when that film is there too; a pipe isn't a subtitle
        rest = f[len(stem):]
        if rest and rest[0] not in "._ -":
            continue  # "Show S01E01.srt" must not claim "Show S01E010.srt"
        tokens = [t for t in re.split(r"[._ \-]+", os.path.splitext(rest)[0].lower()) if t]
        lang, flags = "", set()
        for t in tokens:
            if t in FLAG_WORDS:
                flags.add(FLAG_WORDS[t])
            elif not lang and languages.known(t) and len(t) >= 2:
                lang = languages.canonical(t)
        if not lang:      # Bulgarian, Serbian...: not one of ours, but it does have a language
            lang = next((t for t in [t for t in tokens if t not in FLAG_WORDS][-2:] if languages.other(t)), "")
        out.append({"path": os.path.join(folder, f), "lang": lang, "forced": "forced" in flags,
                    "sdh": "sdh" in flags, "fmt": os.path.splitext(low)[1].lstrip("."),
                    "tags": tokens})
    return out


# ------------------------------------------------------------------ audio

def _read_wav(path):
    import wave
    with wave.open(path, "rb") as w:
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def audio(path, audio_n=0, start=None, length=None, strict=False):
    """Mono 16 kHz float32 samples of one audio track (all of it, or a clip). Empty array on failure; strict: CantRead.

    Decoded with ffmpeg so faster-whisper never needs PyAV (newer PyAV releases broke its decoder)."""
    with tempfile.TemporaryDirectory(dir=TMP_DIR) as tmp:
        wav = os.path.join(tmp, "a.wav")
        cmd = ["ffmpeg", "-nostdin", "-v", "error"]
        if start is not None:
            cmd += ["-ss", f"{max(0.0, start):.3f}"]
        if length is not None:
            cmd += ["-t", f"{length:.3f}"]
        cmd += ["-i", path, "-map", f"0:a:{audio_n}", "-vn", "-ac", "1", "-ar", str(SR), "-y", wav]
        try:
            r = run(cmd, timeout=1800 if length is None else CLIP_WAIT + length / 2, stoppable=True)
            why = r.stderr.decode(errors="replace")[-300:]
        except subprocess.TimeoutExpired:
            r, why = None, "it took too long"
        if not r or r.returncode != 0 or not os.path.isfile(wav):
            log.warning("audio extract failed (%s): %s", path, why)
            if strict:
                raise CantRead(why.strip().splitlines()[-1][-150:] if why.strip() else "ffmpeg")
            return np.zeros(0, dtype=np.float32)
        return _read_wav(wav)


# ------------------------------------------------------------------ embedded subtitles

def _read_subs(path, tracks):
    """{(n, fmt): bytes} of these tracks, all in one pass."""
    with tempfile.TemporaryDirectory(dir=TMP_DIR) as tmp:
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", path]
        outs = {(n, fmt): os.path.join(tmp, f"{n}.{fmt}") for n, fmt in tracks}
        for (n, _), out in outs.items():
            cmd += ["-map", f"0:s:{n}", "-y", out]
        r = run(cmd, timeout=patience(path, 1800))
        if r.returncode != 0:
            log.warning("subtitle extract failed (%s s:%s): %s", path, tracks, r.stderr.decode(errors="replace")[-300:])
            return {}
        got = {}
        for k, out in outs.items():
            if os.path.isfile(out):
                with open(out, "rb") as f:
                    got[k] = f.read(subs.MAX_BYTES + 1)      # one byte too many is enough to be refused
        return got


def extract_sub(path, sub_n, fmt, also=()):
    """Text of an embedded text subtitle track, converted to fmt ('srt' or 'ass'). None on failure.

    ffmpeg has to read the whole film for it, which takes minutes for a big one on a NAS. So `also`, the other tracks
    [(n, fmt)] that will be needed, are read in the same pass, and all of them are kept for next time (kept.py)."""
    want = (sub_n, fmt)
    data = kept.get(path, *want)
    if data is not None:
        return data
    tracks = [want] + [t for t in dict.fromkeys(also) if t != want][:7]
    got = _read_subs(path, tracks)
    if want not in got and len(tracks) > 1:      # one of the others may be to blame
        got = _read_subs(path, [want])
    for t, x in got.items():
        kept.put(path, *t, x)
    return got.get(want)


def picture_timings(path, sub_n):
    """When each picture of a PGS/VobSub track is shown: [(start, end)]. No OCR: only packet times.

    PGS shows a picture in one packet and clears it with a small "empty" packet; VobSub packets usually carry
    their own duration. All of the film is read for it, so the answer is kept for next time (kept.py). CantRead: it took too long."""
    known = kept.get(path, sub_n, "times")
    if known:
        try:
            return [(a, b) for a, b in json.loads(known)]
        except ValueError:
            pass
    try:
        out = run(["ffprobe", "-v", "error", "-select_streams", f"s:{sub_n}", "-show_entries",
                   "packet=pts_time,duration_time,size", "-of", "json", path], timeout=patience(path, 600))
        pk = json.loads(out.stdout or b"{}").get("packets", [])
    except subprocess.TimeoutExpired:
        raise CantRead("it took too long") from None
    except (OSError, ValueError):
        return []
    sets = {}
    for p in pk:
        try:
            t = round(float(p["pts_time"]), 3)
            d, size = float(p.get("duration_time") or 0), int(p.get("size") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        # some muxers store each PGS segment as its own packet: put a display set back together
        prev = sets.get(t, (0.0, 0))
        sets[t] = (max(prev[0], d), prev[1] + size)
    rows = sorted((t, d, size) for t, (d, size) in sets.items())
    cues = []
    for i, (t, dur, size) in enumerate(rows):
        if size < 100:
            continue  # a "clear the screen" packet
        end = t + dur if dur > 0 else (rows[i + 1][0] if i + 1 < len(rows) else t + 3)
        if 0.2 <= end - t <= 15:
            cues.append((t, end))
    if cues and out.returncode == 0:
        kept.put(path, sub_n, "times", json.dumps(cues).encode())
    return cues


def remove_sub_track(path, sub_n, dest):
    """Remux path into dest without subtitle track(s) sub_n (one number or a list). Nothing is re-encoded."""
    drop = []
    for n in ([sub_n] if isinstance(sub_n, int) else sub_n):
        drop += ["-map", f"-0:s:{int(n)}"]
    r = run(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0", *drop,
             "-c", "copy", "-map_metadata", "0", "-map_chapters", "0", "-y", dest], timeout=7200)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace")[-400:])
