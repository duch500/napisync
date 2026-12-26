"""Bazarr client (API of Bazarr 1.6: the one its own web pages use).

Subarr uses Bazarr to replace a bad subtitle with a better human-made one before it falls back to Whisper:
  - candidates:  GET  /api/providers/episodes?episodeid=   (or /providers/movies?radarrid=)
  - download:    POST /api/providers/episodes               (one candidate, by its search-result ID)
  - history:     GET  /api/episodes/history?episodeid=      (who downloaded which file: provider + subs_id)
  - blacklist:   POST /api/episodes/blacklist               (Bazarr deletes the file, never picks it again,
                                                             and searches for another one itself)
  - translation: PATCH /api/subtitles                       (one subtitle file, or a track inside the video)
  - its queue:   GET  /api/system/jobs
  - providers:   GET  /api/providers                        (which of them rest, because a limit is used up)
  - translator:  GET  /api/system/settings                  (which one is chosen; the answer has all its passwords in it, see translator())

A download, the search after a blacklisting and a translation only join Bazarr's queue: the answer comes at once, the file
later. So whoever orders one of them has to wait() for it.
"""
import logging
import os
import re
import time

import httpx

from . import net, redact, settings
from .words import say

log = logging.getLogger("subarr.bazarr")


POLL = 2.0        # seconds between looks at Bazarr's queue
AWAY = 180        # seconds without an answer after which nobody waits any longer
QUIET = 4         # looks in a row without a trace of our job: between two of its lists for a moment, or done and forgotten
DOWNLOAD = ("Manually download",)                               # what Bazarr calls these jobs
SEARCH = ("Downloading missing subtitles",)
TRANSLATE = ("Translating from", "Extracting and translating")


class BazarrError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class Late(BazarrError):
    """Bazarr is still at it. Its file may come at any time."""


class Unreachable(BazarrError):
    """No connection, or no answer: it says nothing about the subtitles."""


def explain(message):
    """What Bazarr said, for people: without addresses, which may have an API key in them (Gemini's do)."""
    text = str(message or "")
    if re.search(r"\b503\b", text):
        return (say("Google's server is overloaded (503). Try again later.") if re.search(r"(?i)googleapis|gemini", text) else
                say("The service Bazarr uses is overloaded (503). Try again later."))
    if re.search(r"\b429\b", text):
        return say("The request limit is used up (429). Try again later.")
    text = re.sub(r"(?i)\s*(?:\b(?:for )?url:?\s*)?\bhttps?:/\S*", "", text)
    return redact.redact(text).strip()[:200]


def _said(job):
    return explain(job.get("progress_message"))


def _active(job):
    return job.get("status") in ("pending", "running")


