"""Read, re-time and write subtitle files (SRT, ASS/SSA, WebVTT).

Re-timing keeps everything else in the file as it was: ASS styling and typesetting, VTT cue settings, line breaks.
"""
import collections
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field

from .words import say

MUSIC = re.compile(r"[♪♫#¶]")
# an opening sign ends the search for the closing one, or a line full of them would take minutes
TAG = re.compile(r"<[^<>]+>|\{[^{}]*\}")
BRACKETED = re.compile(r"\[[^\[\]]*\]|\([^()]*\)")
MAX_CUES = 100_000                # some 1500 in a film; with every letter of a song on its own, tens of thousands
MAX_BYTES = 20 * 1024 * 1024      # a long film has some 200 KB; anime with drawings a few MB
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
    unread: int = 0           # lines whose time makes no sense: they'd be lost if the file were written again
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
            if len(plain) > 2000:      # nobody says that in one line
                continue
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
        """fn(start, end) -> (start, end). Negative times are clamped. A cue pushed entirely before 0 stays in the file,
        too short to be seen: re-timing never loses text."""
        for c in self.cues:
            s, e = fn(c.start, c.end)
            if self.fmt == "vtt" and "<" in c.text:
                c.text = _move_words(c.text, c.start, c.end, s, e)
            c.start, c.end = max(0.0, s), max(0.01, e)
        return self

    def copy(self):
        return Subtitle(self.fmt, [Cue(c.start, c.end, c.text, dict(c.extra)) for c in self.cues],
                        list(self.header), list(self.ass_format), list(self.ass_lines), set(self.ass_cue_lines), self.unread)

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


class Unsure(ValueError):
    """The file can't be read with certainty; the message says why. It's left alone."""


class UnsureEncoding(Unsure):
    """The file's encoding can't be told for certain: reading on would risk breaking its letters."""


# Letters each language adds to a-z. Files older than UTF-8 use one of two code pages per language, and the wrong one
# turns some of these letters into signs or into letters the language doesn't have.
_LETTERS = {
    "pol": "ąćęłńóśźż", "cze": "áčďéěíňóřšťúůýž", "slo": "áäčďéíĺľňóôŕšťúýž", "hun": "áéíóöőúüű",
    "hrv": "čćđšž", "bos": "čćđšž", "srp": "čćđšž", "slv": "čšž", "rum": "ăâîşţșț",
    "tur": "çğıöşüâîûİ", "lit": "ąčęėįšųūž", "lav": "āčēģīķļņšūžōŗ", "est": "õäöüšž",
}
_LATIN_PAGES = {"tur": ("cp1254", "iso8859_9"), "lit": ("cp1257", "iso8859_13"), "lav": ("cp1257", "iso8859_13"),
                "est": ("cp1257", "cp1252")}   # the others: Windows-1250 and ISO-8859-2
_WESTERN = {"eng", "spa", "por", "fre", "ger", "ita", "dut", "swe", "nor", "dan", "fin", "cat", "alb", "ind", "may", "fil"}


def _span(*pairs):
    return "".join(chr(c) for a, b in pairs for c in range(ord(a), ord(b) + 1))


# Other scripts. Every page of a script yields its letters, so letters alone prove nothing: the text must also be
# made mostly of the ones the language uses most. language -> (letters, the most used ones, their least share, pages)
_CYR = ("cp1251", "koi8_u", "iso8859_5", "cp866")
_HAN = _span(("\u4e00", "\u9fff"), ("\u3400", "\u4dbf"))
_KANA = _span(("\u3041", "\u309f"), ("\u30a0", "\u30ff"))
_ARABIC = _span(("\u0621", "\u063a"), ("\u0640", "\u0652"))
_SCRIPTS = {
    "rus": (_span(("а", "я")) + "ё", "оеаинтслрв", .5, _CYR),
    "ukr": (_span(("а", "я")).translate({ord(c): None for c in "ёъыэ"}) + "ґєії", "оаиніетврсл", .5, _CYR),
    "bul": (_span(("а", "я")).translate({ord(c): None for c in "ыэ"}), "аеоитнсрвл", .5, _CYR),
    "mac": ("абвгдѓежзѕијклљмнњопрстќуфхцчџшѐѝ", "аоеинтсрвл", .5, _CYR),
    "srp": ("абвгдђежзијклљмнњопрстћуфхцчџш", "аоеинтсрвј", .5, _CYR),
    "gre": ("αβγδεζηθικλμνξοπρστυφχψωςάέήίόύώϊϋΐΰ", "αοιετνσηρκ", .5, ("cp1253", "iso8859_7")),
    "heb": (_span(("\u05b0", "\u05c2"), ("א", "ת")), "יוהלאתרמב", .5, ("cp1255", "iso8859_8")),
    "ara": (_ARABIC, "الأإينومرته", .55, ("cp1256", "iso8859_6")),
    "per": (_ARABIC + "پچژگکی\u06be", "ايیرندهومت", .55, ("cp1256",)),
    "tha": (_span(("ก", "ฺ"), ("เ", "๛")), "านรอก่เงม้ย", .4, ("cp874",)),
    "jpn": (_KANA + _HAN + "々ー", _span(("ぁ", "ん")), .3, ("cp932", "euc_jp")),
    "kor": (_span(("가", "힣")), "이다는에의가을지고하아어나", .1, ("cp949",)),
    "chi": (_HAN, "的是我你不了在他有這这人們们好", .06, ("gb18030", "big5hkscs")),
}
_SIGNS = set("،؛؟٪" "\u200c\u200d\u200e\u200f" + _span(("\u3000", "\u303f"), ("\uff01", "\uff60")) + "♪♫～・")
_ENOUGH = 30    # letters needed before the share of the most used ones means anything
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


