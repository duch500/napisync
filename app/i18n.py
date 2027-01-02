"""The language of the pages. The code speaks English; app/pl.py holds the Polish.

t("...")    a text for the page, in the language chosen in Settings
say("...")  a sentence that is kept (results, Activity, History): always stored in English, so that it can be shown in
            either language later. tr() turns a stored sentence into the page's language.
A key may start with "something|" to tell two meanings of one English word apart; the page doesn't show that part."""
import glob
import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from functools import lru_cache

from . import languages, pl, settings
from .words import fill, say  # noqa: F401

UI = {"en": "English", "pl": "Polski"}
_now = ContextVar("ui_language", default=None)


def ui():
    """The language in use: that of the page being made, else the one from Settings."""
    code = _now.get() or settings.get("ui_language")
    return code if code in UI else "en"


def page_language(code):
    """For the request being answered; None: the language from Settings."""
    _now.set(code)


@contextmanager
def using(code):
    token = _now.set(code)
    try:
        yield
    finally:
        _now.reset(token)


def _plain(key):
    head, bar, rest = key.partition("|")
    return rest if bar and head.isalpha() and head.islower() else key


def lookup(key):
    """The text as the page's language has it, its {gaps} not filled in yet."""
    if ui() == "pl":
        found = pl.TEXTS.get(key) or pl.MESSAGES.get(key)
        if found:
            return found
    return _plain(key)


def t(key, **kw):
    return fill(lookup(key), kw)


def js_keys():
    """The texts the scripts use: tx("...")."""
    here, keys = os.path.join(os.path.dirname(__file__), "static", "*.js"), []
    for path in sorted(glob.glob(here)):
        with open(path, encoding="utf-8") as f:
            keys += [k.replace('\\"', '"') for k in re.findall(r'\btx\("((?:[^"\\]|\\.)*)"', f.read())]
    return tuple(dict.fromkeys(keys))


_JS = js_keys()


def js_texts():
    """{English: the page's language} for the scripts; nothing when that is English."""
    return {k: text for k in _JS if (text := lookup(k)) != k}


