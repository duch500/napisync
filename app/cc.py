"""Closed captions (EIA-608/708) hidden in the picture of a film: finding them, and a copy of the film without them.

They travel in SEI messages of the H.264 stream, one per frame, that start with a fixed marker. Taking every SEI message out
(ffmpeg's filter_units=remove_types=6) also takes out the recovery points, and in a film with open GOPs those are what makes
seeking work. So the marker is renamed instead: players skip messages of an unknown kind, and every other byte of the film
stays what it was. The checksums Matroska may keep for a stretch of the film are worked out again.

Nothing here writes: the library is changed in writer.py only.
"""
import json
import re
import subprocess
import zlib

from . import content, media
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


# ------------------------------------------------------------------ in which language

# There's no label that can be relied on, so the text itself has to tell. The older kind (608) is read, which films carry for
# old television sets even when they have the newer one (708), too. It has two fields with two channels each: CC1 to CC4.
READ = 60               # seconds read at one place, and at most as many places as are looked at to find them
ENOUGH = 40             # words
NAL = {"h264": (6, 1, lambda b: b & 31), "hevc": (39, 2, lambda b: b >> 1 & 63)}      # the unit with messages, its header's length
_ACCENTED = {**dict(zip(b"\x2a\x5c\x5e\x5f\x60\x7b\x7c\x7d\x7e", "áéí\u00f3úç÷Ññ")), 0x7f: " ", 0x27: "'"}
_SPECIAL = "®°½¿™¢£♪à èâêîôû"
_MORE = ("ÁÉ\u00d3ÚÜü'¡*'—©℠•\"\"ÀÂÇÈÊËëÎÏïÔÙùÛ«»", "ÃãÍÌìÒòÕõ{}\\^_|~ÄäÖöß¥¤│ÅåØø┌┐└┘")
_WORDS = {"eng": content._ENGLISH | set("i a to in he she my me do for on but be all just can no here know get don there so if like out up about right got go".split()),
          **content._OWN}


class Channels:
    """Puts together the text of CC1 to CC4 from pairs of bytes. Only the words matter here, not where and when they show."""

    def __init__(self):
        self.text, self.on, self.last, self.skip = {}, [0, 0], [None, None], [False, False]      # on 0: not known until the first order

    def pair(self, field, a, b):
        a, b = a & 0x7f, b & 0x7f
        if not a and not b:
            return
        if 0x10 <= a <= 0x1f:
            again, self.last[field] = self.last[field] == (a, b), None if self.last[field] == (a, b) else (a, b)
            if again:           # every order is sent twice
                return
            self.on[field], a = 1 + 2 * field + (a >> 3 & 1), a & 0x17
            if a in (0x14, 0x15) and 0x20 <= b <= 0x2f:
                if b in (0x2a, 0x2b):          # not captions: a page of text
                    self.skip[field] = True
                elif b in (0x20, 0x25, 0x26, 0x27, 0x29):
                    self.skip[field] = False
                self.add(field, "" if b == 0x21 else " ", back=b == 0x21)
            elif a == 0x11 and 0x30 <= b <= 0x3f:
                self.add(field, _SPECIAL[b - 0x30])
            elif a in (0x12, 0x13) and 0x20 <= b <= 0x3f:       # instead of the plain letter sent before it
                self.add(field, _MORE[a - 0x12][b - 0x20], back=True)
            else:
                self.add(field, " ")
            return
        self.last[field] = None
        if a < 0x10 and a:          # about the programme, up to the next order
            self.on[field] = 0
            return
        for x in (a, b):
            if x >= 0x20:
                self.add(field, _ACCENTED.get(x) or chr(x))

    def add(self, field, what, back=False):
        at = self.on[field]
        if at and not self.skip[field]:
            was = self.text.get(at, "")
            self.text[at] = (was[:-1] if back else was) + what


