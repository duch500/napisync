"""Read, re-time and write subtitle files (SRT, ASS/SSA, WebVTT).

Re-timing keeps everything else in the file as it was: ASS styling and typesetting, VTT cue settings, line breaks.
"""
import re
from dataclasses import dataclass, field

MUSIC = re.compile(r"[♪♫#¶]")
TAG = re.compile(r"<[^>]+>|\{[^}]*\}")
BRACKETED = re.compile(r"\[[^\]]*\]|\([^)]*\)")
SPEAKER = re.compile(r"^\s*(?:-\s*)?[A-Z][A-Z0-9 .'’-]{1,24}:\s*")
NONWORD = re.compile(r"[^\w\s']+", re.UNICODE)
SIGN_STYLE = re.compile(r"(?i)sign|song|karaoke|kara|lyric|\bop\b|\bed\b|opening|ending|title|insert|note|screen|caption")
TYPESET = re.compile(r"\\(?:pos|move|org|clip|iclip|p[1-9])\b|\\fad|\\t\(")
KARAOKE = re.compile(r"\\[kK][fo]?\d")                       # karaoke timing: song lyrics
TOP = re.compile(r"\\an[4-9]\b|\\a(?:5|6|7|9|10|11)\b")      # placed at the top/middle: usually a sign
TLNOTE = re.compile(r"(?i)^\s*(?:\(|\[)?\s*(?:t/?n|tl\s*note|translator'?s?\s*note)\b")


@dataclass
class Cue:
    start: float
    end: float
    text: str                 # text as shown (tags kept for SRT/VTT, ASS text field)
    extra: dict = field(default_factory=dict)

    @property
    def plain(self):
        t = self.text.replace("\\N", " ").replace("\\n", " ").replace("\\h", " ")
        return TAG.sub("", t).strip()


@dataclass
class Subtitle:
    fmt: str                  # srt | ass | vtt
    cues: list
    header: list = field(default_factory=list)   # ASS: lines before/around events; VTT: header block
    ass_format: list = field(default_factory=list)
    ass_lines: list = field(default_factory=list)  # full ASS file lines; Dialogue lines replaced on write
    ass_cue_lines: set = field(default_factory=set)  # line numbers that were parsed into cues
    sha: str = None           # checksum of the file it was read from; None: not from a file

    # -------------------------------------------------------------- analysis
    def speech_cues(self, strict=False):
        """Cues that should line up with someone talking: no songs, signs, sound descriptions or typesetting.

        strict (anime): also leave out lines placed at the top or middle of the screen and short all-caps lines,
        which in anime subtitles are nearly always translated signs, not speech."""
        out = []
        for c in self.cues:
            if self.fmt == "ass":
                if SIGN_STYLE.search(c.extra.get("style", "")) or TYPESET.search(c.text):
                    continue
            if KARAOKE.search(c.text):
                continue
            if strict and TOP.search(c.text):
                continue
            plain = c.plain
            if TLNOTE.search(plain):
                continue
            if strict and _sign_like(plain):
                continue
            if not plain or MUSIC.search(plain):
                continue
            if c.end - c.start > 10 or c.end <= c.start:
                continue
            if not normalize(plain):
                continue
            out.append(c)
        return out

    # -------------------------------------------------------------- changes
    def retime(self, fn):
        """fn(start, end) -> (start, end). Negative times are clamped; cues pushed entirely before 0 are dropped."""
        kept = []
        for c in self.cues:
            s, e = fn(c.start, c.end)
            if e <= 0:
                continue
            c.start, c.end = max(0.0, s), max(0.01, e)
            kept.append(c)
        self.cues = kept
        return self

    def copy(self):
        return Subtitle(self.fmt, [Cue(c.start, c.end, c.text, dict(c.extra)) for c in self.cues],
                        list(self.header), list(self.ass_format), list(self.ass_lines), set(self.ass_cue_lines))

    # -------------------------------------------------------------- output
    def dumps(self):
        if self.fmt == "ass":
            return _dump_ass(self)
        if self.fmt == "vtt":
            return _dump_vtt(self)
        return dump_srt(self.cues)


# ------------------------------------------------------------------ helpers

def _sign_like(plain):
    """A short all-caps line with no sentence punctuation, e.g. "SHIBUYA STATION" or "EPISODE 4"."""
    letters = [ch for ch in plain if ch.isalpha()]
    if len(letters) < 3 or any(ch.islower() for ch in letters):
        return False
    return len(plain.split()) <= 5 and not re.search(r"[?!.,…\-]", plain)


def normalize(text):
    """Plain comparable words: lowercase, no tags, sound descriptions, speaker labels or punctuation."""
    t = TAG.sub(" ", text.replace("\\N", " ").replace("\\n", " "))
    t = BRACKETED.sub(" ", t)
    t = "\n".join(SPEAKER.sub("", line) for line in t.splitlines())
    t = NONWORD.sub(" ", t.lower()).replace("’", "'")
    return " ".join(w.strip("'") for w in t.split() if w.strip("'"))


