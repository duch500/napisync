"""Things in a subtitle's text worth a look. Only pointed out: nothing is ever changed because of them."""
import re

from .words import say

BROKEN = re.compile("\ufffd|Ã.|Å[‚›º¼„]|Ä[…™‡]|â€")
GAP = 600         # seconds without a line in the middle of a film
_ENGLISH = {"the", "and", "you", "are", "what", "this", "that", "have", "with", "your", "is", "it", "was", "not", "we", "they", "of"}
# Everyday words of languages in Latin letters: a line with one of them is in that language. Languages that aren't
# here aren't checked; those with their own script need no list.
_OWN = {k: set(v.split()) for k, v in {
    "pol": "nie się to jest co na że jak ale mnie czy już tak do ja ty",
    "ger": "ich du er sie es wir ihr nicht und der die das ist was ein eine mit zu den auf ja nein sind war hat",
    "fre": "je tu il elle nous vous ne pas et le la les un une est que qui de des ça sur dans mais oui non on",
    "spa": "yo tú él que no y el la los las un una es de en por para con pero sí se me te lo qué",
    "por": "eu você ele ela que não e o a os as um uma é de em por para com mas sim se me te isso",
    "ita": "io tu lui lei che non e il la lo gli un una è di in per con ma sì no se mi ti ci sono",
    "dut": "ik je jij hij zij het een en de dat niet is was van we ze maar ja nee op met voor te heb",
    "swe": "jag du han hon det en ett och att inte är var vi ni de som på med för ja nej har kan",
    "nor": "jeg du han hun det en et og at ikke er var vi dere de som på med for ja nei har kan",
    "dan": "jeg du han hun det en et og at ikke er var vi de som på med for ja nej har have kan",
    "fin": "minä sinä hän se on ei ja että mitä en olen oli me te he niin mutta kun jos nyt",
    "cze": "já ty on ona to je ne se si co že na jak ale mě už tak do jsem jsi není a v",
    "slo": "ja ty on ona to je nie sa si čo že na ako ale ma už tak do som nie a v",
    "hun": "én te ő nem és a az egy hogy mi ez azt is van volt de ha igen meg csak it",
    "rum": "eu tu el ea nu și şi un o este e ce că să în la de cu pe da dar mă te are am",
    "hrv": "ja ti on ona to je ne se si što da na kako ali me već tako do sam nije i u",
    "tur": "ben sen o bu ne bir ve değil mi mı için ama evet hayır var yok çok ki da de",
}.items()}
_SCRIPT = {"rus", "ukr", "bul", "mac", "gre", "heb", "ara", "per", "tha", "jpn", "kor", "chi", "hin", "tam", "tel"}


# What translators sign a file with: Bazarr's "# Subtitles translated with gemini-2.5-flash # ", or a program's name that
# can't be a person's.
_SIGNED = re.compile(r"^\W*#\s*subtitles translated with\s+(\S+)\s*#|\btranslated\s+(?:with|by|using)\s+"
                     r"((?:google translate|deepl|chatgpt|openai|lingarr|libretranslate|gemini|deepseek)\b[\w.:/-]*|(?:gpt|claude|gemma|llama|mistral|qwen|grok)-[\w.:/-]+)", re.I)


def machine(cues):
    """Which program translated this subtitle, if the file says so itself ('' if it doesn't)."""
    cues = sorted(cues, key=lambda c: c.start)
    return next(((m[1] or m[2]).rstrip(".:/-") for c in (*cues[:3], *cues[-2:]) if (m := _SIGNED.search(c.plain))), "")


def _english(text, lang):
    own = _OWN.get(lang, set())
    words = re.findall(r"[^\W\d_]+", text.lower())
    if len(words) < 4 or lang in _SCRIPT and not text.isascii() and any(c.isalpha() and c > "\u024f" for c in text):
        return False
    return sum(w in _ENGLISH - own for w in words) >= 2 and not any(w in own - _ENGLISH for w in words)


def _clock(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def untranslated(found):
    """How many lines of a subtitle look English, going by its notes(); 0 if so few that they may be titles and songs."""
    n = next((int(m[1]) for x in found or [] if (m := re.match(r"Lines that look untranslated: (\d+)", x))), 0)
    return n if n >= 20 else 0


def notes(cues, lang):
    """[what's odd, in Polish]"""
    out = []
    n = sum(1 for c in cues if BROKEN.search(c.plain))
    if n:
        out.append(say("Lines with broken characters: {x}.", x=n))
    if lang in _OWN or lang in _SCRIPT:
        n = sum(1 for c in cues if _english(c.plain, lang))
        if n >= 3:
            out.append(say("Lines that look untranslated: {x}.", x=n))
    gaps = [(a.end, b.start) for a, b in zip(cues, cues[1:]) if b.start - a.end > GAP]
    out += [say("A long stretch without subtitles: {_clock}-{_clock2}.", _clock=_clock(a), _clock2=_clock(b)) for a, b in gaps[:3]]
    return out
