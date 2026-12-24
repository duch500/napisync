"""Optional: tell Plex and/or Jellyfin about a subtitle Subarr wrote, so it shows up right away."""
import logging
import os
import re

import httpx

from . import db, i18n, net, settings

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
        r = net.request("GET", f"{url}/library/sections", headers=headers, timeout=15)
        r.raise_for_status()
        for d in r.json().get("MediaContainer", {}).get("Directory", []):
            for loc in d.get("Location", []):
                root = loc.get("path", "").rstrip("/")
                if root and (folder == root or folder.startswith(root + "/")):
                    net.request("GET", f"{url}/library/sections/{d['key']}/refresh",
                              params={"path": folder}, headers=headers, timeout=15).raise_for_status()
                    return
    except (httpx.HTTPError, ValueError) as e:
        log.warning("plex refresh failed: %s", _why(e))


def _why(e):
    """Never the message itself: it has the address in it."""
    return f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else e.__class__.__name__


def _jellyfin_at(url=None, key=None):
    """(address, headers), or (None, None). The old X-Emby-Token header is switched off in new versions of Jellyfin."""
    url = (url or settings.get("jellyfin_url") or "").rstrip("/")
    key = key or settings.get("jellyfin_api_key")
    return (url, {"Authorization": f'MediaBrowser Token="{key}"'}) if url and key else (None, None)


def ask_descriptions(app, url, headers):
    """{("tmdb", "123"): text} of every film or series, in the language of the Jellyfin library. Asks its database, not the disks."""
    kind = "Series" if app == "sonarr" else "Movie"
    r = net.request("GET", f"{url}/Items", headers=headers, timeout=30, params={
        "recursive": "true", "includeItemTypes": kind, "fields": "Overview,ProviderIds", "enableImages": "false"})
    r.raise_for_status()
    out = {}
    for i in r.json()["Items"]:
        ids, text = (i.get("ProviderIds"), i.get("Overview")) if isinstance(i, dict) else (None, None)
        if i and i.get("Type") == kind and isinstance(ids, dict) and isinstance(text, str) and text.strip():
            text = re.sub(r"\s+", " ", re.sub(r"<[^<>]{0,40}>", " ", text)).strip()[:4000]
            out.update({(k.lower(), str(v)): text for k, v in ids.items() if v})
    return out


FAULTS = (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError)


def descriptions(app):
    """What Jellyfin says about the titles: Sonarr has descriptions in English only.
    {}: Jellyfin isn't set up. None: it didn't answer."""
    url, headers = _jellyfin_at()
    if not url:
        return {}
    try:
        return ask_descriptions(app, url, headers)
    except FAULTS as e:
        log.warning("jellyfin descriptions failed: %s", e.__class__.__name__)
        return None


def jellyfin_on():
    return bool(_jellyfin_at()[0])


KINDS = {"radarr": "Movie", "sonarr": "Episode"}


def compare_paths(url, headers, mappings=None):
    """(agree, in words): does Jellyfin know the files by the paths it will be told? It answers "fine" even to a path it
    has never heard of. Asks its database and ours, not the disks."""
    r = net.request("GET", f"{url}/Items", headers=headers, timeout=60, params={
        "recursive": "true", "includeItemTypes": ",".join(KINDS.values()), "fields": "Path", "enableImages": "false",
        "enableUserData": "false"})
    r.raise_for_status()
    theirs = {kind: {i["Path"] for i in r.json()["Items"] if isinstance(i, dict) and i.get("Type") == kind and i.get("Path")}
              for kind in KINDS.values()}
    if not any(theirs.values()):
        return True, i18n.t("Jellyfin has no movies or episodes yet, so the paths can't be compared.")
    known = total = 0
    strange = []
    for app, kind in KINDS.items():
        ours = {settings.map_path(f["path"], "plex_path_mappings", mappings) for f in db.q("SELECT path FROM files WHERE app=?", (app,)) if f["path"]}
        both = ours & theirs[kind]
        if ours and theirs[kind] and not both:
            names = {os.path.basename(p): p for p in ours}
            theirs_, ours_ = next(((p, names[os.path.basename(p)]) for p in sorted(theirs[kind]) if os.path.basename(p) in names),
                                  (min(theirs[kind]), min(ours)))
            return False, (i18n.t("Jellyfin sees the files under other paths. Napisync will send it: {ours_}, but Jellyfin has: {theirs_}. Correct this in the “Jellyfin and Plex” paths field.", ours_=ours_, theirs_=theirs_))
        known, total = known + len(both), total + len(ours)
        strange += sorted(map(os.path.basename, ours - both))
    which = i18n.t(" It doesn't know: {strange}. A new file shows up after a library scan in Jellyfin.", strange=', '.join(strange)) if 0 < len(strange) <= 3 else ""
    return True, i18n.t("Jellyfin knows {known} of {total} files.{which}", known=known, total=total, which=which) if total else i18n.t("Napisync has no file list yet, so the paths weren't compared.")


def test_jellyfin(url, key, mappings=None):
    """(works, what to tell you): with the beginning of a description, so that you see its language."""
    at, headers = _jellyfin_at(url, key)
    if not at:
        return False, i18n.t("Enter the address and the API key of Jellyfin.")
    try:
        found = {app: ask_descriptions(app, at, headers) for app in ("radarr", "sonarr")}
        agree, paths = compare_paths(at, headers, mappings)
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        return False, i18n.t("Jellyfin rejected the API key.") if code in (401, 403) else i18n.t("Jellyfin answered with error {code}. Check the address.", code=code)
    except httpx.HTTPError as e:
        return False, i18n.t("Can't connect to Jellyfin ({__name__}). Check the address.", __name__=e.__class__.__name__)
    except FAULTS:
        return False, i18n.t("This doesn't look like an answer from Jellyfin. Check the address.")
    if not agree:
        return False, paths
    films, series = (len(set(found[a].values())) for a in ("radarr", "sonarr"))
    example = next((t for x in found.values() for t in x.values()), "")
    return True, i18n.t("descriptions of movies: {films}, series: {series}", films=films, series=series) + (i18n.t(". For example: “{example}”", example=example[:80]) if example else "") + f". {paths}"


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
        net.request("POST", f"{url}/Library/Media/Updated", headers=headers,
                   json={"Updates": [{"Path": jpath, "UpdateType": "Modified"}]}, timeout=15).raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        log.warning("jellyfin refresh failed: %s", _why(e))