class UnsureEncoding(ValueError):
    """The file's encoding can't be told for certain: reading on would risk breaking its letters."""


# Letters each language adds to a-z. Files older than UTF-8 use one of two code pages per language, and the wrong one
# turns some of these letters into signs or into letters the language doesn't have.
_LETTERS = {
    "pol": "ąćęłńóśźż", "cze": "áčďéěíňóřšťúůýž", "slo": "áäčďéíĺľňóôŕšťúýž", "hun": "áéíóöőúüű",
    "hrv": "čćđšž", "slv": "čšž",
}
_SHARED = set("áâäéëíîóôöúüýçßÁÂÄÉËÍÎÓÔÖÚÜÝÇ")   # names and loan words; the same byte in every page below
_TYPO = set("\u00a0\u00ad§°©®™€…–—„”“’‘‚‹›«»•´·×÷†‡‰")
_WEST = set("àáâãäåæçèéêëìíîïñòóôõöøùúûüýÿœšžßÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕÖØÙÚÛÜÝŸŒŠŽ¡¿ºª£")


def _judge(text, letters):
    """(letters that fit the language, characters that don't belong) among the non-ASCII ones."""
    good = bad = 0
    for i, ch in enumerate(text):
        if ch < "\x80":
            continue
        if ch in letters:
            # Spanish "¿" opens a word; in the middle of one it's a letter read with the wrong page
            if ch in "¡¿ºª£" and i and text[i - 1].isalpha():
                bad += 1
            else:
                good += 1
        elif ch not in _SHARED and ch not in _TYPO:
            bad += 1
    return good, bad


def _strict(data, enc):
    try:
        return data.decode(enc)
    except UnicodeDecodeError:
        return None


def decode(data, lang=None):
    """Subtitle bytes -> text. Raises UnsureEncoding rather than guess: a wrong guess, once saved, destroys letters.

    Order: byte-order mark, UTF-8, then the old Windows/ISO pages of the subtitle's language."""
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(bom):
            text = _strict(data, enc)
            if text is None:
                raise UnsureEncoding("uszkodzony plik (niepoprawne znaki mimo oznaczenia kodowania)")
            return text
    if b"\0" in data[:4000]:
        raise UnsureEncoding("plik wygląda na UTF-16 bez oznaczenia kodowania albo nie jest tekstem")
    text = _strict(data, "utf-8")
    if text is not None:
        return text
    lang = lang or "eng"
    if lang in _LETTERS:
        letters = set(_LETTERS[lang] + _LETTERS[lang].upper())
        pages = ("cp1250", "iso8859_2")
    elif lang in ("eng", "spa", "por", "fre", "ger", "ita", "dut", "swe", "nor", "dan", "fin"):
        letters, pages = _WEST, ("cp1252",)
    else:
        raise UnsureEncoding(f"nieobsługiwane stare kodowanie dla języka {lang}")
    ranked = []
    for enc in pages:
        text = _strict(data, enc)
        if text is not None:
            good, bad = _judge(text, letters)
            ranked.append((bad, -good, text))
    ranked.sort(key=lambda r: r[:2])
    if ranked:
        bad, good, text = ranked[0][0], -ranked[0][1], ranked[0][2]
        rival = next((r for r in ranked[1:] if r[2] != text), None)
        # a stray sign is fine in a file full of the right letters, as long as the other page is clearly worse
        if (bad == 0 or bad * 50 <= good) and (rival is None or rival[0] >= bad + max(1, 2 * bad)):
            return text
    raise UnsureEncoding("nie da się pewnie rozpoznać kodowania (Windows-1250, ISO-8859-2 czy inne)")


def fmt_of(path):
    p = path.lower()
    if p.endswith((".ass", ".ssa")):
        return "ass"
    if p.endswith(".vtt"):
        return "vtt"
    return "srt"


def load(path, lang=None):
    with open(path, "rb") as f:
        return parse(decode(f.read(), lang), fmt_of(path))


def parse(text, fmt="srt"):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if fmt == "ass" or "[Events]" in text[:20000]:
        return _parse_ass(text)
    if fmt == "vtt" or text.lstrip().startswith("WEBVTT"):
        return _parse_vtt(text)
    return Subtitle("srt", _parse_srt(text))


# ------------------------------------------------------------------ SRT

_SRT_TIME = re.compile(r"(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})")
_ARROW = re.compile(r"^\s*(\S+)\s*-->\s*(\S+)(.*)$")


def _t_srt(s):
    m = _SRT_TIME.search(s)
    if not m:
        m2 = re.search(r"(\d{1,2}):(\d{1,2})[,.](\d{1,3})", s)  # mm:ss.mmm (VTT short form)
        if not m2:
            raise ValueError(s)
        mi, se, ms = m2.groups()
        return int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000
    h, mi, se, ms = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


def _parse_srt(text):
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.split("\n")
        for i, line in enumerate(lines[:3]):
            m = _ARROW.match(line)
            if m:
                try:
                    s, e = _t_srt(m.group(1)), _t_srt(m.group(2))
                except ValueError:
                    break
                body = "\n".join(lines[i + 1:]).strip()
                if body:
                    cues.append(Cue(s, e, body))
                break
    cues.sort(key=lambda c: c.start)
    return cues


