"""What is known about the subtitles Bazarr has. Before any of its list is downloaded: were they tried already, and are they made for a
video from the same source? Afterwards: is it the same text as before? Only pointed out: nothing is left out or put first because of it."""
import re
from collections import Counter

from . import subs
from .words import say

# A name's own words may look like a source ("Charlotte's Web"), so only what follows the year or the number of the episode counts.
_TITLE = re.compile(r"^.*?(?:s\d{1,3}[ ._-]*e\d{1,4}|\b\d{1,2}x\d{2,3}\b|(?<!\d)(?:19|20)\d\d(?![\dp]))", re.I)
_A, _Z = r"(?<![a-z0-9])(?:", r")(?![a-z0-9])"
_WEB = r"web[ ._-]?(?:dl|rip|hd|mux)|amzn|dsnp|hmax|atvp|pcok|web(?=[ ._-]+(?:\d{3,4}p|[hx][ ._]?26\d|hevc|avc|av1|aac|e?ac3|ddp?|hdr|10bit|proper|repack))"
SOURCES = {name: re.compile(_A + words + _Z + more, re.I) for name, words, more in (
    ("BluRay", r"blu[ ._-]?ray(?:rip)?|b[dr][ ._-]?rip|bd[ ._-]?(?:remux|mux|25|50|66|100)|bdmv", ""),
    ("WEB", _WEB, rf"|(?<![a-z0-9])\d{{3,4}}p[ ._-]+web(?![a-z0-9])"),
    ("TV", r"[hp]dtv(?:rip)?|tv[ ._-]?rip|dsr(?:ip)?|sat[ ._-]?rip|dvb(?:rip)?", ""),
    ("DVD", r"dvd(?:[ ._-]?rip|r|5|9)?", ""))}
_REMUX = re.compile(_A + "remux" + _Z, re.I)
_NEXT = r"(?=[ ._\-\])]*(?:$|\d{3,4}p|blu[ ._-]?ray|b[dr][ ._-]?rip|web|hdtv|dvd|uhd|remux|proper|repack|remaster))"
CUTS = {name: re.compile(r"(?<![a-z0-9])(?:" + words + r")(?![a-z0-9])", re.I) for name, words in (
    ("Extended", r"extended(?:[ ._-]*(?:cut|edition|version)|" + _NEXT + ")"), ("Director's Cut", r"director'?s?[ ._-]*(?:cut|edition)"),
    ("Unrated", r"unrated"), ("Uncut", r"uncut" + _NEXT), ("Final Cut", r"final[ ._-]*cut"), ("Special Edition", r"special[ ._-]*edition"))}


def _about(name):
    return _TITLE.sub("", str(name)[:500], count=1)


def source(name):
    """Where a release comes from, by its name; None when that doesn't say."""
    text = _about(name)
    return next((k for k, rx in SOURCES.items() if rx.search(text)), "BluRay" if _REMUX.search(text) else None)


def cuts(name):
    """The versions of a film a name speaks of."""
    text = _about(name)
    return {k for k, rx in CUTS.items() if rx.search(text)}


def releases(offer):
    said = offer.get("release_info") or []
    return [x for s in (said if isinstance(said, list) else [said])[:200] for x in re.split(r"[\n,]", str(s)) if x.strip()]


def key(offer):
    """How a download is noted down (table bazarr_tried)."""
    return f"{offer.get('provider')}:{offer.get('url') or offer.get('release_info')}"


def _by_bazarr(offer, history):
    """Did Bazarr download this one before? Its list has no number to go by, so only what has it in its address can be told."""
    url = str(offer.get("url") or "")
    for h in history:
        number = str(h.get("subs_id") or "")
        if h.get("provider") == offer.get("provider") and len(number) > 3 and re.search(rf"(?<![A-Za-z0-9]){re.escape(number)}(?![A-Za-z0-9])", url):
            return True
    return False


def notes(rows, video, tried, history):
    """For each of the rows: {"tried": when Napisync had it downloaded, "bazarr": Bazarr has, "source", "same": is it the video's, "cut"}.
    tried: {key: when}; history: Bazarr's, for this file."""
    keys, own, mine, out = [key(o) for o in rows], source(video), cuts(video), []
    for o, k in zip(rows, keys):
        names = releases(o)
        found = [s for s in dict.fromkeys(map(source, names)) if s]
        told = [cuts(x) for x in names]
        other = sorted(set.union(*told) - mine) if told and all(told) and not any(t & mine for t in told) else []
        out.append({"tried": tried.get(k) if o.get("url") or keys.count(k) == 1 and names else None, "bazarr": _by_bazarr(o, history),
                    "own": own, "same": bool(own and own in found), "source": own if own in found else ", ".join(found), "cut": ", ".join(other)})
    return out


# ------------------------------------------------------------------ what came
def _said(data, path, lang):
    cues = sorted(subs.parse(data if isinstance(data, str) else subs.decode(data, lang), subs.fmt_of(path)).cues, key=lambda c: c.start)
    return re.findall(r"[^\W_]+", " ".join(c.plain for c in cues).lower()), [(round(c.start, 1), round(c.end, 1)) for c in cues]


def alike(old, old_path, new, new_path, lang):
    """Two subtitle files (their bytes): "all" the same words at the same times, "text" only the same words, "nearly" (a signature more, a few
    corrections), or "". Line breaks, capitals, signs and formatting don't count."""
    if not old or not new:
        return ""
    try:
        (a, times), (b, times2) = _said(old, old_path, lang), _said(new, new_path, lang)
    except (subs.Unsure, ValueError, KeyError, IndexError):
        return ""
    if len(a) < 30 or len(b) < 30:
        return ""
    if a == b:
        return "all" if times == times2 else "text"
    x, y = (Counter(zip(w, w[1:], w[2:])) for w in (a, b))      # three words in a row: two translations share few of those
    return "nearly" if 2 * (x & y).total() > .95 * (x.total() + y.total()) else ""


ALIKE = {"all": say(" It's the same text as before, at the same times."), "text": say(" It's the same text as before, only the times are different."),
         "nearly": say(" It's nearly the same text as before."), "": ""}
