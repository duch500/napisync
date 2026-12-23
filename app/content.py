"""Things in a subtitle's text worth a look. Only pointed out: nothing is ever changed because of them."""
import re

from .words import say

BROKEN = re.compile("\ufffd|Ã.|Å[‚›º¼„]|Ä[…™‡]|â€")
GAP = 600         # seconds without a line in the middle of a film
_ENGLISH = {"the", "and", "you", "are", "what", "this", "that", "have", "with", "your", "is", "it", "was", "not", "we", "they", "of"}
_POLISH = {"nie", "się", "to", "jest", "co", "na", "że", "jak", "ale", "mnie", "czy", "już", "tak", "do", "ja", "ty"}


def _english(text):
    words = re.findall(r"[^\W\d_]+", text.lower())
    return len(words) >= 4 and sum(w in _ENGLISH for w in words) >= 2 and not any(w in _POLISH for w in words)


def _clock(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def notes(cues, lang):
    """[what's odd, in Polish]"""
    out = []
    n = sum(1 for c in cues if BROKEN.search(c.plain))
    if n:
        out.append(say("Lines with broken characters: {x}.", x=n))
    if lang == "pol":
        n = sum(1 for c in cues if _english(c.plain))
        if n >= 3:
            out.append(say("Lines that look untranslated: {x}.", x=n))
    gaps = [(a.end, b.start) for a, b in zip(cues, cues[1:]) if b.start - a.end > GAP]
    out += [say("A long stretch without subtitles: {_clock}-{_clock2}.", _clock=_clock(a), _clock2=_clock(b)) for a, b in gaps[:3]]
    return out
