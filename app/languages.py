"""Languages Subarr knows: canonical ISO 639-2 code -> (name, aliases, Whisper code, unused).

Aliases cover what Sonarr/Radarr, ffprobe, subtitle file names and Whisper may report.
"""
from contextlib import contextmanager
from contextvars import ContextVar

from . import settings

LANGS = {
    "eng": ("English", ["en", "english", "en-us", "en-gb"], "en",
            r"eng(lish)?([ ._-]?dub(bed)?)?|dubbed|en\+ja|ja\+en"),
    "jpn": ("Japanese", ["ja", "japanese", "jp"], "ja", r"jpn|japanese|jap|raw"),
    "spa": ("Spanish", ["es", "spanish", "español", "espanol", "spanish (latino)", "es-419", "es-mx", "es-es", "esp"], "es",
            r"spa(nish)?|esp(a[nñ]ol)?|latino|lat|castellano|cast"),
    "por": ("Portuguese", ["pt", "portuguese", "pt-br", "pt-pt", "portuguese (brazil)", "português", "portugues"], "pt",
            r"por(tuguese)?|pt[ ._-]?br|dublado|portugu[eê]s"),
    "fre": ("French", ["fr", "fra", "french", "français", "francais", "fr-ca", "fr-fr"], "fr",
            r"fre(nch)?|fra|vff?|vfq|vf2|truefrench|fran[cç]ais"),
    "ger": ("German", ["de", "deu", "german", "deutsch"], "de", r"ger(man)?|deu(tsch)?"),
    "ita": ("Italian", ["it", "italian", "italiano"], "it", r"ita(lian(o)?)?"),
    "kor": ("Korean", ["ko", "korean"], "ko", r"kor(ean)?"),
    "chi": ("Chinese", ["zh", "zho", "chinese", "mandarin", "cantonese", "zh-cn", "zh-tw", "cmn", "yue"], "zh",
            r"chi(nese)?|chs|cht|mandarin|cantonese"),
    "rus": ("Russian", ["ru", "russian"], "ru", r"rus(sian)?"),
    "hin": ("Hindi", ["hi", "hindi"], "hi", r"hin(di)?"),
    "ara": ("Arabic", ["ar", "arabic"], "ar", r"ara(bic)?"),
    "pol": ("Polish", ["pl", "polish", "polski"], "pl", r"pol(ish|ski)?|pl"),
    "dut": ("Dutch", ["nl", "nld", "dutch", "nederlands", "flemish"], "nl", r"dut(ch)?|nl|nld"),
    "tur": ("Turkish", ["tr", "turkish", "türkçe"], "tr", r"tur(kish)?"),
    "swe": ("Swedish", ["sv", "swedish", "svenska"], "sv", r"swe(dish)?|sv"),
    "nor": ("Norwegian", ["no", "nb", "nn", "nob", "nno", "norwegian", "norsk"], "no", r"nor(wegian)?|norsk"),
    "dan": ("Danish", ["da", "danish", "dansk"], "da", r"dan(ish)?|dansk"),
    "fin": ("Finnish", ["fi", "finnish", "suomi"], "fi", r"fin(nish)?"),
    "tha": ("Thai", ["th", "thai"], "th", r"tha(i)?"),
    "vie": ("Vietnamese", ["vi", "vietnamese"], "vi", r"vie(tnamese)?"),
    "ind": ("Indonesian", ["id", "indonesian"], "id", r"ind(onesian)?"),
    "heb": ("Hebrew", ["he", "iw", "hebrew"], "he", r"heb(rew)?"),
    "ukr": ("Ukrainian", ["uk", "ukrainian"], "uk", r"ukr(ainian)?"),
    "cze": ("Czech", ["cs", "ces", "czech"], "cs", r"cze(ch)?|cz"),
    "slo": ("Slovak", ["sk", "slk", "slovak"], "sk", r"slo(vak)?|slk"),
    "hrv": ("Croatian", ["hr", "croatian"], "hr", r"hrv|croatian"),
    "slv": ("Slovenian", ["sl", "slovenian"], "sl", r"slv|slovenian"),
    "hun": ("Hungarian", ["hu", "hungarian", "magyar"], "hu", r"hun(garian)?"),
    "gre": ("Greek", ["el", "ell", "greek"], "el", r"gre(ek)?"),
    "rum": ("Romanian", ["ro", "ron", "romanian"], "ro", r"rum|ron|romanian"),
    "tam": ("Tamil", ["ta", "tamil"], "ta", r"tam(il)?"),
    "tel": ("Telugu", ["te", "telugu"], "te", r"tel(ugu)?"),
    "fil": ("Filipino", ["tl", "tgl", "tagalog", "filipino"], "tl", r"fil(ipino)?|tagalog"),
}

