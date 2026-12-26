"""Short clips for judging a subtitle by ear. The browser draws the subtitle on top, so a shift shows at once.

They lie in the app's own folder (clips/<app>-<file id>/) with the subtitle lines around each of them in meta.json, so
the pages never touch the library. They're only a cache: anything here may be deleted at any time.
"""
import json
import os
import re
import shutil
import time

from . import db, kept, media, settings, subs
from .words import say

LENGTH = 10      # seconds
COUNT = 5
AROUND = 40      # seconds of subtitle lines kept on both sides, so that you can shift them
_NAME = re.compile(r"(sonarr|radarr)-\d+")


def root():
    return os.path.join(db.CONFIG_DIR, "clips")


def folder(app, file_id):
    name = f"{app}-{int(file_id)}"
    if not _NAME.fullmatch(name):
        raise ValueError(name)
    return os.path.join(root(), name)


def path(app, file_id, n):
    return os.path.join(folder(app, file_id), f"{int(n)}.mp4")


def meta(app, file_id):
    """What there is for a file, None if there are no clips."""
    try:
        with open(os.path.join(folder(app, file_id), "meta.json"), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        return None
    return m if all(os.path.isfile(path(app, file_id, n)) for n in range(len(m.get("times") or []))) else None


def save(app, file_id, m):
    p = os.path.join(folder(app, file_id), "meta.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(m, f)
    os.replace(p + ".tmp", p)


def _densest(near):
    """The line with the most text in the seconds after it."""
    near = sorted(near, key=lambda c: c.start)
    size, best, end, text = [min(80, len(c.plain)) for c in near], None, 0, 0
    for i, c in enumerate(near):
        while end < len(near) and near[end].start < c.start + LENGTH - 2:
            text += size[end]
            end += 1
        if best is None or text > best[0]:
            best = (text, c)
        text -= size[i]
    return best and best[1]


def moments(cues, duration):
    """Where to cut: the densest dialogue near the start, the middle and the end. Seconds, in order."""
    if duration <= LENGTH * COUNT:
        return [0.0]
    out = []
    for k in range(COUNT):
        want = duration * (.06 + .88 * k / (COUNT - 1))
        near = [c for c in cues if abs(c.start - want) < duration * .07 and c.start < duration - LENGTH]
        at = _densest(near)
        t = min(max(0.0, at.start - 1.5 if at else want), duration - LENGTH)
        if not out or t >= out[-1] + LENGTH:
            out.append(round(t, 2))
    return out


def lines(sub, times):
    """The lines around each clip, in seconds from the start of the film: [[[start, end, text], ...], ...]"""
    return [[[round(c.start, 3), round(c.end, 3), subs.clean_text(c.plain)[:300]] for c in sub.cues
             if c.end > t - AROUND and c.start < t + LENGTH + AROUND and c.plain][:80] for t in times]


def cut(video, audio_n, t, dest):
    """Small and rough on purpose: only the subtitles matter, and a 4K film is hard work for a small processor. An HDR film looks pale here,
    but it isn't labelled as HDR, which browsers show in odd colours."""
    if not kept.room():
        raise RuntimeError(say("There isn't enough free space on the disk with Napisync's data."))
    tmp = dest + ".tmp"
    r = media.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-skip_loop_filter", "all", "-ss", f"{t:.3f}", "-t", str(LENGTH), "-i", video,
                   "-map", "0:V:0", "-map", f"0:a:{int(audio_n)}", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1",
                   "-vf", "scale=-2:'min(480,trunc(ih/2)*2)':flags=fast_bilinear,format=yuv420p,"
                   "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709", "-threads", "2", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "27", "-c:a", "aac", "-ac", "2", "-b:a", "96k", "-movflags", "+faststart",
                   "-f", "mp4", "-y", tmp], timeout=600)
    if r.returncode != 0 or not os.path.isfile(tmp) or not os.path.getsize(tmp):
        raise RuntimeError(say("Couldn't cut out the clip: ") + r.stderr.decode(errors="replace")[-200:])
    os.replace(tmp, dest)


def size(p):
    return sum(os.path.getsize(os.path.join(p, n)) for n in os.listdir(p))


def usage():
    """(films with clips, bytes)"""
    if not os.path.isdir(root()):
        return 0, 0
    all_ = [os.path.join(root(), n) for n in os.listdir(root()) if _NAME.fullmatch(n)]
    return len(all_), sum(size(p) for p in all_)


def prune(keep=None):
    """Too old, too many, or of a file that's gone. keep: the folder just made stays."""
    kept.prune(float(settings.get("clip_max_days") or 14))
    if not os.path.isdir(root()):
        return
    there = []
    for name in os.listdir(root()):
        p = os.path.join(root(), name)
        if not _NAME.fullmatch(name) or not os.path.isdir(p):
            continue
        app, file_id = name.split("-")
        old = time.time() - os.path.getmtime(p) > 86400 * float(settings.get("clip_max_days") or 14)
        if p != keep and (old or not db.q1("SELECT 1 FROM files WHERE app=? AND file_id=?", (app, int(file_id)))):
            shutil.rmtree(p, ignore_errors=True)
        else:
            there.append((p == keep, os.path.getmtime(p), size(p), p))
    room = float(settings.get("clip_max_mb") or 1024) * 1024 * 1024
    for newest, _, n, p in sorted(there, reverse=True):
        room -= n
        if room < 0 and not newest:
            shutil.rmtree(p, ignore_errors=True)


def clear():
    n, size_ = usage()
    shutil.rmtree(root(), ignore_errors=True)
    return n, size_