def length(seconds):
    """How long a film is: 1 h 52 min. The same in both languages."""
    m = round(seconds / 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def plural(n, word):
    """3, "file" -> "3 files", or the Polish form for that number."""
    if ui() == "pl":
        one, few, many = pl.PLURALS[word]
        return f"{n} " + (one if n == 1 else few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many)
    return f"{n} {word}" if n == 1 or word in pl.UNCOUNTED else f"{n} {pl.IRREGULAR.get(word, word + 's')}"


# ---------------------------------------------------------------- stored sentences
_ENGLISH = {v[0]: k for k, v in languages.LANGS.items()}


def lang(name):
    """A language's English name -> its name in the page's language."""
    code = _ENGLISH.get(name)
    return langname(code) if code else name


def langname(code):
    if ui() == "pl":
        return languages.polish(code)
    return languages.name(code) if code else "unknown"


def _names(text):
    """"English, German" -> "angielski, niemiecki"; None if these aren't all languages."""
    parts = [p.strip() for p in text.split(",")]
    return ", ".join(languages.polish(_ENGLISH[p]) for p in parts) if all(p in _ENGLISH for p in parts) else None


def _pieces(key):
    """(the fixed parts, the names of the gaps between them, how it may stand in a longer text)"""
    parts = re.split(r"\{(\w+)\}", key)
    where = "start" if key.endswith((": ", ", ")) else "anywhere" if key.endswith((".", ")")) or key.startswith(" ") or ". " in key else "whole"
    return parts[::2], parts[1::2], where


_SENTENCES = [(*_pieces(k), v) for k, v in sorted(pl.MESSAGES.items(), key=lambda kv: -len(re.sub(r"\{\w+\}", "", kv[0])))]


def _find(text, fixed, where, pos):
    """[start, end, what's in the gaps] of the sentence at or after pos, or None. Plain searching: a pattern with several gaps
    can take forever on a strange text."""
    start = text.find(fixed[0], pos)
    if start < 0 or (where != "anywhere" and start):
        return None
    at, inside = start + len(fixed[0]), []
    for i, part in enumerate(fixed[1:], 1):
        last = i == len(fixed) - 1
        end = len(text) if last and not part else len(text) - len(part) if last and where == "whole" else text.find(part, at)
        if end < at or not text.startswith(part, end):
            return None
        inside.append(text[at:end])
        at = end + len(part)
    return None if where == "whole" and at != len(text) else (start, at, inside)


def _swap(text, fixed, names, where, to, deep):
    if not all(part in text for part in fixed):
        return text
    out, pos = "", 0
    while pos <= len(text) and (hit := _find(text, fixed, where, pos)) and hit[1] > pos:
        out += text[pos:hit[0]] + fill(to, {n: _polish(v, deep + 1) if v else "" for n, v in zip(names, hit[2])})
        pos = hit[1]
        if where != "anywhere":
            break
    return out + text[pos:]


RULES = [(re.compile(a), b) for a, b in pl.RULES]
_TWO = re.compile(r"(?<!\.)\.\.(?!\.)")
_SECONDS = re.compile(r"(?<![\w.])([+−-]?)(\d+)(?:\.(\d+))? ?s\b")


def _seconds(m):
    return {"-": "−", "−": "−", "+": "+"}.get(m[1], "") + m[2] + ("," + m[3] if m[3] else "") + " s"


def _polish(text, deep=0):
    whole = pl.MESSAGES.get(text) or _names(text)
    if whole:
        return whole
    if deep < 4:
        for fixed, names, where, to in _SENTENCES:
            text = _swap(text, fixed, names, where, to, deep)
    head, colon, rest = text.partition(": ")
    if head in pl.MESSAGES:        # "Checking: Harbour S01E05"
        text = pl.MESSAGES[head] + colon + rest
    for rx, to in RULES:
        text = rx.sub(to, text)
    return text


@lru_cache(4000)
def _shown(text):
    return _TWO.sub(".", _SECONDS.sub(_seconds, _polish(text)))


def tr(text):
    """A stored sentence in the page's language. One nobody foresaw is shown as it is."""
    if not text:
        return ""
    return _shown(str(text)) if ui() == "pl" else str(text)


# ---------------------------------------------------------------- numbers and dates
def num(text):
    """'0.35' -> '0,35' where that's how it's written"""
    return str(text).replace(".", ",") if ui() == "pl" else str(text)


def secs(x, digits=2):
    """-0.5 -> '−0.50 s'"""
    return num(f"{x:+.{digits}f} s".replace("-", "−"))


def size(b):
    return num(f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB" if b >= 1e7 or not b else f"{b / 1e6:.1f} MB")


def ago(ts):
    if not ts:
        return t("never|never")
    d = int(time.time() - ts)
    ahead, d = d < 0, abs(d)
    if d < 60:
        return t("in a moment") if ahead else t("just now")
    n = f"{d // 60} min" if d < 3600 else t("{n} h", n=d // 3600) if d < 86400 else plural(d // 86400, "day")
    return t("in {time}", time=n) if ahead else t("{time} ago", time=n)


def when(ts):
    if not ts:
        return ""
    d, today = datetime.fromtimestamp(ts), datetime.now().date()
    day = {today: t("today"), today - timedelta(days=1): t("yesterday")}.get(d.date())
    if not day:
        day = d.strftime("%d.%m" if d.year == today.year else "%d.%m.%Y") if ui() == "pl" else \
            f"{d.day} {d.strftime('%b')}" + (f" {d.year}" if d.year != today.year else "")
    return f"{day}, {d.strftime('%H:%M')}"


# ---------------------------------------------------------------- words with a fixed place
STATUS = {      # status: (label, colour)
    "in_sync": ("In sync", "ok"),
    "fixed": ("Fixed", "ok"),
    "generated": ("Generated", "ok"),
    "trusted": ("From a disc, counted as good", "ok"),
    "replaced": ("Replaced by Bazarr", "ok"),
    "bazarr_queued": ("Bazarr is looking", "rep"),
    "bazarr_wait": ("Waiting for Bazarr", "rep"),
    "out_of_sync": ("Out of sync", "miss"),
    "bad": ("Can't be fixed", "miss"),
    "missing": ("No subtitles", "miss"),
    "review": ("Needs review", "rev"),
    "image_only": ("Picture subtitles only", "rev"),
    "gen_queued": ("Generating", "rep"),
    "error": ("Error", "gave"),
    "unchecked": ("Not checked", "off"),
    "ignored": ("Ignored", "off"),
    "na": ("Not applicable", "off"),
}


def status(code):
    label, colour = STATUS.get(code, (code, "off"))
    return t(label), colour


DOING = {"full_scan": "Syncing the library", "list_library": "Getting the list of titles", "list_item": "Getting the list of files",
         "hook_item": "now|Syncing", "sync_item": "now|Syncing", "check": "now|Checking", "check_now": "now|Checking",
         "deep": "Listening to the whole film", "check_once": "now|Checking", "survey_item": "now|Checking", "survey_now": "now|Checking", "fix_now": "now|Fixing",
         "generate": "now|Generating", "generate_now": "now|Generating", "bazarr": "Asking Bazarr", "bazarr_now": "Asking Bazarr",
         "restore": "now|Bringing back", "tidy": "now|Tidying subtitles", "tidy_now": "now|Removing other subtitles",
         "cleanup": "now|Deleting old backups", "confirm_removal": "now|Removing missing titles", "clips": "Making clips",
         "clips_later": "Making clips", "offers": "Asking Bazarr for a list of subtitles", "pick": "Downloading the chosen subtitles",
         "translate": "Translating in Bazarr", "human_now": "now|Looking for a human translation in Bazarr", "human": "now|Looking for a human translation in Bazarr", "late": "Checking late subtitles from Bazarr",
         "late_now": "Checking late subtitles from Bazarr", "adjust": "now|Shifting", "set_aside": "now|Putting a file aside", "guard": "now|Guarding subtitles", "guard_restore": "now|Bringing back guarded subtitles",
         "cc_item": "now|Looking for CC", "cc_item_now": "now|Looking for CC", "cut_cc": "now|Cutting CC",
         "drop_original": "now|Deleting the original of a movie", "clear_backups": "now|Deleting backups"}

SETTINGS = {
    "ui_language": "Language of the pages", "home_language": "Audio that needs no subtitles",
    "dry_run": "Dry run", "auto_fix": "Fix timing without asking", "listen_whole": "Listen to the whole video when in doubt", "autopilot": "Settle doubtful ones without asking", "monitor_new": "Monitor new titles", "bazarr_replace": "Look in Bazarr",
    "bazarr_set_profile": "Add titles to Bazarr", "bazarr_profile": "Profile in Bazarr", "bazarr_candidates": "Subtitles to try",
    "bazarr_daily_limit": "Downloads per day", "subtitle_language": "First language", "second_language": "Second language",
    "more_languages": "Further languages", "assume_untagged_sidecar": "File with no language in its name", "trust_disc_subs": "Trust subtitles from discs",
    "check_forced": "Forced subtitles", "clean_codes": "Remove junk codes", "anime_detect": "Treat anime differently",
    "anime_dub_tolerance": "Difference for an anime dub", "check_days": "Working days", "check_hours": "Working hours", "time_zone": "Time zone",
    "local_names": "Names of the server", "scan_interval_min": "Library scan every (min)", "check_clips": "Spots per file", "min_clips": "Fewest good spots",
    "clip_seconds": "Length of a sample", "skip_edges_sec": "Skipped start and end", "accept_late": "Allowed lateness",
    "accept_early": "Allowed earliness", "sync_tolerance": "Agreement of the spots", "whisper_device": "Whisper's device",
    "check_model": "Model for checking", "speech_engine": "Engine for checking", "cpu_threads": "CPU threads", "whisper_idle_minutes": "Freeing the memory",
    "clips_auto": "Clips ahead of time", "clip_max_mb": "Space for clips", "clip_max_days": "Clips kept for",
    "weekly_report": "Weekly report", "notify_events": "Notifications about", "notify_urls": "Notification addresses", "auth_method": "Login method",
    "auth_required": "Login required", "path_mappings": "Paths", "plex_path_mappings": "Paths of Jellyfin and Plex",
    "sonarr_url": "Sonarr address", "radarr_url": "Radarr address", "bazarr_url": "Bazarr address", "jellyfin_url": "Jellyfin address",
    "plex_url": "Plex address", "sonarr_api_key": "Sonarr key", "radarr_api_key": "Radarr key", "bazarr_api_key": "Bazarr key",
    "jellyfin_api_key": "Jellyfin key", "plex_token": "Plex token"}

EVENTS = {"fixed": "Fixed subtitles", "generated": "Generated subtitles", "review": "A file to review", "failed": "A fix that failed"}
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_SHOWN = {True: "yes", False: "no", "": "empty", None: "empty", "enabled": "always", "disabled_for_local": "outside the local network",
          "forms": "form", "basic": "browser window", "external": "reverse proxy"}


def setting(key):
    return t(SETTINGS[key]) if key in SETTINGS else key


def value(key, v):
    """A setting's value, in words."""
    if key in ("subtitle_language", "second_language", "more_languages", "home_language"):
        return ", ".join(langname(c) for c in ([v] if isinstance(v, str) else v or []) if c) or t("none")
    if key == "ui_language":
        return UI.get(v, v)
    if key == "check_days":
        return ", ".join(t(DAYS[d]).lower() if ui() == "pl" else DAYS[d] for d in v or [] if d in range(7)) or t("none")
    if key == "notify_events":
        return ", ".join(t(EVENTS[e]).lower() if e in EVENTS else e for e in v or []) or t("nothing")
    if key.endswith("_url") and v:
        return re.sub(r"://[^/@]*@", "://•••@", str(v))        # http://user:password@server
    if isinstance(v, (bool, str, type(None))):
        return t(_SHOWN[v]) if v in _SHOWN else v
    return num(v)