def _fits(text, letters, common, least):
    """How many characters don't belong; None when this reading doesn't look like the language at all."""
    text = re.sub(r"\\[Nnh]", " ", text)     # line breaks in ASS stick to the words
    good = bad = 0
    used = collections.Counter()
    earlier, before = " ", " "
    for ch in text:
        low = ch.lower()
        if low in letters:
            good += 1
            used[low] += 1
            if before.isalpha() and before.lower() not in letters:
                bad += 1                # two alphabets in one word
            elif ch != low and before.lower() in letters and before != before.upper():
                bad += 1                # a capital after a small letter
            elif unicodedata.category(ch) == "Mn" and not (before in letters):
                bad += 1                # an accent with nothing to sit on
            elif ch == low != ch.upper() and before == "’" and not earlier.isalpha():
                bad += 1                # Greek "Ά" at the start of a word, read with the other page
        elif ch.isalpha() and before.lower() in letters:
            bad += 1
        elif ch >= "\x80" and ch not in _SHARED and ch not in _TYPO and ch not in _SIGNS:
            bad += 1
        earlier, before = before, ch
    fits = good >= _ENOUGH and bad * 50 <= good and sum(used[c] for c in common) >= least * good
    return bad if fits else None


def _other_script(data, lang):
    """The only reading that looks like the language; None when there's none, or more than one."""
    letters, common, least, pages = _SCRIPTS[lang]
    letters = set(letters)
    texts = {t: _fits(t, letters, common, least) for t in (_strict(data, enc) for enc in pages) if t is not None}
    texts = {t: bad for t, bad in texts.items() if bad is not None}
    clean = [t for t, bad in texts.items() if not bad]
    return next(iter(texts)) if len(texts) == 1 else clean[0] if len(clean) == 1 else None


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
                raise UnsureEncoding(say("damaged file (invalid characters despite its encoding mark)"))
            return text
    if b"\0" in data[:4000]:
        raise UnsureEncoding(say("the file looks like UTF-16 without an encoding mark, or isn't text"))
    text = _strict(data, "utf-8")
    if text is not None:
        return text
    text = data.decode("utf-8", "surrogateescape")
    stray = sum("\udc80" <= ch <= "\udcff" for ch in text)
    if sum(ch >= "\x80" for ch in text) - stray > max(2, 2 * stray):
        raise UnsureEncoding(say("the file is in UTF-8, but some of its characters are damaged"))
    lang = lang or "eng"
    if lang in _SCRIPTS:
        text = _other_script(data, lang)
        if text is not None:
            return text
    if lang in _LETTERS:
        letters = set(_LETTERS[lang] + _LETTERS[lang].upper())
        pages = _LATIN_PAGES.get(lang, ("cp1250", "iso8859_2"))
    elif lang in _WESTERN:
        letters, pages = _WEST, ("cp1252",)
    elif lang in _SCRIPTS:
        raise UnsureEncoding(say("the encoding can't be recognised for certain"))
    else:
        raise UnsureEncoding(say("unsupported old encoding for language {lang}", lang=lang))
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
    raise UnsureEncoding(say("the encoding can't be recognised for certain (Windows-1250, ISO-8859-2 or another)"))