_ALIAS = {}
for _code, (_name, _aliases, _w, _rx) in LANGS.items():
    for a in [_code, _name.lower(), _w] + _aliases:
        _ALIAS.setdefault(a.lower(), _code)
# extra spellings seen in subtitle file names
for a, c in (("enus", "eng"), ("engb", "eng"), ("pob", "por"), ("ptbr", "por"), ("esla", "spa"), ("zht", "chi"),
             ("zhs", "chi"), ("chs", "chi"), ("cht", "chi"), ("fra", "fre"), ("deu", "ger"), ("nld", "dut")):
    _ALIAS.setdefault(a, c)
# Codes and names of languages that aren't checked. A file marked with one is in that language, not in "no language".
_OTHER = set("""
aa ab ae af ak am an as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cu cv cy dv dz ee eo et eu fa ff fj fo fy ga
gd gl gn gu gv ha ho ht hy hz ia ie ig ii ik is iu jv ka kg ki kj kk kl km kn kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg
mh mi mk ml mn mr ms mt my na nd ne ng nr nv ny oc oj om or os pa pi ps qu rm rn rw sa sc sd se sg si sm sn so sq sr ss st su
sw ta tg ti tk tn to tt tw ty ug ur uz ve vo wa wo xh yi yo za zu
afr alb sqi amh arm hye aze baq eus bel ben bos bul bur mya cat est fao geo kat gle glg guj hat ice isl jav kan kaz khm kur kir
lao lat lav lit ltz mac mkd mal mar may msa mon mne nep pan per fas pus sin som srp scc sun swa tat urd uzb wel cym yid zul
afrikaans albanian armenian azerbaijani basque belarusian bengali bosnian bulgarian burmese catalan estonian georgian icelandic
irish kazakh khmer lao latvian lithuanian macedonian malay malayalam mongolian montenegrin nepali persian farsi serbian sinhala
swahili urdu uzbek welsh
""".split()) - set(_ALIAS)
UNKNOWN = {"", "und", "unknown", "undetermined", "zxx", "mis", "?", "mul"}


def canonical(code):
    """Any reported code/name -> canonical 3-letter code, '' for unknown, or the raw value if unrecognised."""
    c = (code or "").strip().lower()
    if c in UNKNOWN:
        return ""
    return _ALIAS.get(c, c)


def known(code):
    return canonical(code) in LANGS


def other(code):
    """Is it the code or name of a language that isn't on the list?"""
    return code in _OTHER


def name(code):
    return LANGS.get(code, (code.upper(),))[0] if code else "Unknown"


def short(code):
    return code.upper()[:3] if code else "UND"


def choices():
    return sorted(((c, v[0]) for c, v in LANGS.items()), key=lambda x: (x[0] != "eng", x[1]))


_working_on = ContextVar("language", default=None)
HOME = "pol"    # films with only this audio need no subtitles


def wanted():
    """The languages whose subtitles are checked: one or two."""
    first = settings.get("subtitle_language")
    second = settings.get("second_language")
    return list(dict.fromkeys(c for c in (first, second) if c in LANGS)) or ["eng"]


def primary():
    """The language being worked on right now, else the first of those checked."""
    return _working_on.get() or wanted()[0]


@contextmanager
def using(code):
    token = _working_on.set(code)
    try:
        yield
    finally:
        _working_on.reset(token)


def whisper_code(code):
    """canonical code -> the code Whisper uses ('eng' -> 'en')."""
    return LANGS.get(code, (None, None, None))[2]


def file_code(code):
    """The language token written into subtitle file names (Plex/Jellyfin/Bazarr use 2-letter codes)."""
    return whisper_code(code) or code
