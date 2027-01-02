"""Settings stored in the database, with environment-variable overrides for secrets."""
import json
import os
import posixpath
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

import httpx

from . import db
from .words import say

DEFAULTS = {
    "ui_language": "en",               # of the pages, notifications and the report: app/i18n.py
    "sonarr_url": "",
    "sonarr_api_key": "",
    "radarr_url": "",
    "radarr_api_key": "",
    # security (mirrors Sonarr/Radarr)
    "auth_method": "forms",            # forms | basic | external
    "auth_required": "enabled",        # enabled | disabled_for_local
    "local_names": "",                 # names of the server that count as local, besides the obvious ones
    "api_key": "",
    "webhook_token": "",               # only its SHA-256: the token itself is shown once, when it's made
    "secret_key": "",
    # behaviour
    "dry_run": True,                   # check and report only; nothing is written
    "scan_interval_min": 360,
    "path_mappings": "",               # lines of  /path/in/sonarr=/path/in/subarr
    "subtitle_language": "eng",        # the subtitle languages you want: each file is checked for both
    "second_language": "",             # empty: only the first one
    "home_language": "",               # videos with audio only in this language need no subtitles
    "more_languages": [],              # any number of others
    "auto_fix": False,                 # re-time out-of-sync subtitles
    "listen_whole": True,              # results in doubt: listen to the whole film, once (whole.py)
    "autopilot": False,                # ...and write what that finds without asking; what can't be corrected goes to Bazarr
    "auto_generate_missing": False,    # generate when there is no subtitle at all
    "auto_generate_bad": False,        # generate when a subtitle can't be fixed (wrong episode, different cut...)
    "monitor_new": False,              # new shows/movies from Sonarr/Radarr start monitored
    "assume_untagged_sidecar": True,   # a sidecar with no language in its name counts as your language
    "check_forced": False,
    "trust_disc_subs": True,           # picture subtitles (PGS/VobSub) count as good unless their timing is clearly off             # forced subtitles only cover a few lines: skipped by default
    # subtitle clean-up: keep only your language (one regular, one SDH, one forced) plus "also keep" languages
    "keep_sdh_forced": True,           # "Remove other subtitles" keeps one SDH and one forced in your language
    "clean_codes": False,              # remove \h, \N, {\i1} etc. from SRT/VTT files (players show them as text)
    "subs_only_mine": False,
    "subs_also_keep": "",
    "remove_bad_embedded": False,      # remux out an embedded track that was out of sync (sidecar written instead)
    # bazarr: try a better human-made subtitle before generating
    "bazarr_url": "",
    "bazarr_api_key": "",
    "bazarr_replace": False,           # when a subtitle can't be fixed (or is missing and generation is on)
    # anime: subtitles translated from the Japanese don't match an English dub word for word
    "anime_detect": True,              # Sonarr series type Anime, an "anime" tag, or genre Anime
    "anime_auto_generate": False,      # let Whisper generate for anime on its own (otherwise only Bazarr is asked)
    "anime_dub_tolerance": 0.75,       # seconds of slack when only a dub can be checked against
    "bazarr_set_profile": True,        # Try Bazarr gives a show with no languages profile one with your language
    "bazarr_profile": "",              # which one (name or ID); empty: one that's only your language
    "bazarr_candidates": 3,            # downloads to try per file before generating
    "bazarr_daily_limit": 20,          # downloads per day, all files together (provider quotas)
    # dubbarr (the sister app): shares what each audio track really is, takes turns rewriting videos
    "dubbarr_url": "",
    "dubbarr_api_key": "",
    "dubbarr_nodub": True,             # files with no audio in your language get their subtitles looked after,
                                       # even if the show isn't monitored here
    # sync check
    "check_clips": 5,                  # good clips wanted per file
    "min_clips": 3,                    # fewer than this -> Needs review
    "clip_seconds": 30,
    "sync_tolerance": 0.35,            # seconds; how closely the spots must agree to call it a shift, drift or cut
    "accept_late": 0.3,                # seconds; up to this late counts as in sync
    "accept_early": 0.7,               # seconds; up to this early counts as in sync
    "skip_edges_sec": 120,             # skip the first/last N seconds (openings, credits)
    # whisper
    "whisper_device": "auto",          # auto | cpu | cuda
    "check_model": "small",
    "speech_engine": "whisper",        # whisper | tinyasr: who listens when checking (writing subtitles is always Whisper)
    "generate_model": "auto",          # auto: large-v3-turbo with a GPU, small on a CPU
    "cpu_threads": 0,
    "whisper_idle_minutes": 5,         # stop the Whisper process after this long idle (frees the GPU/RAM)                  # 0 = let faster-whisper decide
    "quiet_hours": "10-19",            # full generation only runs in these hours (empty = any time)
    "check_hours": "10-19",            # work on its own, scans included, only in these hours (empty = any time)
    "check_days": [0, 1, 2, 3, 4, 5, 6],  # weekdays automatic work may run (0 = Monday)
    "time_zone": "",                   # for the schedule and every time shown; empty: TZ from the environment
    "max_line_chars": 42,
    # clips for judging by ear, made when you ask for them
    "clips_auto": False,               # make them right away for a file that needs review
    "clip_max_mb": 1024,               # all clips together; the oldest go first
    "clip_max_days": 14,
    # backups
    "video_backup_days": 7,            # original videos (before a bad embedded track was removed): big, so shorter
    # notifications (Apprise URLs, one per line)
    "notify_urls": "",
    "notify_events": [],               # about single files; the weekly report comes without them
    "weekly_report": True,             # Saturday 19:00
    # plex / jellyfin (optional)
    "plex_url": "",
    "plex_token": "",
    "plex_path_mappings": "",
    "jellyfin_url": "",
    "jellyfin_api_key": "",
    "last_backup": 0,
    "last_report": "",
    "monitor_optin_done": False,
    "picture_check_done": False,
    "gen_auto_done": False,
}