class Bazarr:
    def __init__(self, url=None, api_key=None):
        self.url = (url if url is not None else settings.get("bazarr_url") or "").rstrip("/")
        self.api_key = api_key if api_key is not None else settings.get("bazarr_api_key") or ""

    @property
    def configured(self):
        return bool(self.url and self.api_key)

    def _req(self, method, path, timeout=60, **kw):
        if not self.configured:
            raise BazarrError("Bazarr is not configured")
        if method != "GET":
            settings.guard_dry_run(say("a change in Bazarr"))
        try:
            r = net.request(method, f"{self.url}/api/{path}", headers={"X-API-KEY": self.api_key},
                            timeout=timeout, **kw)
        except httpx.HTTPError as e:      # status 0: it never heard us; None: it may have, but didn't answer
            raise Unreachable(f"Bazarr unreachable: {e.__class__.__name__}",
                              0 if isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout)) else None) from None
        if r.status_code == 401:
            raise BazarrError("Bazarr rejected the API key")
        if r.status_code >= 400:
            msg = explain(r.text.strip().strip('"')) if r.text else ""
            raise BazarrError(f"Bazarr {path} returned HTTP {r.status_code}" + (f": {msg}" if msg else ""), r.status_code)
        if not r.content:
            return None
        try:
            return r.json()
        except ValueError:
            return None

    def status(self):
        return (self._req("GET", "system/status", timeout=15) or {}).get("data", {})

    # -------------------------------------------------------------- its queue
    def jobs(self):
        """{id: job} of Bazarr's queue; None: an old version without one, which does the work before it answers."""
        try:
            data = self._req("GET", "system/jobs") or {}
        except BazarrError as e:
            if e.status == 404:
                return None
            raise
        return {j["job_id"]: j for j in data.get("data") or [] if isinstance(j, dict) and isinstance(j.get("job_id"), int)}

    def about_to_order(self, names):
        """An order for wait(), written down before Bazarr is asked. Ours will have a higher number than any job so far. But the
        same job twice is dropped without a word: then one of `twins`, already there, is the one that brings the file."""
        jobs = self.jobs()
        if jobs is None:
            return None
        return {"since": max(jobs, default=0), "names": list(names), "ids": [], "at": time.time(),
                "twins": [i for i, j in jobs.items() if _active(j) and str(j.get("job_name") or "").startswith(tuple(names))]}

    @staticmethod
    def _ours(jobs, order):
        """The jobs an order {"since", "names", "ids"} stands for. Known ones by number: Bazarr renames them on the way."""
        if order.get("ids"):
            return {i: jobs[i] for i in order["ids"] if i in jobs}
        return {i: j for i, j in jobs.items() if i > order["since"] and str(j.get("job_name") or "").startswith(tuple(order["names"]))}

    @staticmethod
    def _twins(jobs, order):
        return {} if order.get("ids") else {i: jobs[i] for i in order.get("twins") or [] if i in jobs}

    def wait(self, order, limit, step=lambda: None, found=lambda ids: None, tell=lambda n, of: None):
        """Until Bazarr has done it: (True, "" or what it said, in case there's no file). (False, ""): still at it after `limit`
        seconds. tell: how far it is."""
        quiet, end = 0, time.monotonic() + limit
        heard = time.monotonic()
        while True:
            step()
            try:
                jobs = self.jobs() or {}
            except BazarrError:       # restarting? The limit counts on
                jobs = None
            if jobs is not None:
                heard = time.monotonic()
                mine = self._ours(jobs, order)
                if mine and not order.get("ids"):
                    order["ids"] = sorted(mine)
                    found(order["ids"])
                twins = self._twins(jobs, order)
                if any(map(_active, [*mine.values(), *twins.values()])):
                    quiet = 0
                    at = next((j for j in [*mine.values(), *twins.values()] if j.get("status") == "running"), {})
                    if at.get("progress_max"):
                        tell(at.get("progress_value") or 0, at["progress_max"])
                elif mine and len(mine) == len(order["ids"]):
                    failed = [j for j in mine.values() if j["status"] != "completed"]
                    order["failed"] = bool(failed)
                    return True, (_said(failed[0]) or say("the job in Bazarr failed")) if failed else self._last_words(mine)
                else:
                    quiet += 1
                    if quiet >= QUIET:
                        order["failed"] = any(j["status"] == "failed" for j in twins.values())
                        return True, next((_said(j) for j in twins.values() if j["status"] == "failed"), "") or self._last_words(twins)
            if time.monotonic() > min(end, heard + AWAY):
                return False, ""
            time.sleep(POLL)

    @staticmethod
    def _last_words(jobs):
        """A job without a file can still be "completed": then this is all there is to go by."""
        said = next(filter(None, map(_said, jobs.values())), "")
        return say("Bazarr didn't save any subtitles. Its last message: {said}", said=said) if said else ""

    def outcome(self, order):
        """Why a finished order brought nothing, if Bazarr still knows."""
        try:
            jobs = self.jobs() or {}
        except BazarrError:
            return ""
        jobs = self._ours(jobs, order) or self._twins(jobs, order)
        return next((_said(j) for j in jobs.values() if j["status"] == "failed"), "") or self._last_words(jobs)

    def working(self, order):
        """Might this order still bring a file? Yes too when Bazarr doesn't answer."""
        try:
            for look in range(QUIET):
                jobs = self.jobs() or {}
                if any(map(_active, [*self._ours(jobs, order).values(), *self._twins(jobs, order).values()])):
                    return True
                time.sleep(POLL if look < QUIET - 1 else 0)
        except BazarrError:
            return True
        return False

    def withdraw(self, order):
        """Take the order back if it hasn't been started. True: nothing will come of it any more."""
        try:
            for i, j in self._ours(self.jobs() or {}, order).items():
                if j.get("status") == "pending":
                    self._req("DELETE", "system/jobs", params={"id": i})
                    order["withdrawn"] = True
        except (BazarrError, settings.DryRun) as e:
            log.info("couldn't take the order back: %s", e)
        return not self.working(order)

    def answers(self):
        """Is it there at all? Asked before a film is read for its sake."""
        try:
            self.status()
        except Unreachable:
            return False
        except BazarrError:
            pass
        return True

    # -------------------------------------------------------------- its providers
    def away(self):
        """{provider Bazarr leaves alone for some minutes or hours: when it may be asked again, in Bazarr's own words}: a limit is used up,
        or it failed. A search leaves them out without saying so. Cheap: no provider is asked. Raises BazarrError."""
        data = self._req("GET", "providers")
        data = data.get("data") if isinstance(data, dict) else None
        return {str(p.get("name")): re.sub(r"[^\w :,.+-]", "", str(p.get("retry") or ""))[:40].strip(" -") for p in data or []
                if isinstance(p, dict) and p.get("status") not in (None, "", "Good", "History")}

    def resting(self):
        """The same, as part of a search: an error counts as nobody."""
        try:
            return self.away()
        except BazarrError:
            return {}

    # -------------------------------------------------------------- episodes & movies, same shape
    @staticmethod
    def _kind(app):
        return ("episodes", "episodeid") if app == "sonarr" else ("movies", "radarrid")

    def candidates(self, app, media_id):
        """Manual search: every subtitle Bazarr's providers offer, best score first. Can take a while."""
        kind, key = self._kind(app)
        data = self._req("GET", f"providers/{kind}", params={key: media_id}, timeout=300) or {}
        out = data.get("data", []) if isinstance(data, dict) else []
        return sorted(out, key=lambda c: -(float(c.get("score") or 0)))

    # -------------------------------------------------------------- languages profile
    def profiles(self):
        data = self._req("GET", "system/languages/profiles") or []
        return data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []

    def pick_profile(self, code2, code3, wanted=""):
        """The languages profile to give a show: the one named in Settings, else one that's only your
        language, else the smallest one that includes it. None if no profile has your language."""
        profs = self.profiles()
        if wanted:
            w = str(wanted).strip().lower()
            for p in profs:
                if str(p.get("profileId")) == w or (p.get("name") or "").strip().lower() == w:
                    return p
        codes = {code2, code3} - {None, ""}

        def langs(p):
            return {(i.get("language") or "").lower() for i in p.get("items") or []}
        mine = [p for p in profs if langs(p) & codes]
        if not mine:
            return None
        return sorted(mine, key=lambda p: (not langs(p) <= codes, len(langs(p)), p.get("profileId") or 0))[0]

    def entry(self, app, item_id):
        """Bazarr's own record of the show/movie ({} if Bazarr doesn't have it)."""
        kind, key = ("series", "seriesid[]") if app == "sonarr" else ("movies", "radarrid[]")
        rows = (self._req("GET", kind, params={key: item_id}) or {}).get("data") or []
        return rows[0] if rows else {}

    def ensure_profile(self, app, item_id, code2, code3, wanted=""):
        """Make sure Bazarr can search this show/movie: it must know it and it needs a languages profile with
        your language. Fixes what it can and says what it did ('' if nothing was needed)."""
        kind = "series" if app == "sonarr" else "movies"
        did = []
        row = self.entry(app, item_id)
        if not row:
            key = "seriesid" if app == "sonarr" else "radarrid"
            self._req("PATCH", kind, data={key: item_id, "action": "sync"})
            row = self.entry(app, item_id)
            if not row:
                raise BazarrError(f"Bazarr doesn't have this {'show' if app == 'sonarr' else 'movie'} yet, even after "
                                  f"asking it to sync from {'Sonarr' if app == 'sonarr' else 'Radarr'}")
            did.append("added it to Bazarr")
        if not row.get("profileId"):
            prof = self.pick_profile(code2, code3, wanted)
            if not prof:
                raise BazarrError("Bazarr has no languages profile with your language: create one in Bazarr → "
                                  "Settings → Languages, then try again")
            key = "seriesid" if app == "sonarr" else "radarrid"
            self._req("POST", kind, data={key: item_id, "profileid": str(prof["profileId"])})
            did.append(f"set its Bazarr languages profile to “{prof.get('name') or prof['profileId']}”")
        return " and ".join(did)

    def scan_disk(self, app, item_id):
        """Ask Bazarr to re-read the subtitle files of a show/movie, so it sees what Subarr wrote or removed."""
        kind, key = ("series", "seriesid") if app == "sonarr" else ("movies", "radarrid")
        self._req("PATCH", kind, data={key: item_id, "action": "scan-disk"})

    def explain_search_error(self, app, item_id, err):
        """Bazarr's manual search crashed (HTTP 500): find the usual reason, in words you can act on."""
        if "Path mapping" in str(err) or "file not found" in str(err).lower():
            return ("Bazarr can't find the video file: check Bazarr's path mappings and that the folder is "
                    "mounted in Bazarr's container (Bazarr → System → Status lists folders it can't reach)")
        kind, key = ("series", "seriesid[]") if app == "sonarr" else ("movies", "radarrid[]")
        what = "show" if app == "sonarr" else "movie"
        try:
            rows = (self._req("GET", kind, params={key: item_id}) or {}).get("data") or []
        except BazarrError:
            rows = None
        if rows == []:
            return (f"Bazarr doesn't have this {what} yet: let Bazarr sync with "
                    f"{'Sonarr' if app == 'sonarr' else 'Radarr'} (Bazarr → System → Tasks), then try again")
        if rows and not rows[0].get("profileId"):
            return (f"this {what} has no languages profile in Bazarr, so Bazarr can't search for it: "
                    f"open it in Bazarr, set a languages profile, then try again")
        return (f"Bazarr hit an error searching for this {what} ({err}). Bazarr → System → Logs has the "
                f"details; often it's a subtitle provider failing or Bazarr not being able to read the file")

    def download(self, app, series_id, media_id, cand):
        kind, key = self._kind(app)
        form = {"hi": cand.get("hearing_impaired") or "False", "forced": cand.get("forced") or "False",
                "original_format": "False", "provider": cand.get("provider") or "",
                "subtitle": cand.get("subtitle") or ""}
        if app == "sonarr":
            form.update(seriesid=series_id, episodeid=media_id)
        else:
            form.update(radarrid=media_id)
        self._req("POST", f"providers/{kind}", data=form, timeout=300)

    def subtitles(self, app, media_id):
        """The subtitles Bazarr knows of for this episode/movie: files (path) and tracks in the video (embedded_track_id)."""
        kind, key = self._kind(app)
        rows = (self._req("GET", kind, params={f"{key}[]": media_id}) or {}).get("data") or []
        return [s for s in (rows[0].get("subtitles") if rows else None) or [] if isinstance(s, dict)]

    TRANSLATORS = {"google_translate": "Google Translate", "gemini": "Gemini", "lingarr": "Lingarr"}
    NEEDS = {"gemini": ("gemini_keys", "gemini_key"), "lingarr": ("lingarr_url",)}     # any one of them; gemini_key: before 1.6

    def translator(self):
        """(which translator Bazarr is set to use, does it have what it needs), or None when that can't be told.
        The answer holds every key and password Bazarr has. Only these two things ever leave this function: no part of the answer may
        get into an exception, a log or the database. That something is filled in doesn't mean that it works."""
        try:
            said = self._req("GET", "system/settings", timeout=8)
            section = {str(k).lower(): v for k, v in said["translator"].items()}
            kind = section["translator_type"]
            if kind not in self.TRANSLATORS:
                return None
            there = [section[k] for k in self.NEEDS.get(kind, ()) if k in section]
            return kind, not there or any(str(x or "").strip() for v in there for x in (v if isinstance(v, list) else [v]))
        except Exception as e:  # noqa: BLE001 - whatever it is, its message may quote the answer
            log.info("couldn't ask Bazarr which translator it uses (%s)", e.__class__.__name__)
            return None

    def translate(self, app, media_id, sub, code2):
        """Have one of subtitles() translated. The result is saved under the usual name, over whatever is there."""
        form = {"action": "translate", "language": code2, "type": "episode" if app == "sonarr" else "movie", "id": media_id,
                "forced": "False", "hi": "False", "original_format": "False"}
        form |= {"path": sub["path"]} if sub.get("path") else {"subtitles_id": sub["id"]}
        self._req("PATCH", "subtitles", data=form, timeout=300)

    def history(self, app, media_id):
        kind, key = self._kind(app)
        data = self._req("GET", f"{kind}/history", params={key: media_id, "length": 50}) or {}
        return data.get("data", []) if isinstance(data, dict) else []

    TRANSLATED = 6      # Bazarr's number for "translated" in its history

    def translated(self, app, media_id, sub_path):
        """Is the last thing Bazarr did to this file a machine translation?"""
        name = os.path.basename(sub_path)
        last = next((h for h in self.history(app, media_id) if os.path.basename(h.get("subtitles_path") or "") == name), None)
        return bool(last) and last.get("action") == self.TRANSLATED

    def downloaded_by_bazarr(self, app, media_id, sub_path):
        """The history entry for the file at sub_path, if Bazarr downloaded it (and hasn't blacklisted it)."""
        name = os.path.basename(sub_path)
        for h in self.history(app, media_id):
            if h.get("provider") and h.get("subs_id") and not h.get("blacklisted") and \
                    os.path.basename(h.get("subtitles_path") or "") == name:
                return h
        return None

    def blacklist(self, app, series_id, media_id, hist):
        """Blacklist (and delete) a subtitle Bazarr downloaded. Bazarr then searches for another one by itself."""
        kind, key = self._kind(app)
        lang = hist.get("language") or {}
        form = {"provider": hist["provider"], "subs_id": hist["subs_id"],
                "language": lang.get("code2") if isinstance(lang, dict) else str(lang).split(":")[0],
                "subtitles_path": hist["subtitles_path"]}
        if app == "sonarr":
            form.update(seriesid=series_id, episodeid=media_id)
        else:
            form.update(radarrid=media_id)
        self._req("POST", f"{kind}/blacklist", data=form, timeout=300)
