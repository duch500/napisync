"""Closed captions (EIA-608/708) hidden in the picture of a film: finding them, and a copy of the film without them.

They travel in SEI messages of the H.264 stream, one per frame, that start with a fixed marker. Taking every SEI message out
(ffmpeg's filter_units=remove_types=6) also takes out the recovery points, and in a film with open GOPs those are what makes
seeking work. So the marker is renamed instead: players skip messages of an unknown kind, and every other byte of the film
stays what it was. The checksums Matroska may keep for a stretch of the film are worked out again.

Nothing here writes: the library is changed in writer.py only.
"""
import json
import subprocess
import zlib

from . import media
from .words import say

MARK = b"\xb5\x00\x31GA94\x03"       # ITU-T T.35, United States, ATSC, caption data
OTHER = b"\xb5\x00\x31XA94\x03"
PLACES, SECONDS = 4, 4
EBML, SEGMENT, CLUSTER = b"\x1a\x45\xdf\xa3", b"\x18\x53\x80\x67", b"\x1f\x43\xb6\x75"
MAX_CLUSTER = 128 * 1024 * 1024     # one is read into memory at a time; usually they're a few MB
CHUNK = 4 * 1024 * 1024


class NotSupported(RuntimeError):
    """This film can't be handled; the message says why."""


# ------------------------------------------------------------------ finding them

def places(duration):
    return [duration * (i + 0.5) / PLACES for i in range(PLACES)]


def _frames(path, t):
    """(frames looked at, frames with captions) in a few seconds from t."""
    out = media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", f"{t:.3f}%+{SECONDS}",
                     "-show_entries", "frame=pts_time:frame_side_data=side_data_type", "-of", "json", path], timeout=300)
    frames = json.loads(out.stdout or b"{}").get("frames") or []
    return len(frames), sum(any(s.get("side_data_type") == "ATSC A53 Part 4 Closed Captions" for s in f.get("side_data_list") or [])
                            for f in frames)


def find(path, duration, every=False, step=lambda: None):
    """Are there captions in the picture? None: it can't be told. The start of a film says nothing, so a few places are
    looked at; every: all of them, also after the first find."""
    seen, found = 0, False
    for t in places(duration):
        step()
        try:
            n, cc = _frames(path, t)
        except (ValueError, subprocess.TimeoutExpired):
            return None
        seen += n > 0
        found = found or cc > 0
        if found and not every:
            return True
    return found if seen and (found or seen == PLACES or duration < PLACES * SECONDS) else None


def why_not(path):
    """Why the captions of this film can't be taken out, or None."""
    if not path.lower().endswith(".mkv"):
        return say("Napisync cuts CC only out of MKV files.")
    out = media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", path], timeout=120)
    codec = (out.stdout or b"").decode("ascii", "replace").strip().strip(",")
    return None if codec == "h264" else say("Napisync cuts CC only out of H.264 video, and this one is {codec}.", codec=codec or 'nieznany kodek')


def pictures(path, t, n=12):
    """Checksums of the first frames after jumping to t: the same for two files that look and seek the same."""
    out = media.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-map", "0:v:0", "-frames:v", str(n), "-an", "-sn",
                     "-f", "framemd5", "-"], timeout=300)
    return [ln.split(b",")[-1].strip() for ln in out.stdout.splitlines() if ln and not ln.startswith(b"#")]


# ------------------------------------------------------------------ a copy without them

def _head(f):
    """One Matroska element: (its header as it is, id, size or None when it isn't known)."""
    a = f.read(1)
    if not a or not a[0]:
        raise NotSupported(say("the MKV file has a damaged structure"))
    ident = a + f.read(8 - a[0].bit_length())
    b = f.read(1)
    if not b or not b[0]:
        raise NotSupported(say("the MKV file has a damaged structure"))
    n = 8 - b[0].bit_length()
    size = b + f.read(n)
    if len(size) != n + 1:
        raise NotSupported(say("the MKV file is cut short"))
    v = int.from_bytes(size, "big") & ((1 << 7 * (n + 1)) - 1)
    return ident + size, ident, None if v == (1 << 7 * (n + 1)) - 1 else v


def _some(f, n):
    while n > 0:
        data = f.read(min(CHUNK, n))
        if not data:
            raise NotSupported(say("the MKV file is cut short"))
        n -= len(data)
        yield data, 0


def renamed(data):
    """The contents of one cluster with the marker renamed and its checksum put right: (bytes, how many markers)."""
    n = data.count(MARK)
    if not n:
        return data, 0
    data = data.replace(MARK, OTHER)
    if data[:2] == b"\xbf\x84":       # CRC-32 of everything after it
        data = data[:2] + zlib.crc32(memoryview(data)[6:]).to_bytes(4, "little") + data[6:]
    return data, n


def without(f, size):
    """The film in pieces, exactly as long as it was: (bytes, markers renamed in them)."""
    raw, ident, n = _head(f)
    if ident != EBML or n is None:
        raise NotSupported(say("this is not an MKV file"))
    yield raw, 0
    yield from _some(f, n)
    raw, ident, n = _head(f)
    if ident != SEGMENT:
        raise NotSupported(say("the MKV file has an unusual structure"))
    yield raw, 0
    end = size if n is None else f.tell() + n
    if end > size:
        raise NotSupported(say("the MKV file is cut short"))
    while f.tell() < end:
        raw, ident, n = _head(f)
        if n is None or f.tell() + n > end:
            raise NotSupported(say("the MKV file has an unusual structure"))
        yield raw, 0
        if ident != CLUSTER:
            yield from _some(f, n)
        elif n > MAX_CLUSTER:
            raise NotSupported(say("the MKV file has unusually large blocks"))
        else:
            data = f.read(n)
            if len(data) != n:
                raise NotSupported(say("the MKV file is cut short"))
            yield renamed(data)
    yield from _some(f, size - f.tell())