class DryRun(Exception):
    """Something tried to change files or another app while dry run is on."""


def guard_dry_run(what):
    """Called right before any change. The last line of defence: jobs queued earlier end up here too."""
    if get("dry_run"):
        raise DryRun(say("Dry run: {what} - skipped, nothing was changed.", what=what))


SECRET_KEYS = {"sonarr_api_key", "radarr_api_key", "bazarr_api_key", "dubbarr_api_key", "plex_token", "jellyfin_api_key", "secret_key", "api_key",
               "webhook_token"}

ENV_OVERRIDES = {
    "sonarr_url": "SONARR_URL",
    "sonarr_api_key": "SONARR_API_KEY",
    "radarr_url": "RADARR_URL",
    "radarr_api_key": "RADARR_API_KEY",
    "bazarr_url": "BAZARR_URL",
    "dubbarr_url": "DUBBARR_URL",
    "dubbarr_api_key": "DUBBARR_API_KEY",
    "bazarr_api_key": "BAZARR_API_KEY",
    "plex_url": "PLEX_URL",
    "plex_token": "PLEX_TOKEN",
    "jellyfin_url": "JELLYFIN_URL",
    "jellyfin_api_key": "JELLYFIN_API_KEY",
    "whisper_device": "WHISPER_DEVICE",
    "api_key": "SUBARR_API_KEY",
    "local_names": "NAPISYNC_LOCAL_NAMES",
}

# Each saved key belongs to the address it was saved with.
KEY_OF = {"sonarr_url": "sonarr_api_key", "radarr_url": "radarr_api_key", "bazarr_url": "bazarr_api_key",
          "dubbarr_url": "dubbarr_api_key", "jellyfin_url": "jellyfin_api_key", "plex_url": "plex_token"}
KEY_AGAIN = say("Enter the API key as well: the saved one is only for the address it was saved with.")
KEY_FIXED = say("The key for this address comes from the .env file, so change the address there, too.")


def _secret_file(var):
    """Support Docker secrets: FOO_FILE=/run/secrets/foo."""
    path = os.environ.get(var + "_FILE")
    if path and os.path.isfile(path):
        with open(path) as f:
            return f.read().strip()
    return None


def without_keys(env):
    """The environment for a program that has no use for keys and addresses."""
    no = {v + end for v in ENV_OVERRIDES.values() for end in ("", "_FILE")} - {"WHISPER_DEVICE"}
    return {k: v for k, v in env.items() if k not in no}