def ts_srt(t, sep=","):
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


_ASS_BLOCK = re.compile(r"\{\\(?!an[1-9]\})[^}]*\}")


def clean_text(text):
    """Text for SRT/VTT: ASS codes some subtitles carry over (\\h hard space, \\N line break, {\\i1} blocks)
    turned into what SRT players understand, or removed. {\\an8} (top of screen) is kept: players support it."""
    t = text.replace("\\h", " ").replace("\\N", "\n").replace("\\n", "\n")
    for code, tag in (("i", "i"), ("b", "b"), ("u", "u")):      # italics etc. become SRT's own tags
        t = re.sub(r"\{\\" + code + r"1\}", f"<{tag}>", t)
        t = re.sub(r"\{\\" + code + r"0?\}", f"</{tag}>", t)
    t = _ASS_BLOCK.sub("", t)
    t = "\n".join(re.sub(r"[ \t]{2,}", " ", line).strip() for line in t.split("\n"))
    return "\n".join(line for line in t.split("\n") if line) or text.strip()


def dump_srt(cues):
    out = []
    for i, c in enumerate(sorted(cues, key=lambda c: c.start), 1):
        out.append(f"{i}\n{ts_srt(c.start)} --> {ts_srt(c.end)}\n{clean_text(c.text)}\n")
    return "\n".join(out)


# ------------------------------------------------------------------ WebVTT

def _parse_vtt(text):
    blocks = re.split(r"\n\s*\n", text.strip())
    header = [blocks[0]] if blocks and blocks[0].lstrip().startswith("WEBVTT") else []
    cues = []
    for block in blocks[len(header):]:
        lines = block.split("\n")
        if lines[0].startswith(("NOTE", "STYLE", "REGION")):
            header.append(block)
            continue
        for i, line in enumerate(lines[:2]):
            m = _ARROW.match(line)
            if m:
                try:
                    s, e = _t_srt(m.group(1)), _t_srt(m.group(2))
                except ValueError:
                    break
                body = "\n".join(lines[i + 1:]).strip()
                if body:
                    cues.append(Cue(s, e, body, {"id": "\n".join(lines[:i]), "settings": m.group(3).strip()}))
                break
    cues.sort(key=lambda c: c.start)
    return Subtitle("vtt", cues, header=header or ["WEBVTT"])


def _dump_vtt(sub):
    out = ["\n\n".join(sub.header)]
    for c in sub.cues:
        head = (c.extra.get("id") + "\n") if c.extra.get("id") else ""
        st = (" " + c.extra["settings"]) if c.extra.get("settings") else ""
        text = re.sub(r"\{\\an[1-9]\}", "", clean_text(c.text)) or c.text
        out.append(f"{head}{ts_srt(c.start, '.')} --> {ts_srt(c.end, '.')}{st}\n{text}")
    return "\n\n".join(out) + "\n"


# ------------------------------------------------------------------ ASS / SSA

def _t_ass(s):
    h, m, rest = s.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def ts_ass(t):
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _parse_ass(text):
    lines = text.split("\n")
    fmt = ["Layer", "Start", "End", "Style", "Name", "MarginL", "MarginR", "MarginV", "Effect", "Text"]
    in_events = False
    cues = []
    for i, line in enumerate(lines):
        st = line.strip()
        if st.startswith("["):
            in_events = st.lower() == "[events]"
            continue
        if not in_events:
            continue
        if st.lower().startswith("format:"):
            fmt = [f.strip() for f in st.split(":", 1)[1].split(",")]
            continue
        if st.startswith("Dialogue:"):
            parts = st.split(":", 1)[1].lstrip().split(",", len(fmt) - 1)
            if len(parts) < len(fmt):
                continue
            rec = dict(zip(fmt, parts))
            try:
                s, e = _t_ass(rec["Start"]), _t_ass(rec["End"])
            except (ValueError, KeyError):
                continue
            cues.append(Cue(s, e, rec.get("Text", ""), {"line": i, "style": rec.get("Style", ""), "fields": parts}))
    return Subtitle("ass", cues, ass_format=fmt, ass_lines=lines, ass_cue_lines={c.extra["line"] for c in cues})


def _dump_ass(sub):
    lines = list(sub.ass_lines)
    by_line = {c.extra["line"]: c for c in sub.cues if "line" in c.extra}
    si, ei = sub.ass_format.index("Start"), sub.ass_format.index("End")
    keep = []
    for i, line in enumerate(lines):
        if i in sub.ass_cue_lines and i not in by_line:
            continue  # a cue dropped by re-timing (pushed before 0)
        if i in by_line:
            c = by_line[i]
            parts = list(c.extra["fields"])
            parts[si], parts[ei] = ts_ass(c.start), ts_ass(c.end)
            line = "Dialogue: " + ",".join(parts)
        keep.append(line)
    return "\n".join(keep)