def fmt_of(path):
    p = path.lower()
    if p.endswith((".ass", ".ssa")):
        return "ass"
    if p.endswith(".vtt"):
        return "vtt"
    return "srt"


def check_size(size):
    if size > MAX_BYTES:
        raise Unsure(say("the file is {size} MB, too much for subtitles (at most {x} MB)", size=f"{size / 1024 / 1024:.0f}", x=MAX_BYTES // 1024 // 1024))


def ordinary(path):
    """The file opened for reading. A pipe or a device isn't one: reading it could wait for ever."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise Unsure(say("this isn't an ordinary file"))
    return os.fdopen(fd, "rb")


def read(path):
    """A subtitle file's bytes, unless it's far too big to be one."""
    with ordinary(path) as f:
        check_size(os.fstat(f.fileno()).st_size)
        return f.read()


def load(path, lang=None):
    return parse(decode(read(path), lang), fmt_of(path))


def parse(text, fmt="srt"):
    sub = _parse(text, fmt)
    if len(sub.cues) > MAX_CUES:
        raise Unsure(say("the file has {n} lines, too many for subtitles", n=len(sub.cues)))
    if sub.unread and not sub.cues:
        raise Unsure(say("no time in the file can be read"))
    return sub


def _parse(text, fmt):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if fmt == "ass" or "[Events]" in text[:20000]:
        return _parse_ass(text)
    if fmt == "vtt" or text.lstrip().startswith("WEBVTT"):
        return _parse_vtt(text)
    cues, unread = _parse_srt(text)
    return Subtitle("srt", cues, unread=unread)


# ------------------------------------------------------------------ SRT

_TIME = re.compile(r"(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2})[,.](\d{1,3})")      # WebVTT may leave the hours out
_PLACE = re.compile(r"X1:\s*\d+\s+X2:\s*\d+\s+Y1:\s*\d+\s+Y2:\s*\d+", re.I)     # where on the screen: some SRT files say it
_ARROW = re.compile(r"\s*(\S{1,40})\s*-->\s*(\S{1,40})(.*)$")


def _t_srt(s):
    m = _TIME.search(s)
    if not m:
        raise ValueError(s)
    h, mi, se, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


_WORD_TIME = re.compile(r"<((?:\d{1,3}:)?\d{1,2}:\d{1,2}\.\d{3})>")


def _move_words(text, start, end, new_start, new_end):
    """Times inside a WebVTT line (karaoke) keep their place in it."""
    scale = (new_end - new_start) / (end - start) if end > start else 1
    return _WORD_TIME.sub(lambda m: f"<{ts_srt(new_start + (_t_srt(m[1]) - start) * scale, '.')}>", text)


def _time_line(line):
    """(start, end, what follows) of a "00:00:01,000 --> 00:00:02,000" line; False if it's meant to be one but makes
    no sense; None if it's an ordinary line."""
    if "-->" not in line:
        return None
    m = _ARROW.match(line)
    if m:
        try:
            return _t_srt(m.group(1)), _t_srt(m.group(2)), m.group(3).strip()
        except ValueError:
            pass
    return False if line[:200].lstrip()[:1].isdigit() else None


def _parse_srt(text):
    """(cues, number of lines with an unreadable time). A cue lasts until the next time line, whatever blank lines are
    missing between two cues or left inside one: no text is ever skipped."""
    cues, unread, body, number, at = [], 0, None, None, None

    def close():
        text = "\n".join(body or []).strip()
        if at and text:
            place = _PLACE.search(at[2])
            cues.append(Cue(at[0], at[1], text, {"place": place[0]} if place else {}))

    for line in text.split("\n"):
        t = _time_line(line)
        if t is None:
            if body is None:
                body = []
            body.append(line)
            continue
        # what stands right above a time line is the cue's number, not the previous cue's text
        n, body = None, body or []
        gap = bool(body) and not body[-1].strip()
        while body and not body[-1].strip():
            body.pop()
        last = body[-1].strip() if body else ""
        if last.isdecimal() and len(last) < 10:
            alone = len(body) == 1 or not body[-2].strip()
            if int(last) == (number or 0) + 1 or (not gap and (alone or number is not None)):
                n = int(last)
                body.pop()
        close()
        unread += t is False
        at, number, body = t, n, []
    close()
    cues.sort(key=lambda c: c.start)
    return cues, unread


def ts_srt(t, sep=","):
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


_ASS_BLOCK = re.compile(r"\{\\(?!an[1-9]\})[^{}]*\}")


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
        out.append(f"{i}\n{ts_srt(c.start)} --> {ts_srt(c.end)}{'  ' + c.extra['place'] if c.extra.get('place') else ''}\n{clean_text(c.text)}\n")
    return "\n".join(out)


# ------------------------------------------------------------------ WebVTT

def _parse_vtt(text):
    blocks = re.split(r"\n\s*\n", text.strip())
    header = [blocks[0]] if blocks and blocks[0].lstrip().startswith("WEBVTT") else []
    cues, unread, more = [], 0, []        # more: (cue, the rest of its text)
    for block in blocks[len(header):]:
        lines = block.split("\n")
        if lines[0].startswith(("NOTE", "STYLE", "REGION")):
            header.append(block)
            continue
        cue, before = None, []
        for line in lines:
            t = _time_line(line)
            if t is None:
                before.append(line)
                continue
            _vtt_text(cues, cue, before if cue else [])
            unread += t is False
            cue = Cue(t[0], t[1], "", {"id": "" if cue else "\n".join(before), "settings": t[2]}) if t else Cue(0, 0, "")
            before = []
        if cue is None and cues:      # a blank line inside a cue: the rest of its text
            if not more or more[-1][0] is not cues[-1]:
                more.append((cues[-1], []))
            more[-1][1].append(block.strip())
        else:
            _vtt_text(cues, cue, before)
    for cue, rest in more:
        cue.text = "\n".join([cue.text, *rest])
    cues = [c for c in cues if c.extra]      # those with an unreadable time are only counted
    cues.sort(key=lambda c: c.start)
    return Subtitle("vtt", cues, header=header or ["WEBVTT"], unread=unread)


def _vtt_text(cues, cue, lines):
    if cue and "\n".join(lines).strip():
        cue.text = "\n".join(lines).strip()
        cues.append(cue)


def _dump_vtt(sub):
    out = ["\n\n".join(sub.header)]
    for c in sub.cues:
        head = (c.extra.get("id") + "\n") if c.extra.get("id") else ""
        st = (" " + c.extra["settings"]) if c.extra.get("settings") else ""
        text = re.sub(r"\{\\an[1-9]\}", "", clean_text(c.text)) or c.text
        out.append(f"{head}{ts_srt(c.start, '.')} --> {ts_srt(c.end, '.')}{st}\n{text}")
    return "\n\n".join(out) + "\n"


# ------------------------------------------------------------------ ASS / SSA

_ASS_TIME = re.compile(r"\s*(\d{1,3}):(\d{1,2}):(\d{1,2}(?:[.:,]\d{1,3})?)\s*")


def _t_ass(s):
    m = _ASS_TIME.fullmatch(s[:40])
    if not m:
        raise ValueError(s[:40])
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(re.sub("[:,]", ".", m.group(3)))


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
    cues, unread = [], 0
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
                unread += 1
                continue
            rec = dict(zip(fmt, parts))
            try:
                s, e = _t_ass(rec["Start"]), _t_ass(rec["End"])
            except (ValueError, KeyError):
                unread += 1
                continue
            cues.append(Cue(s, e, rec.get("Text", ""), {"line": i, "style": rec.get("Style", ""), "fields": parts}))
    return Subtitle("ass", cues, ass_format=fmt, ass_lines=lines, ass_cue_lines={c.extra["line"] for c in cues},
                    unread=unread)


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


# ------------------------------------------------------------------ did a rewrite keep everything?

def words(text, fmt="srt"):
    """How often each word is in a file. Reads the lines on its own, without the parsers, so it can judge them."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if fmt == "ass" or "[Events]" in text[:20000]:
        lines = [re.sub(r"\d{1,3}:\d\d?:\d\d?[.:,]\d{1,3}", " ", line).replace("Dialogue:", " ") for line in lines]
    else:
        first = next((i for i, line in enumerate(lines) if "-->" in line), 0)
        if not (fmt == "vtt" or text.lstrip("\ufeff \n").startswith("WEBVTT")):
            lines = lines[first:]      # players skip what stands above the first cue
        kept, timed = [], False
        for line in reversed(lines):      # a number above a time line belongs to the format
            if "-->" in line and _time_line(line):
                timed = True
            elif line.strip():
                if not (timed and line.strip().isdecimal()):
                    kept.append(line)
                timed = False
        lines = kept
    out = collections.Counter()
    for line in lines:
        out.update(TAG.sub(" ", re.sub(r"\\[hNn]", " ", line)).split())
    return out