def env_value(key):
    var = ENV_OVERRIDES.get(key)
    if not var:
        return None
    return _secret_file(var) or os.environ.get(var) or None


def get(key):
    ev = env_value(key)
    if ev is not None:
        return ev
    row = db.q1("SELECT value FROM settings WHERE key=?", (key,))
    if row is None:
        return DEFAULTS.get(key)
    try:
        return json.loads(row["value"])
    except ValueError:
        return row["value"]


def place(url):
    """(scheme, server, port), read the way the requests themselves read it. None: not an address."""
    try:
        u = httpx.URL(str(url or "").strip())
        return (u.scheme, u.host.lower(), u.port or {"http": 80, "https": 443}.get(u.scheme)) if u.host else None
    except (httpx.InvalidURL, ValueError, TypeError):
        return None


def key_fits(url_key, url):
    """May the saved key go to this address? A key from the environment with no address saved yet: there it's the first one."""
    saved = get(url_key)
    if not saved:
        return env_value(KEY_OF[url_key]) is not None
    return saved == url or place(url) is not None and place(saved) == place(url)


def local_names():
    """The names from Settings, as they show up in an address: without http://, port and the rest."""
    names = (re.sub(r"^\w+://", "", n) for n in re.split(r"[\s,;]+", str(get("local_names") or "").lower()))
    return {n for n in (re.sub(r"[:/].*$", "", n).strip(".") for n in names) if n}


_secrets, _last_secrets = None, []


def secret_values():
    """What must never show up in a log. Kept in memory: every log line asks."""
    global _secrets, _last_secrets
    if _secrets is None:
        try:
            vals = [str(get(k) or "") for k in SECRET_KEYS]
            vals += [u.strip() for u in (get("notify_urls") or "").splitlines()]   # Apprise puts tokens in its URLs
        except sqlite3.Error:        # the database doesn't answer: that has to be possible to log, and the keys are the ones from before
            return _last_secrets
        _secrets = sorted((v for v in vals if len(v) >= 6), key=len, reverse=True)
        _last_secrets = _secrets
    return _secrets


def set(key, value):  # noqa: A001
    global _secrets
    _secrets = None
    db.x("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
         (key, json.dumps(value)))
    _secrets = None      # somebody may have asked for them in between


def all_public():
    """Settings for the UI. Secrets are masked and never sent to the browser."""
    out = {}
    for k in DEFAULTS:
        v = get(k)
        out[k] = mask(v) if k in SECRET_KEYS else "\n".join(map(mask_url, _lines(v))) if k == "notify_urls" else v
        out[k + "_from_env"] = env_value(k) is not None
    return out


def _lines(v):
    return [u.strip() for u in str(v or "").splitlines() if u.strip()]


def mask_url(url):
    """A notification address: its kind and its last few characters, enough to tell two apart."""
    kind, _, rest = url.partition("://")
    return f"{kind if rest else ''}://{'•' * 8}{rest[-4:] if len(rest) >= 24 else ''}"


def unmask_urls(text):
    """What the settings page sends back: masked lines stand for the addresses kept here. None: one of them is unknown."""
    known, out = _lines(get("notify_urls")), []
    for line in _lines(text):
        if "•" in line:
            line = next((u for u in known if mask_url(u) == line), None)
            if line is None:
                return None
            known.remove(line)
        out.append(line)
    return "\n".join(out)


def mask(v):
    if not v:
        return ""
    return "•" * 8 + str(v)[-4:]


def keep_polish():
    """A database from before 0.8.0, when all of this was fixed: it stays as it was, whatever the defaults are now."""
    if get("monitor_optin_done") or db.q1("SELECT 1 FROM items LIMIT 1"):
        for key, was in (("ui_language", "pl"), ("subtitle_language", "pol"), ("second_language", "eng"), ("home_language", "pol")):
            if not db.q1("SELECT 1 FROM settings WHERE key=?", (key,)):
                set(key, was)
    else:      # a new one: kept in the database, or the next start would take it for an old one
        for key in ("ui_language", "subtitle_language", "second_language", "home_language"):
            if not db.q1("SELECT 1 FROM settings WHERE key=?", (key,)):
                set(key, DEFAULTS[key])