def _messages(data, codec):
    """The caption messages in one frame of the video: units with their length in front."""
    kind, head, of = NAL[codec]
    pos = 0
    while pos + 4 < len(data):
        n = int.from_bytes(data[pos:pos + 4], "big")
        unit, pos = data[pos + 4:pos + 4 + n], pos + 4 + n
        if not unit or of(unit[0]) != kind:
            continue
        unit = unit[head:].replace(b"\0\0\3", b"\0\0")
        at = 0
        while at + 2 < len(unit):
            values = []
            for _ in range(2):          # its kind and its length, in steps of 255
                v = 0
                while at < len(unit) and unit[at] == 0xff:
                    v, at = v + 255, at + 1
                values.append(v + (unit[at] if at < len(unit) else 0))
                at += 1
            body, at = unit[at:at + values[1]], at + values[1]
            if values[0] == 4 and body.startswith(MARK) and len(body) > len(MARK) + 1:
                yield body[len(MARK):]


def _spoken(path, t, codec):
    """{channel: text} in the captions from t on. The picture isn't decoded, ffmpeg only hands over the messages."""
    out = media.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-t", str(READ), "-i", path, "-map", "0:v:0", "-c", "copy",
                     "-bsf:v", f"filter_units=pass_types={NAL[codec][0]}", "-f", "matroska", "-"], timeout=300)
    found = Channels()
    for _, data in sorted(_blocks(out.stdout or b""), key=lambda x: x[0]):       # as they're shown, not as they're stored
        for body in _messages(data, codec):
            if not body[0] & 0x40:
                continue
            for k in range(2, 2 + 3 * (body[0] & 31), 3):
                three = body[k:k + 3]
                if len(three) == 3 and three[0] & 4 and three[0] & 3 < 2:
                    found.pair(three[0] & 3, three[1], three[2])
    return found.text


def _blocks(data):
    """(time, frame) of a small Matroska file with one track, as ffmpeg writes it to a pipe."""
    def parts(at, end):
        while at < end and data[at]:
            n = 9 - data[at].bit_length()
            ident, at = data[at:at + n], at + n
            if at >= end or not data[at]:
                return
            n = 9 - data[at].bit_length()
            size, at = int.from_bytes(data[at:at + n], "big") & ((1 << 7 * n) - 1), at + n
            to = end if size == (1 << 7 * n) - 1 else min(end, at + size)
            yield ident, at, to
            at = to

    def frame(at, to):
        at += 9 - data[at].bit_length()
        return int.from_bytes(data[at:at + 2], "big", signed=True), data[at + 3:to]
    since = 0
    todo = [parts(0, len(data))]
    while todo:
        ident, at, to = next(todo[-1], (None, 0, 0))
        if ident is None:
            todo.pop()
        elif ident in (SEGMENT, CLUSTER, b"\xa0"):
            todo.append(parts(at, to))
        elif ident == b"\xe7":
            since = int.from_bytes(data[at:to], "big")
        elif ident in (b"\xa3", b"\xa1") and to - at > 4:
            when, body = frame(at, to)
            yield since + when, body


def language(text):
    """The language of a text, going by its everyday words; None: too little of it, or it could be more than one."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    if len(words) < ENOUGH:
        return None
    (n, code), (second, _) = sorted(((sum(w in own for w in words), code) for code, own in _WORDS.items()), reverse=True)[:2]
    return code if n >= len(words) * .15 and n >= second * 1.25 else None


def languages_of(path, duration, step=lambda: None):
    """The languages of the captions in this film, in the order of their channels; "" for one that can't be told. [] if there
    is no text that can be read."""
    out = media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", path], timeout=120)
    codec = (out.stdout or b"").decode("ascii", "replace").strip().strip(",")
    if codec not in NAL:
        return []
    text = {}
    for k, t in enumerate(places(duration)):
        step()
        try:
            for channel, said in _spoken(path, t, codec).items():
                text[channel] = f"{text.get(channel, '')} {said}"
        except subprocess.TimeoutExpired:
            break
        text = {c: said for c, said in text.items() if said.strip()}
        if k and text and all(language(said) for said in text.values()):       # two places at least: one may have only one of them
            break
    return list(dict.fromkeys(language(text[c]) or "" for c in sorted(text)))


def why_not(path):
    """Why the captions of this film can't be taken out, or None."""
    if not path.lower().endswith(".mkv"):
        return say("Napisync cuts CC only out of MKV files.")
    out = media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", path], timeout=120)
    codec = (out.stdout or b"").decode("ascii", "replace").strip().strip(",")
    return None if codec == "h264" else say("Napisync cuts CC only out of H.264 video, and this one is {codec}.", codec=codec or '?')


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
