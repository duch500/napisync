"""Optional: tell Plex and/or Jellyfin about a subtitle Subarr wrote, so it shows up right away."""
import logging
import os
import re

import httpx

from . import settings

log = logging.getLogger("subarr.mediaserver")


def refresh(path):
    _plex(path)
    _jellyfin(path)


def _plex(path):
    url = (settings.get("plex_url") or "").rstrip("/")
    token = settings.get("plex_token")
    if not (url and token and path):
        return
    folder = os.path.dirname(settings.map_path(path, "plex_path_mappings"))
    headers = {"X-Plex-Token": token, "Accept": "application/json"}
    try:
        secs = httpx.get(f"{url}/library/sections", headers=headers, timeout=15).json()
        for d in secs.get("MediaContainer", {}).get("Directory", []):
            for loc in d.get("Location", []):
                root = loc.get("path", "").rstrip("/")
                if root and (folder == root or folder.startswith(root + "/")):
                    httpx.get(f"{url}/library/sections/{d['key']}/refresh",
                              params={"path": folder}, headers=headers, timeout=15)
                    return
    except (httpx.HTTPError, ValueError) as e:
        log.warning("plex refresh failed: %s", e.__class__.__name__)


def _jellyfin_at():
    """(address, headers), or (None, None). The old X-Emby-Token header is switched off in new versions of Jellyfin."""
    url = (settings.get("jellyfin_url") or "").rstrip("/")
    key = settings.get("jellyfin_api_key")
    return (url, {"Authorization": f'MediaBrowser Token="{key}"'}) if url and key else (None, None)


def descriptions(app):
    """What Jellyfin says about every film or series, in the language of its library: {("tmdb", "123"): text}.
    Sonarr has them in English only. {}: Jellyfin isn't set up. None: it didn't answer. It asks Jellyfin's database, not the disks."""
    url, headers = _jellyfin_at()
    if not url:
        return {}
    kind = "Series" if app == "sonarr" else "Movie"
    try:
        r = httpx.get(f"{url}/Items", headers=headers, timeout=30, params={
            "recursive": "true", "includeItemTypes": kind, "fields": "Overview,ProviderIds", "enableImages": "false"})
        r.raise_for_status()
        items = r.json()["Items"]
        out = {}
        for i in items:
            ids, text = (i.get("ProviderIds"), i.get("Overview")) if isinstance(i, dict) else (None, None)
            if i and i.get("Type") == kind and isinstance(ids, dict) and isinstance(text, str) and text.strip():
                text = re.sub(r"\s+", " ", re.sub(r"<[^<>]{0,40}>", " ", text)).strip()[:4000]
                out.update({(k.lower(), str(v)): text for k, v in ids.items() if v})
        return out
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError) as e:
        log.warning("jellyfin descriptions failed: %s", e.__class__.__name__)
        return None


def description_of(described, it):
    """The description of one title from Sonarr/Radarr, or None."""
    for name, field in (("tmdb", "tmdbId"), ("tvdb", "tvdbId"), ("imdb", "imdbId")):
        if it.get(field) and (text := (described or {}).get((name, str(it[field])))):
            return text
    return None


def _jellyfin(path):
    url, headers = _jellyfin_at()
    if not (url and path):
        return
    # Jellyfin sees the same files as Plex in most setups; reuse the Plex path mappings
    jpath = settings.map_path(path, "plex_path_mappings")
    try:
        httpx.post(f"{url}/Library/Media/Updated", headers=headers,
                   json={"Updates": [{"Path": jpath, "UpdateType": "Modified"}]}, timeout=15)
    except httpx.HTTPError as e:
        log.warning("jellyfin refresh failed: %s", e.__class__.__name__)