def ensure_bootstrap():
    keep_polish()
    apply_zone()
    if not get("monitor_optin_done"):
        # v0.3: monitoring is opt-in per show. Libraries synced by earlier versions had everything on:
        # turn it all off, and forget errors from before (mostly path problems).
        db.x("UPDATE items SET enabled=0")
        db.x("UPDATE files SET status='unchecked', detail=NULL, sig=NULL WHERE status IN ('error','unchecked','review')")
        db.x("UPDATE items SET summary='{}', state='none'")
        set("monitor_optin_done", True)
    if not get("gen_auto_done"):
        if get("generate_model") == "small":
            set("generate_model", "auto")
        set("gen_auto_done", True)
    if not get("picture_check_done"):
        # v0.4: picture subtitles get a timing check and can be trusted: look at them again
        db.x("UPDATE files SET status='unchecked', sig=NULL WHERE status='image_only'")
        set("picture_check_done", True)
    if not get("secret_key"):
        set("secret_key", secrets.token_urlsafe(48))
    if not get("api_key"):
        set("api_key", secrets.token_hex(16))


def path_mappings(key="path_mappings", text=None):
    """text: mappings that haven't been saved yet."""
    maps = []
    for line in (get(key) or "" if text is None else text).splitlines():
        if "=" in line:
            a, b = line.split("=", 1)
            a, b = a.strip(), b.strip()
            if a and b:
                maps.append((a.rstrip("/"), b.rstrip("/")))
    return maps


def map_path(path, key="path_mappings", text=None):
    """Translate a path as Sonarr/Radarr sees it into a path inside this container."""
    if not path:
        return None
    for src, dst in path_mappings(key, text):
        if path == src or path.startswith(src + "/"):
            rest = path[len(src):]
            return dst + (posixpath.normpath("/" + rest) if ".." in rest.split("/") else rest)      # never above that folder
    return path


_TZ = os.environ.get("TZ") or ""


def server_zone():
    """The zone from the environment, or Poland's when it isn't set."""
    return _TZ or "Europe/Warsaw"


def local_now():
    """The time the schedule goes by: the zone from Settings, else the server's."""
    try:
        return datetime.now(ZoneInfo(get("time_zone") or os.environ.get("TZ") or "Europe/Warsaw"))
    except (KeyError, ValueError, OSError):   # an unknown zone name
        return datetime.now()


def apply_zone():
    """The rest of the program (times on the pages, names of copies) goes by the process's own zone: make it the same."""
    zone = get("time_zone") or _TZ
    if zone:
        os.environ["TZ"] = zone
    else:
        os.environ.pop("TZ", None)
    if hasattr(time, "tzset"):        # not on Windows
        time.tzset()


@lru_cache(maxsize=1)
def zones():
    return sorted(z for z in available_timezones() if "/" in z and not z.startswith(("Etc/", "posix/", "right/", "SystemV/", "US/"))) + ["UTC"]


def allowed_days(dt):
    days = get("check_days")
    return not isinstance(days, list) or not days or dt.weekday() in days


def checks_allowed(dt):
    """Automatic checks may run now (schedule: days + hours)."""
    return allowed_days(dt) and _in_hours("check_hours", dt.hour)


def generation_allowed(dt):
    """Automatic full generation may run now (its own hours, on the same days)."""
    return allowed_days(dt) and _in_hours("quiet_hours", dt.hour)


def next_open(allowed, dt):
    """When `allowed` (checks_allowed, generation_allowed) starts to hold, in words: "10:00", "Mon 10:00". "" if never."""
    at = dt.replace(minute=0, second=0, microsecond=0)
    for n in range(1, 8 * 24):
        t = at + timedelta(hours=n)
        if allowed(t):
            from . import i18n
            return (i18n.t(i18n.DAYS[t.weekday()]) + " " if n > 24 else "") + f"{t.hour}:00"
    return ""


def in_quiet_hours(hour):
    return _in_hours("quiet_hours", hour)


def _in_hours(key, hour):
    """True inside an "a-b" hour window (wraps past midnight). Empty = any time."""
    v = (get(key) or "").strip()
    if not v or "-" not in v:
        return True
    try:
        a, b = (int(x) % 24 for x in v.split("-", 1))
    except ValueError:
        return True
    if a == b:
        return True
    return a <= hour < b if a < b else (hour >= a or hour < b)
