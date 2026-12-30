"""The worker: syncs the library from Sonarr/Radarr, checks subtitles, re-times or generates them.

One job runs at a time. Urgent jobs (buttons) go first, then checks, then full generations (which can be
limited to quiet hours).
"""
import collections
import ctypes
import gc
import hashlib
import json
import logging
import os
import itertools
import re
import sqlite3
import subprocess
import threading
import time

from . import (arr, asr, awaiting, bazarr, cc, clips, content, db, dense, eta, features, generate, guarded, heard, history, i18n, kept, languages, library, media, notify, offers, pathfind, peer, plex, report, results, settings, subs,
               sync, unfinished, vocab, whole, writer)
from .words import say

log = logging.getLogger("subarr.engine")
DAY = 86400

OK_STATES = ("in_sync", "fixed", "generated", "trusted", "replaced")
BAD_STATES = ("out_of_sync", "bad", "missing")
UNSURE_STATES = ("review", "image_only", "error")


def now():
    return time.time()


def cfg(model=None):
    return sync.Config(clips=int(settings.get("check_clips") or 5), min_clips=int(settings.get("min_clips") or 3),
                       clip_seconds=int(settings.get("clip_seconds") or 30),
                       tolerance=float(settings.get("sync_tolerance") or 0.35),
                       accept_late=float(settings.get("accept_late") or 0.3),
                       accept_early=float(settings.get("accept_early") or 0.7),
                       skip_edges=int(120 if settings.get("skip_edges_sec") is None else settings.get("skip_edges_sec")), on_spot=engine.on_spot,
                       model=model or settings.get("check_model") or "small")


def release_memory():
    """Give back what a job has used: Python and the C library would keep it, and the container would look as big as its biggest job.
    From Subarr 0.19.1."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):        # another C library
        pass


def local_sig(path):
    """Changes when the video or any subtitle next to it changes (e.g. Bazarr downloaded a new one)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    parts = [f"{st.st_size}:{int(st.st_mtime)}"]
    for s in sorted(media.sidecars(path), key=lambda x: x["path"]):
        try:
            ss = os.stat(s["path"])
            parts.append(f"{os.path.basename(s['path'])}:{ss.st_size}:{int(ss.st_mtime)}")
        except OSError:
            pass
    return hashlib.sha1("|".join(parts).encode("utf-8", "surrogateescape")).hexdigest()[:16]


def ep_label(eps):
    eps = sorted(eps, key=lambda e: (e.get("seasonNumber", 0), e.get("episodeNumber", 0)))
    if not eps:
        return "?"
    s, a = eps[0].get("seasonNumber", 0), eps[0].get("episodeNumber", 0)
    lab = f"S{s:02d}E{a:02d}"
    if len(eps) > 1:
        lab += f"-E{eps[-1].get('episodeNumber', 0):02d}"
    return lab


JOB_NAMES = {"full_scan": say("Library sync"), "list_library": say("List of titles"), "list_item": say("List of files"),
             "hook_item": say("Syncing"), "survey_now": say("Checking"), "cleanup": say("Deleting old backups"),
             "confirm_removal": say("Removing missing titles"), "sync_item": say("Syncing"), "survey_item": say("Checking"),
             "check": say("Checking"), "deep": say("Listening to the whole film"), "check_once": say("Checking"), "check_now": say("Checking"), "fix_now": say("Fixing the timing"),
             "generate": say("Generating"), "generate_now": say("Generating"), "bazarr_now": say("Subtitles from Bazarr"), "bazarr": say("Subtitles from Bazarr"),
             "restore": say("Bringing back"), "clips": say("Clips"), "clips_later": say("Clips"), "adjust": say("Shifting"),
             "offers": say("List of subtitles from Bazarr"), "pick": say("Chosen subtitles from Bazarr"), "translate": say("Translation"), "human_now": say("Human translation from Bazarr"), "human": say("Human translation from Bazarr"), "late": say("Late subtitles from Bazarr"), "late_now": say("Late subtitles from Bazarr"),
             "set_aside": say("Putting a file aside"), "compare_judged": say("Comparing languages"), "guard": say("Guarding subtitles"), "guard_restore": say("Bringing back guarded subtitles"), "cc_item": say("Looking for CC"), "cc_item_now": say("Looking for CC"),
             "cut_cc": say("Cutting CC"), "drop_original": say("Deleting the original of a movie"), "clear_backups": say("Deleting backups"), "tidy": say("Tidying subtitles"), "tidy_now": say("Removing other subtitles")}


KIND_DONE = {"bazarr": "Replaced via Bazarr: ", "translate": say("Translated: ")}


def after_swap(text):
    """The measurement of a new file says "nothing was changed" of itself, but the files have just been changed."""
    return text.replace(", so nothing was changed.", ".")


# how two stored sentences begin, in English and as they were
AGREES, DISAGREE = ("Agrees with the subtitles", "Zgadza się z napisami"), ("Two measurements", "Dwa pomiary")      # from before 0.8.0


def job_text(job):
    """'Generowanie: Futurama S01E02' etc."""
    if not job:
        return ""
    lab = JOB_NAMES.get(job[0], job[0].replace("_", " ").capitalize())
    if job[0] in ("full_scan", "list_library", "cleanup", "confirm_removal", "clear_backups"):
        return lab
    if job[0] in ("sync_item", "survey_item", "survey_now", "hook_item", "list_item", "cc_item", "cc_item_now") and len(job) >= 3:
        it = db.q1("SELECT title FROM items WHERE app=? AND item_id=?", (job[1], job[2]))
        return f"{lab}: {it['title']}" if it else lab
    at = job[1:3]
    if job[0] in ("restore", "drop_original", "late", "late_now"):
        at = tuple((db.q1("SELECT app, file_id FROM changes WHERE id=?", (job[1],)) or {}).values())
    if len(at) == 2:
        f = db.q1("SELECT f.label, i.title, f.app FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id "
                  "WHERE f.app=? AND f.file_id=?", at)
        if f:
            lab += f": {f['title']}" + (f" {f['label']}" if f["app"] == "sonarr" else "")
    return lab


class Cancelled(BaseException):
    """You pressed Stop on the running task. A BaseException so the many "never fail on this" handlers
    (except Exception) don't swallow it."""


class OutOfHours(BaseException):
    """The working hours ended while a background task was running: it stops at its next step and waits."""


class Engine(whole.WholeFilm):
    LANES = ("urgent", "many", "sync", "light", "heavy")
    CLICKED = ("urgent", "many")        # what you asked for: whatever the schedule and the pause. One file first, then the big orders

    def __init__(self):
        self.lanes = {n: collections.deque() for n in self.LANES}   # of (id, job)
        self.pending = set()
        self.pending_lock = threading.Lock()
        self._ids = itertools.count(1)
        self.current = None
        self.current_since = 0.0
        self.stopping = False
        self.started = False
        self.next_full_scan = 0
        self.next_copy = 0
        self.paused = False
        self.unsure = None
        self.will_need = (None, [])     # (film, its embedded subtitles in the languages that are checked)
        self.lane = self.taken = "urgent"   # which lane the running job came from; of the job taken last
        self.offline = {}   # library folder that doesn't answer -> since when
        self.parked = []    # (folder, job) waiting for it to come back
        self.know_nothing()
        self.progress = None   # what the running job is at, for the pages: see at()
        self.offers = {}    # (app, file id, language) -> what Bazarr offered last: see job_offers
        self.batch = None   # changes made now belong together: "Fix all"
        self.eta = eta.Forecast(self)
        self.surveyed = {}  # (app, item id) -> what "Check everything" found the last time, for the page: nothing to do is an answer, too
        self.hurried = {}   # (app, item id) -> {season, or None: all}: "First" was pressed before the title was split into files
        self.returned = set()       # checks from before the restart: you asked for them once, not again after every crash
        self.noted = (0.0, None)     # when the waiting checks were last looked at to be written down, and what was
        self.keeping = threading.Lock()
        self.asked_arr = {}  # what was asked about a missing file -> when
        self.nodub = {}   # app -> {file_id}: Dubbarr found no audio in your language: subtitles matter most here

    # ------------------------------------------------------------- queue
    def start(self):
        if self.started:
            return
        self.started = True
        self.take_up_again()
        threading.Thread(target=self._worker, daemon=True, name="subarr-worker").start()
        threading.Thread(target=self._scheduler, daemon=True, name="subarr-scheduler").start()
        threading.Thread(target=self._backfill_extras, daemon=True, name="subarr-extras").start()

    URGENT = ("tidy_now", "restore", "fix_now", "check_now", "generate_now", "sync_item", "bazarr_now", "survey_now",
              "list_item", "list_library", "confirm_removal", "clips", "adjust", "set_aside", "compare_judged",
              "cc_item_now", "cut_cc", "drop_original", "clear_backups", "offers", "pick", "translate", "human_now", "late_now", "guard", "guard_restore")
    SYNC = ("full_scan", "survey_item", "hook_item", "cc_item")  # these read folders in the library, so they keep to the hours too
    HEAVY = ("generate",)

    def lane_of(self, job):
        return ("urgent" if job[0] in self.URGENT else "sync" if job[0] in self.SYNC else
                "heavy" if job[0] in self.HEAVY else "light")

    ORDERS = ("pick", "translate", "human_now")

    def enqueue(self, *job, many=False):
        """many: one of a big order, so it lets single clicks go first."""
        lane = self.lane_of(job)
        lane = "many" if many and lane == "urgent" else lane
        with self.pending_lock:
            if job[0] in self.ORDERS and job == self.current:       # clicked twice: it would be done twice
                return False
            if job in self.pending:
                return lane == "urgent" and self._hurry(job, ("many",))       # it waits in a big order: now it's a click of its own
            if job[0] in ("check", "check_once") and ("check_now", *job[1:]) in self.pending:
                return False
            if job[0] == "check_now":       # the same check, only sooner: once is enough
                for same in (("check", *job[1:]), ("check_once", *job[1:])):
                    if same in self.pending:
                        self._pull(same, self.LANES)
                        self.pending.discard(same)
            self.returned.discard(job)
            self.pending.add(job)
            self.lanes[lane].append((next(self._ids), job))
        return True

    def _pull(self, job, lanes):
        """Take a waiting job out of these lanes. Only with pending_lock held."""
        for name in lanes:
            for entry in self.lanes[name]:
                if entry[1] == job:
                    self.lanes[name].remove(entry)
                    return entry
        return None

    def _hurry(self, job, lanes):
        entry = self._pull(job, lanes)
        if entry:
            self.lanes["urgent"].append(entry)
        return bool(entry)

    def hurry(self, *job):
        """This one job, if it waits somewhere further back: among your single clicks."""
        with self.pending_lock:
            return job in self.pending and self._hurry(job, [n for n in self.LANES if n != "urgent"])

    def queue_size(self):
        return sum(len(d) for d in self.lanes.values())

    def queue_split(self):
        """(jobs whose turn comes as soon as they get there, checks waiting for the hours, generations waiting for theirs)"""
        t, n = settings.local_now(), {name: len(jobs) for name, jobs in self.lanes.items()}
        checks, heavy = n["sync"] + n["light"], n["heavy"]
        now_ok, gen_ok = not self.paused and settings.checks_allowed(t), not self.paused and settings.generation_allowed(t)
        return n["urgent"] + n["many"] + checks * now_ok + heavy * gen_ok, checks * (not now_ok), heavy * (not gen_ok)

    def waiting_for_schedule(self):
        """Work is queued but the schedule says not now."""
        t = settings.local_now()
        L = self.lanes
        waiting = bool(L["sync"] or L["light"])
        return (not self.paused and not any(L[n] for n in self.CLICKED) and
                ((waiting and not settings.checks_allowed(t)) or
                 (not waiting and bool(L["heavy"]) and not settings.generation_allowed(t))))

    def take(self, gates=None):
        """The next job whose lane may run now (None if none). Your clicks first, then your big orders, syncs, checks, generation."""
        t = settings.local_now()
        gates = gates or {"urgent": True, "many": True, "sync": not self.paused and settings.checks_allowed(t),
                          "light": not self.paused and settings.checks_allowed(t),
                          "heavy": not self.paused and settings.generation_allowed(t)}
        with self.pending_lock:
            for name in self.LANES:
                if gates.get(name) and self.lanes[name]:
                    _, job = self.lanes[name].popleft()
                    self.pending.discard(job)
                    self.taken = name
                    return job
        return None

    # ------------------------------------------------------------- the Tasks page: see, edit, cancel
    def snapshot(self, limit=200):
        """[(lane, [(id, job), ...first `limit`], total)] in the order they'll run."""
        with self.pending_lock:
            return [(n, list(itertools.islice(self.lanes[n], limit)), len(self.lanes[n])) for n in self.LANES]

    def kinds(self, lane):
        with self.pending_lock:
            return collections.Counter(job[0] for _, job in self.lanes[lane])

    def cancel(self, ids=None, lane=None, kind=None):
        """Drop waiting jobs: by id, or every job of a kind (in a lane), or a whole lane, or everything."""
        ids = set(ids or [])
        dropped = []
        with self.pending_lock:
            for name in self.LANES:
                if lane and name != lane:
                    continue
                keep = collections.deque()
                for jid, job in self.lanes[name]:
                    hit = jid in ids if ids else (kind is None or job[0] == kind)
                    (dropped if hit else keep).append((jid, job))
                self.lanes[name] = keep
            for _, job in dropped:
                self.pending.discard(job)
        for _, job in dropped:
            self.undo_queued_status(job)
            self.not_wanted(job)
        if not ids and any(job[0] in self.HUMAN for _, job in dropped):      # the whole group: then the next ones don't move up, either
            awaiting.clear("human")
        if dropped:
            self.keep_checks(force=True)
        return len(dropped)

    def forget_human(self, app=None, file_ids=(), lang=None):
        """Human translations you don't want looked for any more: these, or all of them. Returns how many."""
        chosen = [e for e in awaiting.listed("human") if app is None or (e["app"] == app and e["file_id"] in file_ids and lang in (None, e["lang"]))]
        these = {(e["app"], e["file_id"], e["lang"]) for e in chosen}
        with self.pending_lock:
            ids = [jid for name in self.LANES for jid, job in self.lanes[name] if job[0] in self.HUMAN and job[1:4] in these]
        for e in these:
            awaiting.drop(*e)
        if ids:
            self.cancel(ids)
        return len(these)

    def run_next(self, jid):
        """Move a waiting job to the very front: it runs next, whatever the schedule or pause."""
        with self.pending_lock:
            for name in self.LANES:
                for entry in self.lanes[name]:
                    if entry[0] == jid:
                        self.lanes[name].remove(entry)
                        self.lanes["urgent"].appendleft(entry)
                        return True
        return False

    def first(self, app, item_id, season=None, split=False):
        """Everything that waits for this title (or one season of it) goes before the other big orders, whatever the schedule or
        pause. Only single clicks still go ahead of it. split: its files are all in the queue by now. Returns how many jobs were moved."""
        at = (app, item_id)
        rows = db.q("SELECT file_id FROM files WHERE app=? AND item_id=?" + (" AND season=?" if season is not None else ""),
                    (*at, *([season] if season is not None else [])))
        files = {r["file_id"] for r in rows}

        def its(job):
            if job[0] in unfinished.TITLE:
                return job[1:3] == at
            if job[0] in eta.ITEM:
                return season is None and job[1:3] == at
            return job[0] not in eta.OTHER and len(job) > 2 and job[1] == app and job[2] in files

        moved = []
        with self.pending_lock:
            if not split and any(job and job[0] in unfinished.TITLE and job[1:3] == at for job in (*self.pending, self.current)):
                self.hurried.setdefault(at, set()).add(season)       # its files aren't in the queue yet: see job_survey_item
            for name in ("many", "sync", "light"):
                mine = [e for e in self.lanes[name] if its(e[1])]
                if mine:
                    ids = {jid for jid, _ in mine}
                    self.lanes[name] = collections.deque(e for e in self.lanes[name] if e[0] not in ids)
                    moved += mine
            self.lanes["many"].extendleft(reversed(moved))
        return len(moved)

    # ------------------------------------------------------------- the checks survive a restart
    KEEP_EVERY = 5        # seconds: small jobs come by the hundred

    def keep_checks(self, force=False):
        """Write down which checks wait, and the one that's running. Never stands in the way of the work."""
        if not force and time.monotonic() - self.noted[0] < self.KEEP_EVERY:
            return
        try:
            with self.keeping:
                with self.pending_lock:
                    lanes = {n: [job for _, job in self.lanes[n] if job[0] in unfinished.KINDS] for n in self.LANES}
                    for _, job in list(self.parked):
                        if job[0] in unfinished.KINDS:
                            lanes["many" if self.lane_of(job) == "urgent" else self.lane_of(job)].append(job)
                    if self.current and self.current[0] in unfinished.KINDS:
                        lanes[self.lane].insert(0, self.current)
                if lanes != self.noted[1]:
                    unfinished.save(lanes)
                self.noted = (time.monotonic(), lanes)
        except sqlite3.Error as e:
            log.warning("couldn't write down the waiting checks: %s", e)

    def take_up_again(self):
        """The checks that waited when the program stopped, in the same order. Before the worker starts."""
        n = 0
        try:
            for lane, job in unfinished.load():
                with self.pending_lock:
                    if job in self.pending:
                        continue
                    self.pending.add(job)
                    self.returned.add(job)
                    self.lanes[lane if lane in self.LANES else self.lane_of(job)].append((next(self._ids), job))
                    n += 1
            if n:
                db.log("info", say("Checks go on after a restart"), say("Waiting in the queue: {n}. Fixes, downloads and other changes don't start again on their own.", n=n))
        except Exception:  # noqa: BLE001 - whatever was noted there, the program has to start
            log.exception("couldn't take up the checks from before the restart")

    def set_model(self, jid, model):
        """Change the Whisper model of a waiting generation."""
        with self.pending_lock:
            for name in self.LANES:
                d = self.lanes[name]
                for i, (eid, job) in enumerate(d):
                    if eid != jid:
                        continue
                    if job[0] == "generate":        # (app, file_id, manual, model, regen)
                        a = list(job[1:]) + [False, None, False][len(job) - 1:]
                        new = ("generate", a[0], a[1], a[2], model or None, a[4])
                    elif job[0] == "generate_now":  # (app, file_id, model, regen)
                        a = list(job[1:]) + [None, False][len(job) - 3:]
                        new = ("generate_now", a[0], a[1], model or None, a[3])
                    else:
                        return False
                    self.pending.discard(job)
                    self.pending.add(new)
                    d[i] = (eid, new)
                    return True
        return False

    def not_wanted(self, job):
        """You took this job off the queue, or stopped it: then it doesn't come back tomorrow, either."""
        if job[0] == "deep":
            self.resting[job[1:3]] = now() + self.REST
        if job[0] in self.HUMAN:
            awaiting.drop(*job[1:4])
        elif job[0] in self.SEARCH:
            awaiting.drop(*job[1:3], kind="search")
        elif job[0] in unfinished.TITLE:
            self.hurried.pop(job[1:3], None)

    CANCELLED = "Cancelled by you on the Tasks page."

    def undo_queued_status(self, job, why=CANCELLED):
        """A cancelled generation or Bazarr request: the file goes back to what it was waiting from."""
        if job[0] in ("generate", "generate_now", "bazarr_now", "bazarr") and len(job) >= 3:
            back = [(code, r) for code, r in results.rows(job[1], job[2]).items() if r["status"] in results.QUEUED]
            for code, r in back:
                with languages.using(code):
                    was = results.before_queued.pop((job[1], job[2], code), None)
                    self._set(job[1], job[2], **({"status": was[0], "detail": f"{was[1] or ''} {why}".strip()} if was else self.before_order(r, why)))
            if back:
                fi = db.q1("SELECT item_id FROM files WHERE app=? AND file_id=?", (job[1], job[2]))
                if fi:
                    self.refresh_item(job[1], fi["item_id"])

    @staticmethod
    def before_order(r, why):
        """What was known about the subtitles before they were to be replaced: the measurement is still there."""
        v, src = db.jload(r["verdict"], {}) or {}, db.jload(r["source"], {}) or {}
        kind = v.get("kind")
        if not kind:
            return {"status": "bad" if r["verdict"] else "missing", "detail": why}
        if src.get("change") and db.q1("SELECT 1 FROM changes WHERE id=? AND status='active'", (src["change"],)):
            status = "fixed"
        else:
            off = "bad" if src.get("kind") == "image" else "out_of_sync"         # pictures can't be re-timed
            status = {"in_sync": "in_sync", "mismatch": "bad", **dict.fromkeys(sync.FIXABLE, off)}.get(kind, "review")
        return {"status": status, "detail": f"{v.get('detail') or ''} {why}".strip()}

    thread = None         # the one that runs the job

    def stop_current(self):
        """Stop the running task at its next step (a running Whisper is stopped right away)."""
        if self.current is None:
            return False
        self.stopping = True
        asr.backend.cancel()
        media.stop(self.thread)
        return True

    # ------------------------------------------------------------- how far the running job is
    def at(self, app, f, what, n=0, of=0, lang=None):
        self.progress = {"app": app, "file_id": f["file_id"], "item_id": f["item_id"], "what": what, "n": n, "of": of, "lang": lang, "since": now()}

    def on_spot(self, n, of):
        if self.progress:
            self.progress = {**self.progress, "n": n, "of": of}

    def checkpoint(self):
        if self.stopping:
            raise Cancelled()
        if self.lane not in self.CLICKED:
            allowed = settings.generation_allowed if self.lane == "heavy" else settings.checks_allowed
            if not allowed(settings.local_now()):
                raise OutOfHours()

    def put_first(self, job, lane):
        """Back to the front of its lane."""
        with self.pending_lock:
            if job not in self.pending:
                self.pending.add(job)
                self.lanes[lane].appendleft((next(self._ids), job))

    # ------------------------------------------------------------- the library is away
    def went_offline(self, root):
        if root in self.offline:
            return
        self.offline[root] = now()
        db.log("error", say("Library unavailable"), say("The folder {root} doesn't exist, is empty or doesn't answer. Jobs are waiting, and the results stay as they are. Check that the storage is running and mounted, or correct the path mappings in Settings.", root=root))

    def back_online(self, root):
        """The folder answers again: carry on with what was waiting for it."""
        if self.offline.pop(root, None) is None:
            return
        jobs, self.parked = [j for r, j in self.parked if r == root], [(r, j) for r, j in self.parked if r != root]
        for job in jobs:
            again = job in self.returned
            self.enqueue(*job, many=True)
            if again:
                self.returned.add(job)
        db.log("info", say("Library available again"), say("The folder {root} answers. Jobs go back to the queue: {jobs}.", root=root, jobs=len(jobs)))

    def retry_offline(self):
        for root in list(self.offline):
            if library.online(root):
                self.back_online(root)

    def require_library(self, item):
        library.require(item)
        root = library.root_of((item or {}).get("path"))
        if root in self.offline:
            self.back_online(root)
        writer.recover()     # a change cut short earlier? Only now: it needs the library, and nobody's writing

    def _next_job(self):
        while True:
            job = self.take()
            if job is not None:
                return job
            if self.trouble:       # does the database answer again, and can it be written to?
                settings.set("_last_trouble", self.trouble)
                self.trouble = None
            time.sleep(1)

    trouble = None        # since when no job could be run, because of the database or a full disk
    REST = 5
    quiet = False         # an unmonitored title is only being looked at: no notices
    before = None         # what the files looked like before that undo
    halfway = None        # an undo that the database interrupted: maybe the file is back already
    AGAIN = ("restore", "check", "check_now", "check_once", "fix_now", "full_scan", "list_library", "sync_item", "hook_item")     # no harm done twice

    def alive(self):
        """For the health check: do both threads work? It looks at nothing but memory."""
        names = {t.name for t in threading.enumerate()}
        return not self.started or ({"subarr-worker", "subarr-scheduler"} <= names and not (self.trouble and time.time() - self.trouble > 120))

    def shutdown(self):
        """The container is being stopped: what was going on isn't that file's fault (see begun)."""
        try:
            if settings.get("_checking"):
                settings.set("_checking", {})
            if settings.get("_deep_tries") and self.current and self.current[0] == "deep":
                self._tried(*self.current[1:3], False)
        except sqlite3.Error as e:
            log.warning("couldn't tidy up before stopping: %s", e)
        self.keep_checks(force=True)

    def _worker(self):
        while True:
            job = None
            try:
                job = self._next_job()
                lane = self.taken
                self.run_job(job)
                self.trouble = None
            except Exception as e:  # noqa: BLE001 - the database itself didn't answer: nothing can be noted, but the work goes on
                self.trouble = self.trouble or time.time()
                if job and job[0] == "restore" and not self.halfway:
                    self.halfway = (job[1], self.before)
                if job and job[0] in self.AGAIN and isinstance(e, sqlite3.Error):
                    self.put_first(job, lane)
                log.error("the queue has to wait: %s: %s", e.__class__.__name__, e)
                time.sleep(self.REST)

    def run_job(self, job):
        self.current, self.current_since, self.stopping = job, time.time(), False
        self.thread = threading.get_ident()
        self.lane, self.taken = self.taken, "urgent"
        self.keep_checks()
        began = time.monotonic()
        through = None
        try:
            getattr(self, "job_" + job[0])(*job[1:])
            through = time.monotonic() - began
        except (Cancelled, asr.Cancelled):
            self.undo_queued_status(job)
            self.not_wanted(job)
            db.log("info", "Stopped by you", job_text(job) + ". Anything it had already finished is kept.")
        except OutOfHours:
            self.put_first(job, self.lane)
            db.log("info", say("End of the working hours"), say("{job_text}: interrupted, it finishes in the next window.", job_text=job_text(job)))
        except library.LibraryOffline as e:
            self.went_offline(e.root)
            if self.lane in self.CLICKED and job not in self.returned:
                self.undo_queued_status(job, say("The library is unavailable, nothing was changed."))
                db.log("info", say("Library unavailable"), say("{job_text}: try again when it's back.", job_text=job_text(job)))
            elif (e.root, job) not in self.parked:
                self.parked.append((e.root, job))
        except settings.DryRun as e:
            self.undo_queued_status(job, str(e))
            db.log("info", "Dry run", f"{job_text(job)}: {e}")
        except arr.ArrError as e:
            db.log("error", "Sonarr/Radarr error", str(e))
            log.warning("%s: %s", job, e)
        except Exception as e:  # noqa: BLE001 - never let the worker die
            log.exception("job %s failed", job)
            self.undo_queued_status(job, say("An error stopped this, see the logs."))      # or it would be tried again every minute
            db.log("error", "Internal error", f"{job[0]}: {e.__class__.__name__}: {e}")
        finally:
            self.current, self.progress, self.stopping, self.lane = None, None, False, "urgent"
            self.keep_checks(force=not self.pending)      # the last one: nothing is left to come back
            if through is not None:
                self.eta.learn(job, through)
            release_memory()

    def _scheduler(self):
        time.sleep(5)
        queued = False
        while True:
            try:
                if not queued:        # generations that were queued before a restart
                    for r in db.q("SELECT app, file_id FROM files WHERE status='gen_queued'"):
                        self.enqueue("generate", r["app"], r["file_id"])
                    queued = True
                self.ask_providers()
                self.see_to_searches()
                self.see_to_awaiting()
                self.see_to_orders()
                self.see_to_doubtful()
                interval = max(15, int(settings.get("scan_interval_min") or 360)) * 60
                self.next_full_scan = min(self.next_full_scan, now() + interval)       # it may have been made shorter
                if now() >= self.next_full_scan:
                    self.next_full_scan = now() + interval
                    self.enqueue("full_scan")
                self.look_after_copy()
                self.keep_checks()
                report.tick()
                if self.offline and settings.checks_allowed(settings.local_now()):
                    self.retry_offline()
            except Exception:  # noqa: BLE001
                log.exception("scheduler tick failed")
            time.sleep(60)

    HUMAN = ("human", "human_now")
    SEARCH = ("bazarr", "bazarr_now")

    def downloads_left(self):
        """How many more downloads this day allows, less the jobs that are at it or in the queue already; and the files of those."""
        with self.pending_lock:
            jobs = [job for job in (*self.pending, self.current) if job and job[0] in self.HUMAN + self.SEARCH]
        return max(0, int(settings.get("bazarr_daily_limit") or 20) - self.bazarr_downloads_today() - len(jobs)), {job[1:3] for job in jobs}

    def see_to_searches(self):
        """Files that wait for Bazarr: again after a restart, or on another day. Not the ones you clicked that are at it already.
        Those you clicked earlier are still a click: your title needn't be monitored for it."""
        ready = []
        for e in awaiting.listed("search"):
            r = results.rows(e["app"], e["file_id"]).get(e["lang"])       # None: gone, or a language no longer wanted
            if not r or (r["status"] in self.SETTLED and r["status"] != e.get("was")):       # you may want others for good ones, too
                awaiting.drop(e["app"], e["file_id"], e["lang"], "search")
            elif e["after"] > now():
                self.as_it_was(e["app"], e["file_id"], e["lang"], r)       # from before 1.1.1, when the state said only that it waits
            elif r["status"] not in ("unchecked", "error"):         # another file is there: first it has to be measured
                ready.append(e)
        waiting = [(r["app"], r["file_id"]) for r in db.q("SELECT app, file_id FROM files WHERE status IN ('bazarr_queued','bazarr_wait') ORDER BY updated_at")]
        files = list(dict.fromkeys(waiting + [(e["app"], e["file_id"]) for e in ready]))
        if not files or (ready and (settings.get("dry_run") or self.offline)):
            return
        left, busy = self.downloads_left()
        for app, file_id in files:
            if left <= 0:
                return
            if (app, file_id) in busy:
                continue
            orders = [e for e in ready if (e["app"], e["file_id"]) == (app, file_id)]
            clicked, at_once = any(e["clicked"] for e in orders), any(e.get("now") or e.get("again") for e in orders)
            with db.together():
                for e in orders:
                    results.change(app, file_id, e["lang"], status="bazarr_queued", detail=self.ASKING)
            if orders:
                self.refresh_item(app, self.item_of(app, file_id))
            gen = bool(settings.get("auto_generate_bad")) and not clicked
            if self.enqueue("bazarr_now", app, file_id, gen, many=len(files) > 1) if at_once else \
                    self.enqueue("bazarr", app, file_id, gen, *([True] if clicked else [])):
                left -= 1

    ASKING = "Asking Bazarr for a better subtitle."
    SETTLED = ("in_sync", "fixed", "replaced", "generated", "ignored", "na", "gen_queued")       # then nobody looks for others any more

    def as_it_was(self, app, file_id, lang, r=None, why=""):
        """A search that has to wait: the page shows what is known about the present subtitles, and they can still be fixed."""
        r = r or results.rows(app, file_id).get(lang) or {}
        if r.get("status") not in ("bazarr_queued", "bazarr_wait"):
            return
        with languages.using(lang):
            was = results.before_queued.pop((app, file_id, lang), None)
            kw = {"status": was[0], "detail": was[1]} if was else self.before_order(r, "")
            self._set(app, file_id, **{**kw, "detail": kw["detail"] or why or r["detail"]})
            awaiting.note_state(app, file_id, lang, "search", kw["status"])
        self.refresh_item(app, self.item_of(app, file_id))

    asking = threading.Lock()

    def ask_providers(self):
        """You wanted Bazarr asked again soon. One short question for all that wait: do their providers still rest? Only when one is back is
        there a new search. Returns (orders taken up, orders waiting on)."""
        with self.asking:
            if not awaiting.due() or settings.get("dry_run"):
                return [], []
            b, away, answers = bazarr.Bazarr(), {}, False
            if b.configured:
                try:
                    away, answers = b.away(), True
                except bazarr.BazarrError as e:
                    log.info("asking for the providers: %s", e)
            back, on = awaiting.asked(away, answers)
        for e in (*back, *on):
            db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (now(), e["app"], e["file_id"]))       # the page looks again
        return back, on

    def see_to_awaiting(self):
        """Human translations you asked for: as many as the day's downloads allow. What you clicked today doesn't wait for the
        working hours, the rest does. First the files whose present translation is only partly done."""
        orders = awaiting.listed("human")
        if not orders or settings.get("dry_run") or self.offline or not bazarr.Bazarr().configured:
            return
        left, busy = self.downloads_left()
        ready, langs = [], languages.wanted()
        for e in orders:
            r = results.rows(e["app"], e["file_id"]).get(e["lang"])       # None: a language no longer wanted
            v = db.jload((r or {}).get("verdict"), {}) or {}
            if not r or not v.get("machine") or r["status"] in (*self.HANDS_OFF, "missing"):       # gone, replaced, or left alone since
                awaiting.drop(e["app"], e["file_id"], e["lang"])
            elif e["after"] <= now() and (e["app"], e["file_id"]) not in busy:
                ready.append((not content.untranslated(v.get("content")), langs.index(e["lang"]), len(ready), e))
        chosen = sorted(ready, key=lambda x: x[:3])[:left]
        for *_, e in chosen:
            self.enqueue("human_now" if awaiting.clicked_today(e) else "human", e["app"], e["file_id"], e["lang"], many=len(chosen) > 1)

    def see_to_orders(self):
        """Orders to Bazarr that nobody waits for any longer: once Bazarr is done, there may be a file to account for.
        The ones you gave yourself don't wait for the working hours."""
        for ch in writer.waiting_orders():
            order = db.jload(ch["extra"], {})["order"]
            if (self.current or ())[1:3] == (ch["app"], ch["file_id"]):
                continue          # it's being waited for right now
            if now() - order["at"] < writer.LATE_LIMIT and bazarr.Bazarr().working(order):
                continue
            clicked = order.get("clicked") or ch["kind"] == "translate"
            self.enqueue("late_now" if clicked and not self.offline else "late", ch["id"])

    def look_after_copy(self):
        """The daily copy of the database. One that failed is tried again in an hour."""
        self.next_copy = min(self.next_copy, now() + 3600)        # the clock may have been ahead
        if 0 <= now() - float(settings.get("last_backup") or 0) <= DAY or now() < self.next_copy:
            return
        self.next_copy = now() + 3600
        try:
            db.backup()
        except (OSError, sqlite3.Error, db.BackupError) as e:
            log.warning("database copy failed: %s", e)
            db.log("failed", say("The database copy wasn't made"), say("{x}. Older copies stay. Next attempt in an hour.", x=e))
            return
        settings.set("last_backup", now())
        self.enqueue("cleanup")

    # ------------------------------------------------------------- library
    def job_clear_backups(self, videos_only=False):
        """The button in Settings. A folder that doesn't answer keeps what's in it, and so does its line in History."""
        n, size, left = writer.clear_backups(videos_only)
        db.log("info", say("Video backups deleted") if videos_only else say("All backups deleted"),
               say("Files: {x}, {size}. These changes can't be undone any more.", x=n, size=i18n.size(size)) +
               (say(" Backups that stay, because the disk didn't answer or there's no good film in their place: {left}.", left=left) if left else ""))

    def job_cleanup(self):
        writer.cleanup(int(settings.get("video_backup_days") or 7))
        writer.prune_rejected()
        db.prune()
        clips.prune()
        guarded.prune()
        heard.prune()

    def job_list_library(self):
        """Sync Library button: read the titles from Sonarr/Radarr without touching the disks."""
        for app in arr.configured_apps():
            self.asked_well(app, self.sync_library, app, touch=False)

    @staticmethod
    def asked_well(app, fn, *args, **kw):
        """Do something with what Sonarr or Radarr says. False: that one is down or talks nonsense; the other one isn't to blame."""
        try:
            fn(*args, **kw)
            return True
        except arr.ArrError as e:
            db.log("error", "Sonarr/Radarr error", str(e))
            log.warning("%s: %s", app, e)
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            log.exception("%s gave an answer that makes no sense", app)
            db.log("error", "Sonarr/Radarr error", say("{app} gave an answer that makes no sense ({e}). Nothing was changed.", app=app.title(), e=f"{e.__class__.__name__}: {e}"))
        return False

    def job_confirm_removal(self, app):
        self.sync_library(app, touch=False, confirmed=True)

    def job_full_scan(self):
        away = set()
        for app in arr.configured_apps():
            self.checkpoint()
            if not self.asked_well(app, self.sync_library, app):
                continue
            self.look_after_nodub(app)
            for it in db.q("SELECT item_id, path FROM items WHERE app=? AND enabled=1 ORDER BY sort_title", (app,)):
                self.checkpoint()
                root = library.root_of(it["path"])
                if root in away:
                    continue
                try:
                    self.sync_files(app, it["item_id"])
                except (arr.ArrError, KeyError, TypeError, ValueError, AttributeError) as e:
                    log.warning("sync of %s %s failed: %s: %s", app, it["item_id"], e.__class__.__name__, e)
                except library.LibraryOffline as e:
                    away.add(e.root)
        for root in away:
            self.went_offline(root)
            if (root, ("full_scan",)) not in self.parked:
                self.parked.append((root, ("full_scan",)))
        self.watch_all(away)

    def look_after_nodub(self, app):
        """Files Dubbarr found with no audio in your language rely on their subtitles: check those first,
        monitored or not (setting: dubbarr_nodub)."""
        if not (peer.configured() and settings.get("dubbarr_nodub")):
            self.nodub[app] = set()
            return
        data = peer.get_json("/api/peer/nodub", {}, app=app)
        rows = data.get("files") or [] if isinstance(data, dict) else []
        self.nodub[app] = {int(r["file_id"]) for r in rows if r.get("file_id")}
        by_item = {}
        for r in rows:
            if r.get("file_id") and r.get("item_id"):
                by_item.setdefault(int(r["item_id"]), set()).add(int(r["file_id"]))
        for item_id, fids in by_item.items():
            if not db.q1("SELECT 1 FROM items WHERE app=? AND item_id=?", (app, item_id)):
                continue
            try:
                self.sync_files(app, item_id)
            except arr.ArrError:
                continue
            for fid in fids:
                row = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, fid))
                if not row or row["status"] in ("ignored", "gen_queued", "bazarr_queued", "bazarr_wait"):
                    continue
                sig = local_sig(settings.map_path(row["path"]))
                only_reported = "Not monitored, so nothing was changed" in (row["detail"] or "") or \
                    (row["status"] == "missing" and settings.get("auto_generate_missing"))
                if sig and (row["status"] == "unchecked" or row["sig"] != sig or only_reported):
                    self.enqueue("check_once", app, fid)

    @staticmethod
    def looks_wrong(gone, known, got):
        """Sonarr/Radarr suddenly lists nothing, or far less than before: more likely a fault than a clean-out."""
        return bool(gone) and (not got or (gone > 10 and gone > known * 0.1))

    @staticmethod
    def another(app, item_id, ident):
        """Does this number stand for another title than it did? Told by the title's number in TVDB or TMDB."""
        r = db.q1("SELECT meta FROM items WHERE app=? AND item_id=?", (app, item_id))
        was = (db.jload(r["meta"], {}) or {}).get("is") if r else None
        return bool(was and ident and was != ident)

    @staticmethod
    def forget_title(app, item_id):
        """Its results and files aren't those of the title that has the number now. What was changed can still be undone: that goes
        by the paths, and a change that belongs to no title is never taken for one of the new title's."""
        with db.together():
            db.x("UPDATE bazarr_tried SET file_id=NULL WHERE app=? AND file_id IN (SELECT file_id FROM files WHERE app=? AND item_id=?)", (app, app, item_id))
            for table in ("changes", "activity"):
                db.x(f"UPDATE {table} SET item_id=NULL, file_id=NULL WHERE app=? AND item_id=?", (app, item_id))
            db.x("DELETE FROM files WHERE app=? AND item_id=?", (app, item_id))
            db.x("DELETE FROM items WHERE app=? AND item_id=?", (app, item_id))
        kept.forget_covers(app, item_id)

    def renumbered(self, app, listed, confirmed):
        """The numbers of several titles mean others now: Sonarr/Radarr was set up again, or this is another one (a wrong address?).
        Only you know which, so nothing is touched until you say. True: wait. One title alone was only matched anew."""
        strange = sum(self.another(app, it["id"], self.ident(app, it)) for it in listed)
        before = settings.get(f"_missing_{app}") or {}
        if strange < 2 or (confirmed and strange <= before.get("strange", 0)):
            return False
        ids, known = {it["id"] for it in listed}, [r["item_id"] for r in db.q("SELECT item_id FROM items WHERE app=?", (app,))]
        if before.get("strange") != strange:
            db.log("error", say("{title} has other titles under the same numbers", title=app.title()), say("Titles: {n}. Is the address right? Nothing was changed. If you set {title} up again, confirm it at the top of the page.", n=strange, title=app.title()))
        settings.set(f"_missing_{app}", {"gone": sum(i not in ids for i in known), "known": len(known), "strange": strange})
        return True

    @staticmethod
    def ident(app, it):
        return str(it.get("tvdbId" if app == "sonarr" else "tmdbId") or "")

    def sync_library(self, app, touch=True, confirmed=False):
        """touch=False: only what Sonarr/Radarr say, no look at the disks."""
        c = arr.client(app)
        seen = set()
        try:
            tag_names = {t["id"]: t.get("label") or "" for t in c.tags()}
        except Exception:  # noqa: BLE001 - tags are only a hint for anime detection
            tag_names = {}
        listed, strange = c.items(), 0
        if self.renumbered(app, listed, confirmed):
            return
        described = plex.descriptions(app)       # None: Jellyfin didn't answer
        ids, known, was = {it["id"] for it in listed}, set(), {}
        for r in db.q("SELECT item_id, meta, enabled FROM items WHERE app=?", (app,)):
            known.add(r["item_id"])
            if r["item_id"] not in ids and (ident := (db.jload(r["meta"], {}) or {}).get("is")):
                was[ident] = r["enabled"]        # taken out, and perhaps added again under another number
        for it in listed:
            iid = it["id"]
            seen.add(iid)
            imgs = {i.get("coverType"): i.get("remoteUrl") or i.get("url") for i in it.get("images") or []}
            meta = {"overview": it.get("overview") or "", "network": it.get("network") or it.get("studio") or "",
                    "genres": it.get("genres") or [], "series_type": it.get("seriesType") or "",
                    "original_language": (it.get("originalLanguage") or {}).get("name") or "",
                    "tags": [tag_names[t] for t in it.get("tags") or [] if tag_names.get(t)],
                    "has_poster": bool(imgs.get("poster")), "has_fanart": bool(imgs.get("fanart"))}
            text = plex.description_of(described, it)
            had = db.q1("SELECT meta FROM items WHERE app=? AND item_id=?", (app, iid)) or {}
            had = db.jload(had.get("meta"), {}) or {}
            if described is None:
                text = had.get("overview") if had.get("overview_from") == "jellyfin" else None
            if text:
                meta.update(overview=text, overview_from="jellyfin")
            meta["is"] = self.ident(app, it)
            if self.another(app, iid, meta["is"]):
                strange += 1
                self.forget_title(app, iid)
                had = {}
            if app == "radarr":
                meta["runtime"] = it.get("runtime") or 0
                meta["runs"] = arr.seconds(((it.get("movieFile") or {}).get("mediaInfo") or {}).get("runTime")) or (had.get("runs") if it.get("hasFile") else None)
            files = (it.get("statistics") or {}).get("episodeFileCount") if app == "sonarr" else \
                (1 if it.get("hasFile") else 0)
            db.x("INSERT INTO items (app, item_id, title, sort_title, year, path, meta, file_count, last_sync, enabled) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(app, item_id) DO UPDATE SET title=excluded.title, "
                 "sort_title=excluded.sort_title, year=excluded.year, path=excluded.path, meta=excluded.meta, "
                 "file_count=excluded.file_count, last_sync=excluded.last_sync",
                 (app, iid, it.get("title"), it.get("sortTitle") or it.get("title"), it.get("year"), it.get("path"),
                  json.dumps(meta), files or 0, now(), was.get(meta["is"], 1 if settings.get("monitor_new") else 0)))
            self.note_length(app, iid, it.get("title"), had, meta)
            if iid not in known and was.get(meta["is"]) and not touch:       # otherwise its files are looked at in a moment anyway
                self.enqueue("hook_item", app, iid)
        if strange:
            db.log("info", say("{title} numbers its titles anew", title=app.title()), say("{n} titles got the numbers of others, probably after {title} was set up again. Napisync forgot their results, and they are monitored only if new titles are. Choose again what to monitor.", n=strange, title=app.title()))
        roots = {library.root_of(r["path"]) for r in db.q("SELECT path FROM items WHERE app=?", (app,))} if touch else ()
        if touch and not any(library.hangs(r) for r in roots if r):
            try:
                pathfind.auto_map(app)
            except Exception:  # noqa: BLE001 - a guess that fails must not stop the sync
                log.exception("automatic path mapping failed")
        known = [r["item_id"] for r in db.q("SELECT item_id FROM items WHERE app=?", (app,))]
        gone = [i for i in known if i not in seen]
        before = settings.get(f"_missing_{app}") or {}
        # your confirmation covers the number you were shown, not whatever is missing by now
        if self.looks_wrong(len(gone), len(known), len(listed)) and not (confirmed and len(gone) <= before.get("gone", 0)):
            if before.get("gone") != len(gone):
                db.log("error", say("{title} doesn't list part of the library", title=app.title()), say("{gone} of {known} items are missing. Nothing was removed from Napisync. If you meant that, confirm the removal at the top of the page.", gone=len(gone), known=len(known)))
            settings.set(f"_missing_{app}", {"gone": len(gone), "known": len(known)})
            return
        for iid in gone:
            db.x("DELETE FROM items WHERE app=? AND item_id=?", (app, iid))
            db.x("DELETE FROM files WHERE app=? AND item_id=?", (app, iid))
        if before:
            settings.set(f"_missing_{app}", None)

    def job_sync_item(self, app, item_id):
        if not db.q1("SELECT 1 FROM items WHERE app=? AND item_id=?", (app, item_id)):
            self.sync_library(app)
        self.sync_files(app, item_id)

    job_hook_item = job_sync_item   # a webhook: the same, but it keeps to the working hours

    def job_list_item(self, app, item_id):
        """Opening a page: get the file list from Sonarr/Radarr, without looking at the disks."""
        self.sync_files(app, item_id, touch=False)

    def sync_files(self, app, item_id, touch=True):
        """Pull the item's files from Sonarr/Radarr; queue a check for anything new or changed."""
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, item_id))
        if not item or (settings.get(f"_missing_{app}") or {}).get("strange"):       # whose files would they be?
            return
        if touch and item["enabled"]:
            self.require_library(item)
            self.note_writable(item)
        c = arr.client(app)
        files = c.files(item_id)
        eps = {}
        if app == "sonarr":
            for e in c.episodes(item_id):
                if e.get("episodeFileId"):
                    eps.setdefault(e["episodeFileId"], []).append(e)
        seen = set()
        for f in files:
            fid = f["id"]
            seen.add(fid)
            fe = eps.get(fid, [])
            label = ep_label(fe) if app == "sonarr" else "Movie"
            mi = f.get("mediaInfo") or {}
            season = fe[0].get("seasonNumber") if fe else f.get("seasonNumber")
            episode = min((e.get("episodeNumber", 0) for e in fe), default=0)
            ep_ids = json.dumps(sorted(e["id"] for e in fe if e.get("id")))
            ep_title = " / ".join(e.get("title") or "" for e in fe if e.get("title"))[:300]
            db.x("DELETE FROM files WHERE app=? AND file_id=? AND item_id!=?", (app, fid, item_id))      # the number was another title's
            db.x("INSERT INTO files (app, file_id, item_id, label, season, episode, path, size, audio, arr_subs, updated_at, "
                 "ep_ids, ep_title) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(app, file_id) DO UPDATE SET "
                 "label=excluded.label, season=excluded.season, episode=excluded.episode, path=excluded.path, "
                 "size=excluded.size, audio=excluded.audio, arr_subs=excluded.arr_subs, ep_ids=excluded.ep_ids, "
                 "ep_title=excluded.ep_title",
                 (app, fid, item_id, label, season, episode, f.get("path"), f.get("size"),
                  mi.get("audioLanguages") or "", mi.get("subtitles") or "", now(), ep_ids, ep_title))
            mine = {code: r for code, r in results.rows(app, fid).items() if r["status"] not in self.HANDS_OFF}
            if touch and item["enabled"] and mine:
                sig = local_sig(settings.map_path(f.get("path")))
                if sig is None:
                    results.change(app, fid, when={r["status"] for r in mine.values()} - {"error"}, status="error",
                                   detail=self._missing_file_msg(f.get("path")), updated_at=now())
                elif any(r["sig"] != sig or r["status"] == "unchecked" or "Not monitored, so nothing was changed" in (r["detail"] or "") for r in mine.values()):
                    self.enqueue("check", app, fid)
        runs = arr.seconds((files[0].get("mediaInfo") or {}).get("runTime")) if app == "radarr" and len(files) == 1 else None
        had = db.jload(item["meta"], {}) or {}
        if runs and runs != had.get("runs"):
            db.x("UPDATE items SET meta=? WHERE app=? AND item_id=?", (json.dumps({**had, "runs": runs}), app, item_id))
            self.note_length(app, item_id, item["title"], had, {**had, "runs": runs})
        known = [r["file_id"] for r in db.q("SELECT file_id FROM files WHERE app=? AND item_id=?", (app, item_id))]
        gone = [i for i in known if i not in seen]
        if len(files) < (item["file_count"] or 0) and self.looks_wrong(len(gone), len(known), len(files)):
            log.warning("%s lists %d file(s) of %s but counts %d: kept what was known", app, len(files), item["title"],
                        item["file_count"])
        else:
            for fid in gone:
                db.x("DELETE FROM files WHERE app=? AND file_id=?", (app, fid))
        self.refresh_item(app, item_id)

    @staticmethod
    def note_writable(item):
        """For the Settings page, which must not look at the disks itself."""
        folder = settings.map_path(item["path"])
        ok = os.path.isdir(folder) and os.access(folder, os.W_OK)
        if settings.get("_media_writable") is not ok:
            settings.set("_media_writable", ok)

    @staticmethod
    def note_length(app, item_id, title, had, meta):
        """Once for each file that is probably another film."""
        if arr.another_film(meta) and (had.get("runs"), had.get("runtime")) != (meta["runs"], meta["runtime"]):
            db.log("review", say("Is {title} another film?", title=title), say("The video is {runs} long, but Radarr says the film takes {said}.", runs=i18n.length(meta["runs"]), said=i18n.length(meta["runtime"] * 60)), app, item_id)

    ASK_AGAIN = 600        # seconds: a wrong path makes every file go missing, and Sonarr/Radarr aren't to blame

    def seek(self, app, f, then=None):
        """The row of a file as it is now. When it isn't where it should be, Sonarr/Radarr may have renamed or replaced it, or its title
        was added again, and nobody told Napisync: they are asked, without a look at the disks. None: it's gone, and if another
        file has its place, `then` (a kind of job) is queued for that one."""
        def there(r):
            return os.path.exists(settings.map_path(r["path"]))

        def again():
            return db.q1("SELECT * FROM files WHERE app=? AND file_id=? AND item_id=?", (app, f["file_id"], f["item_id"]))

        def ask(what, fn, *args, **kw):
            if time.monotonic() - self.asked_arr.get(what, -self.ASK_AGAIN) < self.ASK_AGAIN:
                return
            self.asked_arr = {k: t for k, t in self.asked_arr.items() if time.monotonic() - t < self.ASK_AGAIN} | {what: time.monotonic()}
            try:
                fn(*args, **kw)
            except (arr.ArrError, KeyError, TypeError, ValueError, AttributeError) as e:
                log.warning("couldn't ask %s about a missing file: %s", app, e)
        if there(f):
            return f
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        ident, home = (db.jload(item.get("meta"), {}) or {}).get("is"), f["item_id"]
        ask((app, home), self.sync_files, app, home, touch=False)
        if (r := again()) and not there(r):
            ask((app,), self.sync_library, app, touch=False)
            r = again()
        if r:
            return r
        if ident and not db.q1("SELECT 1 FROM items WHERE app=? AND item_id=?", (app, home)):
            home = next((x["item_id"] for x in db.q("SELECT item_id, meta FROM items WHERE app=?", (app,)) if (db.jload(x["meta"], {}) or {}).get("is") == ident), None)
            if home is not None:
                ask((app, home), self.sync_files, app, home, touch=False)
        for x in db.q("SELECT file_id FROM files WHERE app=? AND item_id=? AND (app='radarr' OR (season IS ? AND episode IS ?))", (app, home, f["season"], f["episode"])) if then else ():
            self.enqueue(then, app, x["file_id"])
        return None

    @staticmethod
    def _missing_file_msg(path):
        local = settings.map_path(path)
        return (f"Napisync can't see the file. Sonarr/Radarr say {path}" +
                (f", which is {local} in Napisync" if local != path else "") +
                ". Napisync tries to find the right folder by itself on each library sync; if it can't, mount your media "
                "at the same path Sonarr/Radarr use, or add a path mapping in Settings (e.g. /tv=/media/tv).")

    def refresh_item(self, app, item_id):
        rows = db.q("SELECT status FROM files WHERE app=? AND item_id=?", (app, item_id))
        counts = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        st = {r["status"] for r in rows}
        if st - {"na"}:
            st -= {"na"}   # says nothing about the other files
        state = ("red" if st & set(BAD_STATES) else "yellow" if st & set(UNSURE_STATES + ("gen_queued",)) else
                 "green" if st and st <= set(OK_STATES + ("ignored", "na")) else "none")
        if st == {"unchecked"} or not st:
            state = "none"
        db.x("UPDATE items SET summary=?, state=? WHERE app=? AND item_id=?",
             (json.dumps(counts), state, app, item_id))
        self.queue_tidy(app, item_id)

    def _set(self, app, file_id, **kw):
        results.put(app, file_id, updated_at=now(), **kw)
        if kw.get("status", "out_of_sync") != "out_of_sync":
            history.unplan(app, file_id, languages.primary())
        if "status" in kw or "source" in kw:
            self.count_extras(app, file_id)

    # ------------------------------------------------------------- telling other apps
    _scan_due = {}
    _scan_lock = threading.Lock()

    def media_changed(self, app, f):
        """Subarr wrote or removed a subtitle: Plex/Jellyfin refresh the item, and Bazarr re-reads that show's
        subtitles (once per show, half a minute after the last change, so a bulk run is one scan)."""
        plex.refresh(f["path"])
        if not bazarr.Bazarr().configured:
            return
        key = (app, f["item_id"])
        with self._scan_lock:
            first = key not in self._scan_due
            self._scan_due[key] = time.time() + 30
        if first:
            threading.Thread(target=self._bazarr_scan_later, args=key, daemon=True).start()

    def _bazarr_scan_later(self, app, item_id):
        while True:
            with self._scan_lock:
                wait = self._scan_due[(app, item_id)] - time.time()
                if wait <= 0:
                    del self._scan_due[(app, item_id)]
                    break
            time.sleep(min(wait, 5))
        try:
            bazarr.Bazarr().scan_disk(app, item_id)
        except Exception as e:  # noqa: BLE001 - only a courtesy
            log.info("Bazarr scan for %s %s didn't work: %s", app, item_id, e)

    def rename_tagged_files(self):
        """Up to 0.15, Subarr could add an extra word to the files it wrote (Show.en.Subarr.srt). Bazarr then
        thinks the subtitle is missing. Once: rename them to Show.en.srt, keeping the one Subarr verified."""
        tag = (settings.get("output_tag") or "").strip()
        if not tag:
            return 0
        pat = re.compile(r"^\.([A-Za-z]{2,3}(?:-[A-Za-z]{2})?)\." + re.escape(tag) + r"\.(srt|ass|ssa|vtt)$", re.I)
        renamed, items = 0, set()
        for f in db.q("SELECT * FROM files"):
            local = settings.map_path(f["path"])
            folder, stem = os.path.dirname(local), os.path.splitext(os.path.basename(local))[0]
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            src = db.jload(f.get("source"), {}) or {}
            for name in names:
                if not name.startswith(stem + "."):
                    continue
                m = pat.match(name[len(stem):])
                if not m:
                    continue
                old = os.path.join(folder, name)
                new = os.path.join(folder, f"{stem}.{m.group(1)}.{m.group(2)}")
                try:
                    if os.path.exists(new):
                        with open(old, "rb") as a, open(new, "rb") as b:
                            same = a.read() == b.read()
                        if same:
                            writer.remove_sidecar(f["app"], f["item_id"], f["file_id"], old, "an identical copy")
                            old = None
                        else:                           # the tagged one is Subarr's: it wins, the other is kept
                            writer.remove_sidecar(f["app"], f["item_id"], f["file_id"], new,
                                                  "replaced by Napisync's own subtitle when it dropped the extra name")
                    if old:
                        writer.rename(old, new)
                except OSError as e:
                    log.warning("couldn't rename %s: %s", name, e)
                    continue
                renamed += 1
                items.add((f["app"], f["item_id"]))
                old_full = os.path.join(folder, name)
                changed = False
                for k in ("written", "path"):
                    if src.get(k) and os.path.realpath(src[k]) == os.path.realpath(old_full):
                        src[k], changed = new, True
                if changed:
                    db.x("UPDATE files SET source=? WHERE app=? AND file_id=?", (json.dumps(src), f["app"], f["file_id"]))
                db.x("UPDATE changes SET path=? WHERE path=?", (new, old_full))
        settings.set("output_tag", "")
        if renamed:
            db.log("info", f"Renamed {renamed} subtitle file(s) to the standard name",
                   f"Files like Show.en.{tag}.srt are now Show.en.srt, so Bazarr and players recognise them. "
                   "Bazarr was asked to re-read those shows.")
            if self.bazarr_on():
                for app, item_id in items:
                    try:
                        bazarr.Bazarr().scan_disk(app, item_id)
                    except Exception:  # noqa: BLE001
                        pass
        return renamed

    @staticmethod
    def needs_cleaning(text):
        return "\\h" in text or "\\N" in text or re.search(r"\{\\(?!an[1-9]\})", text) is not None

    def clean_codes(self, app, file_id, path=None, measured=None):
        """An SRT/VTT file with ASS codes left in it (\\h, \\N, {\\i1}): most players show them as text.
        Rewrite it clean (timing and words unchanged); the original is kept for Restore. True if it changed.
        measured: checksum of the file that was just checked; another one isn't touched."""
        if settings.get("dry_run") or not settings.get("clean_codes") or self.left_alone():
            return False
        f = results.file(app, file_id)
        if not f:
            return False
        src = db.jload(f["source"], {}) or {}
        path = path or src.get("written") or (src.get("path") if src.get("kind") == "sidecar" else None)
        if not path or not path.lower().endswith((".srt", ".vtt")) or not os.path.isfile(path):
            return False
        try:
            data = subs.read(path)
            if measured and writer.sha(data) != measured:
                return False
            text = subs.decode(data, src.get("lang") or languages.primary())
            text = text.replace("\r\n", "\n")
            if not self.needs_cleaning(text):
                return False
            sub = subs.parse(text, "vtt" if path.lower().endswith(".vtt") else "srt")
            new = sub.dumps()
            if new == text:
                return False
            writer.save(app, f["item_id"], file_id, "clean", path, new,
                        extra={"why": "removed formatting codes players show as text"}, lang=languages.primary(), expect={path: writer.sha(data)})
        except Exception as e:  # noqa: BLE001
            log.warning("couldn't clean %s: %s", path, e)
            return False
        # a cleaned subtitle isn't a new one: keep the verdict, don't check again
        self.resign(app, file_id, f["sig"], settings.map_path(f["path"]))
        return True

    def clean_written_srt(self):
        """Once: subtitle files Subarr checked or wrote before 0.16.2 may have ASS codes left in them (\\h shown
        as text in most players). Clean them; timing and words unchanged, originals kept for Restore."""
        if settings.get("_srt_cleaned_v") == 2:
            return 0
        n = 0
        for f in db.q("SELECT app, file_id FROM files WHERE source LIKE '%sidecar%' OR source LIKE '%written%'"):
            if self.clean_codes(f["app"], f["file_id"]):
                n += 1
        settings.set("_srt_cleaned_v", 2)
        if n:
            db.log("info", f"Cleaned up {n} subtitle file(s)", "Removed leftover formatting codes (like \\h) that "
                   "players showed as text. Timing and words are unchanged; each original can be restored.")
        return n

    def restore_removed_sdh(self):
        """Once (0.18.1): "Remove other subtitles" used to remove your language's SDH and forced subtitle files
        too. Put back the ones still in the backup folder, unless that episode already has one."""
        if settings.get("_sdh_restored_v") == 1:
            return 0
        target = languages.name(languages.primary())
        n = 0
        for ch in db.q("SELECT * FROM changes WHERE kind='remove_sidecar' AND status='active' ORDER BY id DESC"):
            why = (db.jload(ch["extra"], {}) or {}).get("why") or ""
            if why.startswith("extra ") or not (why.startswith(f"{target} SDH") or why.startswith(f"{target} forced")):
                continue
            if os.path.exists(ch["path"]):
                continue
            try:
                writer.restore(ch["id"])
                n += 1
            except Exception as e:  # noqa: BLE001
                log.warning("couldn't put back %s: %s", ch["path"], e)
        settings.set("_sdh_restored_v", 1)
        if n:
            db.log("info", f"Put back {n} SDH/forced subtitle file(s)",
                   "Remove other subtitles now keeps your language's SDH and forced subtitles. The files it had "
                   "removed were still in the backup folder and are back next to their videos.")
        return n

    def repair_removed_written(self):
        """0.13-0.15 bug: clean-up could treat the subtitle Subarr wrote (re-timed etc.) as an extra and move it
        to the backup folder, keeping the bad track it replaced. Put those files back and tidy again."""
        n = 0
        for ch in db.q("SELECT * FROM changes WHERE kind='remove_sidecar' AND status='active'"):
            f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (ch["app"], ch["file_id"]))
            src = db.jload((f or {}).get("source"), {}) or {}
            if not f or not src.get("written") or os.path.realpath(ch["path"]) != os.path.realpath(src["written"]):
                continue
            if os.path.exists(ch["path"]):
                continue
            try:
                writer.restore(ch["id"])
            except Exception as e:  # noqa: BLE001
                log.warning("couldn't put back %s: %s", ch["path"], e)
                continue
            n += 1
            db.x("UPDATE files SET tidy_sig=NULL, extras=NULL WHERE app=? AND file_id=?", (ch["app"], ch["file_id"]))
            it = db.q1("SELECT title FROM items WHERE app=? AND item_id=?", (ch["app"], ch["item_id"])) or {}
            db.log("info", f"Put back Napisync's subtitle: {it.get('title', '?')} {f.get('label') or ''}".strip(),
                   f"Clean-up had moved {os.path.basename(ch['path'])} (the subtitle Napisync fixed or wrote) to the "
                   "backup folder by mistake. It's back next to the video.", ch["app"], ch["item_id"], ch["file_id"])
        if n:
            log.info("Put back %d subtitle file(s) that clean-up had removed by mistake", n)
        return n

    def _backfill_extras(self):
        """Files checked before Subarr counted other subtitles: count them once, slowly, in the background."""
        if not (features.GENERATE or features.REMOVE_TRACKS):
            return      # all of this repairs what older Subarr versions did: Napisync changes no file on its own
        while True:
            time.sleep(30)
            if not settings.get("dry_run") and settings.checks_allowed(settings.local_now()):
                break   # these read and change files: never in dry run, and only in the working hours
        for fix in (self.rename_tagged_files, self.repair_removed_written, self.clean_written_srt,
                    self.learn_names_backfill, self.recase_generated, self.restore_removed_sdh):
            try:
                fix()
            except Exception:  # noqa: BLE001
                log.exception("%s failed", fix.__name__)
        if settings.get("_extras_counted_v") != 3:
            db.x("UPDATE files SET extras=NULL")   # counted by 0.15.0's rule: count again
            settings.set("_extras_counted_v", 3)
        marks = ",".join("?" * len(OK_STATES))
        for r in db.q(f"SELECT app, file_id FROM files WHERE extras IS NULL AND status IN ({marks})", OK_STATES):
            try:
                self.count_extras(r["app"], r["file_id"])
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.05)

    def count_extras(self, app, file_id):
        """How many subtitles besides the one that checked out (for the Remove other subtitles button).
        NULL when there's no subtitle that checked out."""
        if not features.REMOVE_TRACKS:
            return   # only that button needs it, and it reads the video
        f = results.file(app, file_id)
        n = None
        if f and f["status"] in OK_STATES:
            try:
                emb, side = self.tidy_plan(f, settings.map_path(f["path"]), everything=True)
                n = len(emb) + len(side)
            except Exception:  # noqa: BLE001 - only a button's label
                n = None
        db.x("UPDATE files SET extras=? WHERE app=? AND file_id=?", (n, app, file_id))

    # ------------------------------------------------------------- choosing what to check
    @staticmethod
    def dub_info(app, f):
        """What Dubbarr knows about this file (status, what each audio track really is), or {}."""
        if not peer.configured():
            return {}
        return peer.files(app, f["item_id"]).get(int(f["file_id"])) or {}

    def choose(self, local, dub=None, original=None):
        """Find the subtitle to check and the audio to check it against (original: the language the title was made in)."""
        info = media.probe(local)
        if info and dub and isinstance(dub.get("audio"), list) and len(dub["audio"]) == len(info["audio"]):
            # Dubbarr listened to the tracks: trust that over the tags (mislabeled / untagged audio)
            for a, code in zip(info["audio"], dub["audio"]):
                code = languages.canonical(code or "")
                if languages.known(code):
                    a["lang"] = code
        if not info:
            return None, "Couldn't read the file with ffprobe."
        if info["duration"] > media.LONGEST:
            return None, say("The file says it lasts {x} hours, which can't be true, so it wasn't measured. It may be damaged.", x=round(info["duration"] / 3600))
        target = languages.primary()
        side = [s for s in media.sidecars(local) if settings.get("check_forced") or not s["forced"]]
        tagged = [s for s in side if s["lang"] == target]
        mine = settings.get("assume_untagged_sidecar") and target == languages.wanted()[0]        # or one file would count in every language
        untagged = [s for s in side if not s["lang"]] if mine else []
        pick = sorted(tagged, key=lambda s: (s["sdh"], len(s["tags"]), s["path"])) or untagged
        src = None
        if pick:
            s = pick[0]
            src = {"kind": "sidecar", "path": s["path"], "fmt": "ass" if s["fmt"] in ("ass", "ssa") else s["fmt"],
                   "lang": s["lang"] or target, "others": [x["path"] for x in tagged + untagged if x is not s]}
        else:
            emb = [s for s in info["subs"] if s["lang"] == target and (settings.get("check_forced") or not s["forced"])]
            text = [s for s in emb if s["text"]]
            self.will_need = (local, [(s["n"], "ass" if s["codec"] in ("ass", "ssa") else "srt") for s in info["subs"]
                                      if s["text"] and (s["lang"] in languages.wanted() or s["lang"] == original)])
            if text:
                s = sorted(text, key=lambda s: (s["sdh"], not s["default"]))[0]
                src = {"kind": "embedded", "n": s["n"], "codec": s["codec"],
                       "fmt": "ass" if s["codec"] in ("ass", "ssa") else "srt", "lang": target, "title": s["title"]}
            elif emb:
                s = sorted(emb, key=lambda s: (s["sdh"], not s["default"]))[0]
                src = {"kind": "image", "n": s["n"], "codec": s["codec"], "lang": target, "title": s["title"]}
        tracks = info["audio"]
        if not tracks:
            return None, "The file has no audio track."
        if self.voice and self.voice[0] == local:
            tracks = [{**a, "lang": self.voice[2]} if a["n"] == self.voice[1] and not a["lang"] else a for a in tracks]
        order, why = self.reference_audio(tracks, target, original)
        return {"info": info, "source": src, "audio": order, "target": target, "why": why}, None

    # Languages whose "dub" is usually a voice-over: one reader, a second or two behind the actors, original underneath.
    VOICE_OVER = ("pol", "rus", "ukr")
    NOT_DIALOGUE = re.compile(r"comment|komentarz|descri|opis|\bad\b|isolated|score", re.I)

    @classmethod
    def reference_audio(cls, tracks, target, original):
        """(audio tracks to measure against, why there are none).

        Only the original language counts: a voice-over runs late on purpose, so measuring against it would push good
        subtitles out of sync. Polish audio is the reference only for Polish productions."""
        speech = [a for a in tracks if not cls.NOT_DIALOGUE.search(a.get("title") or "")] or tracks
        if original:
            hits = sorted((a for a in speech if a["lang"] == original), key=lambda a: not a["default"])
            if hits:
                return hits[:1], ""
            if len(speech) == 1 and not speech[0]["lang"] and target == original:
                return [{**speech[0], "check": {"text_only": True}}], ""   # the words will tell if it's the right track
            have = ", ".join(sorted({languages.name(a["lang"]) if a["lang"] else say("no language tag") for a in tracks}))
            return [], (say("No reliable track in the original language ({name}); in the file: {have}. A voice-over or a dub can't be used for measuring.", name=languages.name(original), have=have))
        # Sonarr/Radarr didn't say: the subtitle's own language first, then the main track, but never a voice-over
        sure = [a for a in speech if a["lang"] not in cls.VOICE_OVER and (a["lang"] or target not in cls.VOICE_OVER)]
        if not sure:
            return [], say("The original language is unknown, and the only track may be a voice-over.")
        order = [a for a in sure if a["lang"] == target][:1]
        main = next((a for a in sure if a["default"]), sure[0])
        return order + [main] * (main not in order), ""

    @classmethod
    def not_applicable(cls, info, target, found, original):
        """Why this file's subtitles are none of our business ('' if they are). Only about your own language: a film you
        can listen to in Polish needs no subtitles."""
        home = languages.home()
        if home not in languages.wanted():
            return ""
        name = languages.name(home)
        if original == home:
            return say("Made in your language ({name}): subtitles aren't checked.", name=name)
        speech = [a for a in info["audio"] if not cls.NOT_DIALOGUE.search(a.get("title") or "")] or info["audio"]
        if all(a["lang"] == home for a in speech):
            return say("The video has audio only in your language ({name}): no subtitles needed.", name=name)
        if target == home and not found and any(a["lang"] == home for a in speech):
            return say("No subtitles, but there is a voice-over or a dub ({name}).", name=name)
        return ""

    @staticmethod
    def original_language(item):
        """Canonical code of the language the title was made in, '' if Sonarr/Radarr didn't say."""
        meta = db.jload((item or {}).get("meta"), {}) or {}
        return languages.canonical(re.sub(r"\s*\(.*\)$", "", meta.get("original_language") or ""))

    # ------------------------------------------------------------- anime
    @staticmethod
    def anime_reason(item):
        """Why this show/movie counts as anime ('' if it doesn't). Anime subtitles are usually translated from
        the Japanese, so an English dub's words won't match them even when the timing is perfect."""
        item = item or {}
        if item.get("anime") == 1:
            return "set to anime on this page"
        if item.get("anime") == 0 or not settings.get("anime_detect"):
            return ""
        meta = db.jload(item.get("meta"), {}) or {}
        if (meta.get("series_type") or "").lower() == "anime":
            return "Sonarr's series type is Anime"
        if any((t or "").lower() == "anime" for t in meta.get("tags") or []):
            return "tagged anime"
        genres = [(g or "").lower() for g in meta.get("genres") or []]
        if "anime" in genres:
            return "genre Anime"
        if "animation" in genres and (meta.get("original_language") or "").lower() == "japanese":
            return "Japanese animation"
        return ""

    def is_anime(self, item):
        return bool(self.anime_reason(item))

    def check_plan(self, ch, anime):
        """Which audio tracks to check against, in order, and how.

        Normal: the subtitle's own language first (words compared), then the main track (timing).
        Anime: timing only, against the original (usually Japanese) track; a dub only as a fallback, or when it's
        the only track, with more slack (dub lines are written to fit the original mouth movements, so translated
        subtitles land close to them, but not exactly). Signs, songs and notes are left out of the timing."""
        if not anime:
            return [(a, dict(a.get("check") or {})) for a in ch["audio"]]
        tracks, target = ch["info"]["audio"], ch["target"]
        orig = sorted([a for a in tracks if a["lang"] and a["lang"] != target and a["lang"] not in self.VOICE_OVER],
                      key=lambda a: (a["lang"] != "jpn", not a["default"]))
        dub = [a for a in tracks if a["lang"] == target and target not in self.VOICE_OVER] or [a for a in tracks if not a["lang"]]
        plan = []
        if orig:
            plan.append((orig[0], {"timing_only": True, "strict": True}))
        if dub:
            slack = max(float(settings.get("anime_dub_tolerance") or 0.75), cfg().tolerance)
            plan.append((dub[0], {"timing_only": True, "strict": True, "tolerance": slack}))
        return plan or [(a, {"timing_only": True, "strict": True}) for a in ch["audio"][:1]]

    # ------------------------------------------------------------- the check
    # results no automatic check touches
    HANDS_OFF = ("ignored", *results.QUEUED)

    def job_check(self, app, file_id, manual=False, forced=False, lang=None):
        """Check the file's subtitles in every language wanted. The original language first (words can be compared), so
        that a translation can be compared with it. manual (Fix) may be about one language only: lang."""
        langs = languages.wanted()
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        for code, r in results.rows(app, file_id).items():
            if (r["detail"] or "").endswith(self.CANCELLED):       # an old message next to a check that is running would only confuse
                results.put(app, file_id, code, detail="")
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        if not self.begun(app, f, (manual or forced or self.lane in self.CLICKED) and self.current not in self.returned):
            return
        try:
            self.measure_file(app, file_id, f, item, langs, manual, forced, lang)
        finally:
            self.ended(app, file_id)

    # A file that brings the whole program down (out of memory, a crash in a library) would do it again after every restart.
    # So it's written down before the work starts, and struck out when it ends in any way the program lives to see.
    DEATHS = 2

    def begun(self, app, f, asked):
        """False: the program has died over this file too often, and nobody asked for it to be tried again."""
        key, going = f"{app}:{f['file_id']}", settings.get("_checking") or {}
        n = 0 if asked else going.get(key, 0)
        if n >= self.DEATHS:
            settings.set("_checking", {k: v for k, v in going.items() if k != key})
            results.change(app, f["file_id"], when={r["status"] for r in results.rows(app, f["file_id"]).values()} - set(self.HANDS_OFF), status="error",
                           sig=local_sig(settings.map_path(f["path"])), updated_at=now(), detail=say("Napisync was cut off {n} times while checking this file, so it leaves it alone. Press Check to try once more.", n=n))
            self.refresh_item(app, f["item_id"])
            return False
        settings.set("_checking", {**going, key: n + 1})
        return True

    def ended(self, app, file_id):
        going = settings.get("_checking") or {}
        if going.pop(f"{app}:{file_id}", None):
            settings.set("_checking", going)

    def measure_file(self, app, file_id, f, item, langs, manual, forced, lang):
        if (item.get("enabled") or manual or forced) and not os.path.exists(settings.map_path(f["path"])):
            self.require_library(item)
            f = self.seek(app, f, "check_now" if manual or forced else "check")
            if not f:
                return
        original, local = self.original_language(item), settings.map_path(f["path"])
        self.watch(app, f)
        good = self.still_good(app, f, item, local) if item.get("enabled") or manual or forced else set()
        if manual and good and not self.enough(app, file_id, good, lang):
            good = set()
        whole = bool(good) and good >= results.rows(app, file_id).keys()       # nothing has changed since it was measured
        self.know_nothing()
        if whole and not manual:
            results.change(app, file_id, sig=local_sig(local))
            return self.look_for_cc(app, f)
        if item.get("enabled") or manual or forced:
            judged = self.judged(app, f, original)
            langs = [c for c in langs if c not in judged]
        self.quiet = not item.get("enabled") and not manual       # only reported: no notices
        self.unsure = []      # results that need you: said at the end, when the other languages have had their say
        try:
            for code in sorted(langs, key=lambda c: (c != original, c not in langs[:2], c == languages.home())):
                if len(langs) > 1 and results.rows(app, file_id)[code]["status"] in self.HANDS_OFF:
                    continue
                self.at(app, f, "check", lang=code)
                if code in good and self.keep(app, f, item, code, local, manual, manual and lang in (None, code), whole):
                    continue
                whole = False
                with languages.using(code):
                    try:
                        self.hear_original(app, f, item, local, original)
                        self.check_language(app, file_id, manual and lang in (None, code), forced)
                    except media.CantRead as e:       # no signature: the next scan tries again
                        self.require_library(item)
                        self._set(app, file_id, status="error", sig=None, last_check=now(), detail=say("ffmpeg couldn't read the sound ({e}), so nothing is known about these subtitles. Napisync tries again with the next scan.", e=e))
                        self.refresh_item(app, f["item_id"])
            if not whole:
                self.settle(app, file_id)       # one measured before the others can now be compared with them
        finally:
            unsure, self.unsure = self.unsure, None
            for args in unsure:
                if results.rows(app, file_id).get(args[0], {}).get("status") == "review":
                    self.ask_you(*args)
        if item.get("enabled") or manual or forced:
            self.look_for_cc(app, f)

    # ------------------------------------------------------------- results that still hold
    def how(self, app, f, item, way=None):
        """Everything besides the files that a result depends on, as one short word."""
        c = cfg()
        said = [way or sync.MEASURE, c.clips, c.min_clips, c.clip_seconds, c.tolerance, c.accept_late, c.accept_early, c.skip_edges, c.model,
                self.original_language(item), self.is_anime(item), self.dub_info(app, f).get("audio"),
                *(settings.get(k) for k in ("home_language", "check_forced", "assume_untagged_sidecar", "trust_disc_subs", "anime_dub_tolerance"))]
        return hashlib.sha1(json.dumps(said).encode()).hexdigest()[:12]

    @staticmethod
    def inputs(local, code, original):
        """The files a result in this language was measured from: the film, and what lies next to it in this language. Those in the
        original language count, too, when nobody checks them for their own sake (hear_original)."""
        st = os.stat(local)
        parts, langs = [f"{st.st_size}:{st.st_mtime_ns}"], {code, ""} | ({original} - set(languages.wanted()))
        for s in sorted(media.sidecars(local), key=lambda x: x["path"]):
            if s["lang"] in langs:
                ss = os.stat(s["path"])
                parts.append(f"{os.path.basename(s['path'])}:{ss.st_size}:{ss.st_mtime_ns}")
        return hashlib.sha1("|".join(parts).encode("utf-8", "surrogateescape")).hexdigest()[:16]

    def resign(self, app, file_id, old, local):
        """Napisync itself changed a file in a way that leaves the results true: those that were valid until now still are."""
        new = local_sig(local)
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        rows = results.rows(app, file_id)
        results.resign(app, file_id, old, new)
        if not (old and new and f):
            return
        original = self.original_language(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])))
        for code, r in rows.items():
            v = db.jload(r["verdict"], None)
            if r["sig"] == old and v and v.get("mark"):
                try:
                    results.put(app, file_id, code, verdict=json.dumps({**v, "mark": {**v["mark"], "of": self.inputs(local, code, original)}}))
                except OSError as e:        # then it's measured once more, that's all
                    log.warning("can't look at the files of %s: %s", local, e)

    def due(self, f, item, r, v, code):
        """Would a check do more here than measure, by the settings as they are now?"""
        if not item.get("enabled") or settings.get("dry_run"):
            return False
        if whole.trusted(v):       # looked at with the whole film: writing it down is that job's business (whole.py)
            return False
        if r["status"] == "out_of_sync":
            return bool(settings.get("auto_fix") and v and sync.auto_ok(v) and not v.get("refused"))
        return (r["status"] == "bad" and self.will_replace(self.is_anime(item)) and not self.asked_lately(f, code)) or (r["status"] == "missing" and bool(settings.get("auto_generate_missing")))

    def asked_lately(self, f, lang):
        """Did Bazarr have nothing that fits within the last week? Then measuring the same file again would only wake the disks."""
        return bool(db.q1("SELECT 1 FROM bazarr_tried WHERE app=? AND file_id=? AND key=? AND what=? AND ts>?",
                          (f["app"], f["file_id"], lang, self.NOTHING, now() - 7 * 86400)))

    def still_good(self, app, f, item, local):
        """The languages whose results need no new measuring: neither the files nor the way of measuring has changed. When in
        doubt, it's measured."""
        sig = local_sig(local)
        if sig is None:
            return set()
        how, original, out, plain, sure = self.how(app, f, item), self.original_language(item), set(), set(), False
        for code, r in results.rows(app, f["file_id"]).items():
            v = db.jload(r["verdict"], None)
            if r["status"] in self.HANDS_OFF or results.judged(r, sig):
                out.add(code)
            elif r["status"] in (None, "error", "unchecked") or self.due(f, item, r, v, code) or \
                    (item.get("enabled") and "Not monitored, so nothing was changed" in (r["detail"] or "")):
                continue
            elif v and v.get("mark"):
                try:
                    if v["mark"].get("of") != self.inputs(local, code, original):
                        continue
                    if v["mark"].get("how") == how:
                        out.add(code)
                        sure = True
                    elif any(v["mark"].get("how") == self.how(app, f, item, way) and sync.still_holds(v, way) for way in range(1, sync.MEASURE)):
                        out.add(code)
                except OSError:
                    continue
            elif not v and r["sig"] == sig:
                (out if r["status"] == "fixed" else plain).add(code)        # you shifted it; or there was nothing to measure
        return out | plain if sure else out

    @staticmethod
    def alone(r, v):
        """Did the words themselves tell this result, so that others may be compared with it?"""
        return bool(v and v.get("firm") and not v.get("ref") and "around" not in v and r["status"] in ("in_sync", "out_of_sync", "fixed"))

    def enough(self, app, file_id, good, lang):
        """Is what's known all it takes to correct this file (lang: only that language)? Not when a correction was refused before,
        when a part was off, or when it rests on subtitles that aren't beyond doubt themselves: then it starts from the beginning."""
        known = {code: (r, db.jload(r["verdict"], {}) or {}) for code, r in results.rows(app, file_id).items()}
        for code, (r, v) in known.items():
            if lang not in (None, code) or r["status"] not in self.UNSETTLED:
                continue
            ref = v.get("ref")
            if code not in good or v.get("refused") or "around" in v:
                return False
            if r["status"] == "out_of_sync" and ref and not (ref in good and ref in known and self.alone(*known[ref]) and not known[ref][1].get("refused")):
                return False
        return True

    def keep(self, app, f, item, code, local, manual, fix, whole):
        """Use the result that's known instead of measuring again, and remember what the others are compared with. manual: something
        in this file is to be corrected; fix: this very language. The correction is confirmed by listening at new spots, as always.
        False: it has to be measured."""
        file_id, r = f["file_id"], results.rows(app, f["file_id"])[code]
        v, src, sig = db.jload(r["verdict"], None), db.jload(r["source"], None), local_sig(local)
        if r["status"] in self.HANDS_OFF or not v or not src or src.get("kind") == "image":
            if not whole or r["status"] == "fixed":
                return False
            return True
        if v.get("accepted") and not fix:         # good enough for you, whatever became of the other languages
            if r["sig"] != sig:
                self._set(app, file_id, sig=sig)
            return True
        ref, fixed = v.get("ref"), r["status"] == "fixed"
        if not self.alone(r, v) and not whole and not dense.sure(v):         # what it was compared with may be another one now
            return False
        off = r["status"] == "out_of_sync" and v["kind"] in sync.FIXABLE
        if manual and v.get("refused"):         # you want it tried again: from the beginning
            return False
        no_good = bool(ref and v.get("mode") == "same" and (self.told.get(ref) or {}).get("refused"))      # the other one's fix, just now
        if off and fix and ref and ref not in self.in_sync and not no_good:
            return False
        with languages.using(code):
            ch, err = self.choose(local, self.dub_info(app, f), self.original_language(item))
            there = (ch or {}).get("source") or {}
            if err or there.get("path") != (src.get("written") or src.get("path")) or (not there.get("path") and there.get("n") != src.get("n")):
                return False
            try:
                sub = self.load_sub(local, there)
            except (subs.Unsure, OSError, RuntimeError):
                return False
            said = v
            if fixed:
                if not v.get("confirmed"):
                    return False
                said = {**{k: x for k, x in v.items() if k != "confirmed"}, **v["confirmed"], "kind": "in_sync", "slope": None, "segments": None}
            self.asis[code] = sub
            self.remember(code, sub, said)
            if fixed:
                self.confirmed.add(code)        # at that time, by listening: the others may be compared with it
            if v.get("refused"):
                self.in_sync.pop(code, None)
                self.strong.discard(code)
            if v.get("firm") and code == self.original_language(item) and not src.get("audio_lang") and "audio_n" in src:
                self.voice = (local, src["audio_n"], code)
            if off and (fix or no_good):
                name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
                self.apply_verdict(app, results.file(app, file_id), item, name, local, sig, src, sub, {**v, "refused": True} if no_good else v,
                                   ch["info"]["duration"], True)
            elif r["sig"] != sig:
                self._set(app, file_id, sig=sig)
        return True

    def hear_original(self, app, f, item, local, original):
        """Subtitles in the original language tell to a few hundredths of a second when each line is said, because their words can be
        compared. When that language isn't on your list, but the subtitles are there, they're listened to all the same, once,
        to compare the others with. They get no result and are never changed."""
        if self.heard_original or not original or original in languages.wanted():
            return
        self.heard_original = True
        if self.is_anime(item):
            return
        with languages.using(original):
            ch, err = self.choose(local, self.dub_info(app, f), original)
            src = None if err else ch["source"]
            if not src or src["kind"] == "image" or not ch["audio"] or not media.readable_name(src.get("path") or ""):
                return
            try:
                sub = self.load_sub(local, src)
            except Exception as e:  # noqa: BLE001 - only a help: without it the others are measured as before
                log.warning("can't use the subtitles in the original language of %s: %s", local, e)
                return
            v, track = self.run_check(local, sub, src, ch, ch["info"]["duration"])
            if v.get("firm"):
                self.asis[original] = sub
                self.remember(original, sub, v)
                self.silent[original] = {**src, "audio_n": track["n"], "audio_lang": track["lang"], "check_kw": track["kw"]}

    # ------------------------------------------------------------- closed captions in the picture
    def look_for_cc(self, app, f):
        """Only says so: nothing is ever cut by itself. A film that was looked at and hasn't changed isn't read again."""
        local = settings.map_path(f["path"])
        try:
            st = os.stat(local)
        except OSError:
            return
        sig = f"{st.st_size}:{int(st.st_mtime)}"
        known = db.q1("SELECT cc, cc_sig, cc_langs FROM files WHERE app=? AND file_id=?", (app, f["file_id"])) or {}
        if known.get("cc_sig") == sig and not self.cc_untold(known):
            return
        self.at(app, f, "cc", lang="cc")
        info = media.probe(local)
        there = cc.find(local, info["duration"], step=self.checkpoint) if info and info["duration"] else None
        if there is None:
            log.warning("can't tell whether %s has captions in the picture", local)
            return
        note = cc.why_not(local) if there else None
        langs = cc.languages_of(local, info["duration"], step=self.checkpoint) if there else []
        self.set_cc(app, f["file_id"], 0 if not there else 2 if note else 1, sig, note)
        db.x("UPDATE files SET cc_langs=? WHERE app=? AND file_id=?", (json.dumps(langs), app, f["file_id"]))

    @staticmethod
    def cc_untold(f):
        """Captions found by a version that didn't look for their language yet."""
        return bool(f["cc"]) and f["cc_langs"] is None

    @staticmethod
    def set_cc(app, file_id, there, sig, note=None):
        db.x("UPDATE files SET cc=?, cc_sig=?, cc_note=?, updated_at=? WHERE app=? AND file_id=?", (there, sig, note, now(), app, file_id))

    def job_cc_item(self, app, item_id):
        """Look for captions in every file of one title, monitored or not: you asked."""
        self.sync_files(app, item_id, touch=False)
        self.require_library(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, item_id)))
        for f in db.q("SELECT * FROM files WHERE app=? AND item_id=? ORDER BY season, episode", (app, item_id)):
            self.checkpoint()
            self.look_for_cc(app, f)

    job_cc_item_now = job_cc_item

    def job_cut_cc(self, app, file_id, batch=None):
        """You clicked: take the captions out of this film. The original stays until you say it may go."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        settings.guard_dry_run(say("cutting CC out of the video"))
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        self.require_library(item)
        name, at = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip(), (app, f["item_id"], file_id)
        self.look_for_cc(app, f)          # replaced since?
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if f["cc"] != 1:
            db.log("info", say("CC not cut out: {name}", name=name), f["cc_note"] or say("No CC was found in this file."), *at)
            return
        if f["cc_ignored"] and f["cc_ignored"] == f["cc_sig"]:      # you changed your mind while it waited
            return
        local = settings.map_path(f["path"])
        sig = local_sig(local)
        self.at(app, f, "cut", 0, 100, lang="cc")

        def step(part):
            self.checkpoint()
            self.on_spot(int(part * 100), 100)
        try:
            cid = writer.strip_cc(app, f["item_id"], file_id, local, step, batch)
        except (OSError, RuntimeError, peer.Busy, subprocess.TimeoutExpired) as e:
            self.require_library(item)       # gone in the meantime? then it isn't the film's fault
            why = writer.STALE if isinstance(e, writer.Changed) else (e.strerror or str(e)) if isinstance(e, OSError) else str(e)
            self.set_cc(app, file_id, 1, f["cc_sig"], say("Not cut, the video stays as it is. {why}", why=why))
            db.log("failed", say("CC not cut out: {name}", name=name), say("The video stays as it is. {why}", why=why), *at)
            return
        st = os.stat(local)
        self.resign(app, file_id, sig, local)       # the subtitles still fit: the times didn't change
        self.set_cc(app, file_id, 0, f"{st.st_size}:{int(st.st_mtime)}")
        extra = db.jload((db.q1("SELECT extra FROM changes WHERE id=?", (cid,)) or {}).get("extra"), {}) or {}
        db.log("fixed", say("CC cut out: {name}", name=name), say("{detail} Watch the video. The original stays until you delete it.", detail=extra.get('detail', '')), *at)
        self.media_changed(app, f)

    def job_drop_original(self, change_id):
        ch = db.q1("SELECT * FROM changes WHERE id=?", (change_id,)) or {}
        at = (ch.get("app"), ch.get("item_id"), ch.get("file_id"))
        self.require_library(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", at[:2]))
        try:
            size = writer.drop_original(change_id)
        except (writer.CantRestore, OSError) as e:
            db.log("error", say("The original of the movie wasn't deleted"), (e.strerror or str(e)) if isinstance(e, OSError) else str(e), *at)
            return
        db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (now(), at[0], at[2]))
        db.log("info", say("The original of the movie was deleted"), say("{basename}: {size} GB freed. The CC in this video can't be brought back any more.", basename=os.path.basename(ch['path']), size=f"{size / 1000000000.0:.1f}"), *at)

    def machine_made(self, app, f, sub, src, target):
        """Who translated this subtitle, if a program did: '' when nothing says so. The file may be signed. If it isn't, but
        its lines start exactly when those of another language do, Bazarr's history knows. The times alone prove nothing:
        people translate from ready subtitles, too."""
        by = content.machine(sub.cues)
        if by or src.get("kind") != "sidecar" or not any(sync.same_times(sub, s) for c, s in self.asis.items() if c != target):
            return by
        b = bazarr.Bazarr()
        try:
            media_id = self.bazarr_id(app, f) if b.configured else None
            return "Bazarr" if media_id is not None and b.translated(app, media_id, src["path"]) else ""
        except (bazarr.BazarrError, AttributeError, TypeError) as e:
            log.warning("can't ask Bazarr where %s comes from: %s", src["path"], e)
            return ""

    def know_nothing(self):
        """What's known about the file being measured, to compare its other subtitles with."""
        self.in_sync = {}      # language -> (its subtitle, how far it is from the speech); one that's off is kept as corrected
        self.told = {}         # language -> the verdict about it, of those whose words were heard
        self.asis = {}         # language -> its subtitle just as it is in the file
        self.strong = set()    # those languages whose words were heard, or that you judged yourself
        self.confirmed = set()  # those whose correction has just been confirmed
        self.blamed = {}       # like in_sync: languages that turned out to have a part that is off
        self.place = None      # (app, file id, path, seconds) of the film being measured: where to listen once more
        self.voice = None      # an audio track without a language whose words turned out to be the original language
        self.heard_original = False
        self.silent = {}       # language -> its source, of those only listened to for the others' sake: see hear_original

    def remember(self, code, sub, v):
        """Words tell exactly when each line is said, so even a subtitle that's off tells when it should have been."""
        firm = bool(v.get("firm"))
        self.told.pop(code, None)
        if firm:
            self.told[code] = v
        if v["kind"] == "in_sync":
            self.in_sync[code] = (sub, v["offset"] or 0.0)
        elif firm and v["kind"] in sync.FIXABLE:
            self.in_sync[code] = (sync.apply_fix(sub, v), 0.0)
        else:
            return
        self.strong.add(code) if firm else self.strong.discard(code)

    def judged(self, app, f, original):
        """Languages in which you said yourself that the subtitle fits. That stays until the files change. The other
        languages are measured as always, and can be compared with these when the sound doesn't decide."""
        known = results.rows(app, f["file_id"])
        if not any(results.judged(r) for r in known.values()):
            return []
        local = settings.map_path(f["path"])
        sig = local_sig(local)
        out = [code for code, r in known.items() if sig and results.judged(r, sig)]
        for code in out if len(out) < len(known) else ():
            with languages.using(code):
                ch, err = self.choose(local, self.dub_info(app, f), original)
                if err or not ch["source"] or ch["source"]["kind"] == "image":
                    continue
                try:
                    self.asis[code] = self.load_sub(local, ch["source"])
                    self.in_sync[code] = (self.asis[code], 0.0)
                    self.strong.add(code)
                except (subs.Unsure, OSError, RuntimeError) as e:
                    log.warning("can't compare with the %s subtitle of %s: %s", code, local, e)
        return out

    def job_compare_judged(self, app, file_id):
        """You said one language fits: compare the others with it whose own measurement didn't lead anywhere."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        self.require_library(item)
        local, original = settings.map_path(f["path"]), self.original_language(item)
        self.know_nothing()
        self.judged(app, f, original)
        self.settle(app, file_id)

    UNSETTLED = ("review", "out_of_sync")

    def rate_first(self, item, rows):
        """{language: the one to rate before it}: both wait for you, and your verdict about the other lets this one be compared with it (settle).
        rows: {language: result}"""
        first, waits = self.original_language(item), {}
        first = first if first in rows else "eng"
        for code, r in rows.items():
            v, src = db.jload(r["verdict"], None) or {}, db.jload(r["source"], None) or {}
            waits[code] = r["status"] == "review" and bool(v) and bool(src) and src.get("kind") != "image"
            if code != first and ("around" in v or (r["detail"] or "").startswith(DISAGREE)):
                waits[code] = False
        return {code: first for code in rows if code != first and waits[code] and waits.get(first)}

    def settle(self, app, file_id):
        """Compare the languages whose own measurement didn't lead anywhere, or led to a fix that no other language has
        confirmed, with those that are in sync. A proposed fix is only ever questioned here, never carried out."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        waiting = [r for r in results.rows(app, file_id).values() if r["status"] in self.UNSETTLED] if f else []
        if not waiting or not self.in_sync:
            return
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        local, original = settings.map_path(f["path"]), self.original_language(item)
        sig = local_sig(local)
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        for code, r in results.rows(app, file_id).items():
            v, src = db.jload(r["verdict"], None), db.jload(r["source"], None)
            if r["status"] not in self.UNSETTLED or r["sig"] != sig or not v or not src or src.get("kind") == "image" or (r["detail"] or "").startswith(DISAGREE):
                continue
            if "around" in v:          # the sound itself said which part is off
                continue
            proposed = r["status"] == "out_of_sync"
            if proposed and (v["kind"] not in sync.FIXABLE or v.get("ref") or any(x in v["detail"] for x in AGREES) or
                             db.q1("SELECT 1 FROM planned WHERE app=? AND file_id=? AND lang=?", (app, file_id, code))):
                continue      # compared already, or you decided to have it changed
            self.at(app, f, "check", lang=code)
            with languages.using(code):
                ch, err = self.choose(local, self.dub_info(app, f), original)
                if err:
                    continue
                try:
                    sub = self.load_sub(local, src)
                except (subs.Unsure, OSError, RuntimeError):
                    continue
                w = self.compare_languages(v, sub, code, ch["info"]["duration"])
                w.update({k: v[k] for k in ("content", "machine", "mark") if k in v})
                if proposed:
                    if w["kind"] == "review" or (w.get("strong") and w.get("ref")):
                        self.apply_verdict(app, results.file(app, file_id), item, name, local, sig, src, sub, w, ch["info"]["duration"],
                                           False, report=not item.get("enabled"))
                elif w.get("against") and not v.get("against"):       # still yours to decide, but now it says what speaks against it
                    self._set(app, file_id, status="review", detail=w["detail"], verdict=json.dumps(w))
                elif w["kind"] in ("in_sync",) + sync.FIXABLE and results.rows(app, file_id)[code]["status"] == "review":
                    self.apply_verdict(app, results.file(app, file_id), item, name, local, sig, src, sub, w, ch["info"]["duration"],
                                       False, report=not item.get("enabled"))
        self.refresh_item(app, f["item_id"])

    def check_language(self, app, file_id, manual, forced):
        f = results.file(app, file_id)
        if not f:
            return
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        if not item.get("enabled") and not (manual or forced):
            return  # unmonitored since it was queued
        # unmonitored: check and report only (Check All / Check button); Fix and Generate still act
        dub = self.dub_info(app, f)
        if dub.get("status") == "replacing":
            self._set(app, file_id, status="unchecked", detail="Dubbarr is replacing this file; the new one is "
                                                              "checked when it arrives.")
            return self.refresh_item(app, f["item_id"])
        care = settings.get("dubbarr_nodub") and (dub.get("nodub") or file_id in self.nodub.get(app, set()))
        report = not item.get("enabled") and not manual and not care
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        self.require_library(item)
        db.x("DELETE FROM other_files WHERE app=? AND file_id=? AND lang=?", (app, file_id, languages.primary()))
        local = settings.map_path(f["path"])
        sig = local_sig(local)
        if sig is None:
            self._set(app, file_id, status="error", detail=self._missing_file_msg(f["path"]))
            return self.refresh_item(app, f["item_id"])
        try:
            mark = {"how": self.how(app, f, item), "of": self.inputs(local, languages.primary(), self.original_language(item))}
        except OSError:       # going away this very moment: it's measured again next time
            mark = None
        ch, err = self.choose(local, dub, self.original_language(item))
        if err:
            self.require_library(item)   # gone in the meantime? then it isn't the file's fault
            self._set(app, file_id, status="error", detail=err, sig=sig, last_check=now())
            return self.refresh_item(app, f["item_id"])
        src, target = ch["source"], ch["target"]
        lname = languages.name(target)
        skip = self.not_applicable(ch["info"], target, src, self.original_language(item))
        if skip:
            self._set(app, file_id, status="na", detail=skip, source=json.dumps(src) if src else None, verdict=None,
                      sig=sig, last_check=now())
            return self.refresh_item(app, f["item_id"])
        if not src:
            self._set(app, file_id, status="missing", detail=f"No {lname} subtitle.", source=None, verdict=None,
                      sig=sig, last_check=now())
            if settings.get("auto_generate_missing") and not report and not manual:
                self.replace(app, file_id, name, f"no {lname} subtitle", manual, missing=True,
                             anime=self.is_anime(item))
            return self.refresh_item(app, f["item_id"])
        if not media.readable_name(src.get("path") or ""):
            self._set(app, file_id, status="review", detail=say("Nothing was changed: the name of the subtitle file has broken characters. Give it a plain name and check again."), source=None, verdict=None, sig=sig, last_check=now())
            return self.refresh_item(app, f["item_id"])
        anime = self.is_anime(item)
        known = self.known_already(app, f, item, local, ch) if src["kind"] != "image" else None
        if not known and not (self.check_plan(ch, anime) if src["kind"] != "image" else ch["audio"]):
            self._set(app, file_id, status="review", detail=ch["why"] or say("There is no reliable audio track to compare with."),
                      source=json.dumps(src), verdict=None, sig=sig, last_check=now())
            return self.refresh_item(app, f["item_id"])
        if src["kind"] == "image":
            self.check_picture(app, f, name, local, sig, src, ch, manual, report, anime=self.is_anime(item), mark=mark)
            return self.refresh_item(app, f["item_id"])
        try:
            sub = self.load_sub(local, src)
        except subs.Unsure as e:
            self._set(app, file_id, status="review", detail=say("Nothing was changed: {x}.", x=e), source=json.dumps(src),
                      verdict=None, sig=sig, last_check=now())
            return self.refresh_item(app, f["item_id"])
        except Exception as e:  # noqa: BLE001
            self.require_library(item)
            self._set(app, file_id, status="error", detail=f"Couldn't read the subtitle: {e}", sig=sig, last_check=now())
            return self.refresh_item(app, f["item_id"])
        duration = ch["info"]["duration"]
        self.learn_names(app, file_id, sub, src)
        v, track = known or self.quick_check(sub, ch, duration, anime, self.original_language(item))
        if v is None:
            v, track = self.run_check(local, sub, src, ch, duration, anime=anime)
            self.place = app, file_id, local, duration
            v = self.compare_languages(v, sub, target, duration)
        self.require_library(item)   # went away while measuring: the result means nothing
        v["content"] = content.notes(sub.speech_cues(), target)
        v["machine"] = self.machine_made(app, f, sub, src, target)
        v["mark"] = mark
        self.asis[target] = sub
        self.check_others(app, f, local, src, sub, v, ch, duration, anime)
        self.remember(target, sub, v)
        if v.get("firm") and target == self.original_language(item) and not track["lang"]:
            self.voice = (local, track["n"], target)
        src["audio_n"], src["audio_lang"], src["check_kw"] = track["n"], track["lang"], track["kw"]
        self.apply_verdict(app, f, item, name, local, sig, src, sub, v, duration, manual, report=report)
        if not report and src.get("kind") == "sidecar":
            self.clean_codes(app, file_id, measured=sub.sha)

    def check_picture(self, app, f, name, local, sig, src, ch, manual, report=False, anime=False, mark=None):
        """Picture subtitles (Blu-ray PGS, DVD VobSub): no words to read, but each picture's on-screen time is
        known, so the timing check (speech vs. subtitle on screen) still works. Usually disc subs are right."""
        file_id = f["file_id"]
        kind = "Blu-ray (PGS)" if "pgs" in src["codec"] else "DVD (VobSub)" if "dvd" in src["codec"] else src["codec"]
        store = {"source": json.dumps(src), "sig": sig, "last_check": now()}
        trust = settings.get("trust_disc_subs")
        unsure = "trusted" if trust else "image_only"
        trusted_msg = (f"Picture subtitles from the disc ({kind}). These come with the video and are almost always "
                       "in sync, so they count as good.")
        try:
            timings = media.picture_timings(local, src["n"])
        except media.CantRead as e:         # nothing was measured, so nothing may be said about them
            self.require_library(db.q1("SELECT path FROM items WHERE app=? AND item_id=?", (app, f["item_id"])))
            self._set(app, file_id, status="error", sig=None, last_check=now(), source=json.dumps(src), verdict=None,
                      detail=say("The picture subtitles couldn't be read from the video ({e}), so nothing is known about them. Napisync tries again with the next scan.", e=e))
            return
        if len(timings) < 10:
            self._set(app, file_id, status=unsure, verdict=None, **store,
                      detail=trusted_msg + " There were too few lines to check the timing." if trust else
                      f"Picture subtitles ({kind}) with too few lines to check.")
            return
        sub = subs.Subtitle("srt", [subs.Cue(s, e, "picture subtitle") for s, e in timings])
        audio = ch["audio"][-1]  # the main track: disc subtitles are timed to the original audio
        v = sync.check(self.clip_fn(local, audio["n"]), sub, src["lang"], audio["lang"], ch["info"]["duration"],
                       cfg(), timing_only=True)
        self.require_library(db.q1("SELECT path FROM items WHERE app=? AND item_id=?", (app, f["item_id"])))
        src.update(audio_n=audio["n"], audio_lang=audio["lang"])
        v["mark"] = mark
        store.update(verdict=json.dumps(v), source=json.dumps(src))
        if v["kind"] == "in_sync":
            self._set(app, file_id, status="in_sync", detail=f"Picture subtitles ({kind}): {v['detail']}", **store)
        elif v["kind"] in sync.FIXABLE:
            msg = (f"Picture subtitles ({kind}) are out of sync: {v['detail']} They're images, so Napisync can't "
                   "re-time them." + self.new_hint())
            auto = self.will_replace(anime) and not settings.get("dry_run") and not report
            self._set(app, file_id, status="bad", detail=msg + (" A replacement is queued." if auto else ""), **store)
            if auto:
                self.replace(app, file_id, name, "the picture subtitles are out of sync", manual, anime=anime)
        else:
            self._set(app, file_id, status=unsure, **store,
                      detail=(trusted_msg + " The quick timing check couldn't confirm it (not enough clear dialogue).")
                      if trust else f"Picture subtitles ({kind}): {v['detail']}")

    def learn_names(self, app, file_id, sub, src):
        """Names in a subtitle of your language that a person wrote (not one Subarr generated), kept per file so
        generating any episode of the show knows how its characters are spelled and capitalised."""
        if src.get("lang") != languages.primary() or src.get("kind") == "generated":
            return
        f = db.q1("SELECT status FROM files WHERE app=? AND file_id=?", (app, file_id))
        if f and f["status"] == "generated":
            return  # Subarr's own Whisper output: not a source of spellings
        try:
            names = vocab.from_subtitle(sub, limit=60)
        except Exception:  # noqa: BLE001
            return
        db.x("UPDATE files SET names=? WHERE app=? AND file_id=?", (json.dumps(names), app, file_id))

    def learn_names_backfill(self):
        """Once: learn names from subtitle files already checked (files next to the video; embedded tracks are
        learned at their next check)."""
        if settings.get("_names_v") == 1:
            return 0
        n = 0
        marks = ",".join("?" * 4)
        for f in db.q(f"SELECT app, file_id, source FROM files WHERE names IS NULL AND status IN ({marks})",
                      ("in_sync", "fixed", "replaced", "trusted")):
            src = db.jload(f["source"], {}) or {}
            path = src.get("path") if src.get("kind") == "sidecar" else None
            if not path or not os.path.isfile(path):
                continue
            try:
                self.learn_names(f["app"], f["file_id"], subs.load(path, src.get("lang")), src)
                n += 1
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.01)
        settings.set("_names_v", 1)
        return n

    def recase_generated(self):
        """Once: capitalise known names in subtitles Whisper already generated. Words and timing unchanged;
        the original can be restored."""
        if settings.get("_recase_v") == 1:
            return 0
        n = 0
        for f in db.q("SELECT * FROM files WHERE status='generated'"):
            path = (db.jload(f["source"], {}) or {}).get("written") or ""
            if not path.lower().endswith(".srt") or not os.path.isfile(path):
                continue
            try:
                n += self.recase_file(f, path)
            except Exception as e:  # noqa: BLE001
                log.warning("couldn't fix capitals in %s: %s", path, e)
        settings.set("_recase_v", 1)
        if n:
            db.log("info", f"Capitalised names in {n} generated subtitle(s)",
                   "Names the show's other subtitles spell with a capital (and \"I\") were lower case in some "
                   "subtitles Whisper wrote. Words and timing are unchanged; each original can be restored.")
        return n

    def recase_file(self, f, path):
        item = db.q1("SELECT words FROM items WHERE app=? AND item_id=?", (f["app"], f["item_id"])) or {}
        mine = vocab.parse_list(item.get("words"))
        names = vocab.case_map(mine, self.show_names(f["app"], f["item_id"]), allow_ambiguous=mine)
        sub = subs.load(path)
        changed = False
        for c in sub.cues:
            new = vocab.fix_case(c.text, names)
            if new != c.text:
                c.text, changed = new, True
        if not changed:
            return 0
        writer.save(f["app"], f["item_id"], f["file_id"], "recase", path, sub.dumps(),
                    extra={"why": "capitalised known names"})
        db.x("UPDATE files SET sig=? WHERE app=? AND file_id=?",
             (local_sig(settings.map_path(f["path"])), f["app"], f["file_id"]))
        return 1

    @staticmethod
    def show_names(app, item_id, limit=80):
        """Names found in at least two episodes' subtitles (one is enough for a short show or a movie)."""
        rows = [db.jload(r["names"], []) or [] for r in
                db.q("SELECT names FROM files WHERE app=? AND item_id=? AND names IS NOT NULL", (app, item_id))]
        counts = collections.Counter(n for names in rows for n in set(names))
        need = 2 if len(rows) >= 4 else 1
        return [n for n, c in counts.most_common() if c >= need][:limit]

    def load_sub(self, local, src):
        if src["kind"] == "sidecar":
            data = subs.read(src["path"])
            sub = subs.parse(subs.decode(data, src.get("lang")), subs.fmt_of(src["path"]))
            sub.sha = writer.sha(data)      # writing is only allowed over exactly these bytes
            return sub
        film, tracks = self.will_need
        data = media.extract_sub(local, src["n"], src["fmt"], tracks if film == local else ())
        if data is None:
            raise RuntimeError("ffmpeg couldn't extract the embedded track")
        subs.check_size(len(data))
        return subs.parse(subs.decode(data), src["fmt"])

    def clip_fn(self, local, audio_n):
        failed = 0

        def clip(start, length):
            nonlocal failed
            self.checkpoint()
            try:
                return media.audio(local, audio_n, start, length, strict=True)
            except media.CantRead:
                self.checkpoint()       # stopped by you?
                failed += 1
                if failed >= 3:         # one damaged place is no reason to give up
                    raise
                return media.NOTHING
        return clip

    def quick_check(self, sub, ch, duration, anime, original):
        """From the third language on, a subtitle is first compared with one already found in sync: no listening, so ten
        languages don't cost ten times as much. Anything but a clear yes is measured like the others. (verdict, track)"""
        target = languages.primary()
        if not self.in_sync or target == original or target in languages.wanted()[:2]:
            return None, None
        code, (ref, gap) = min(self.in_sync.items(), key=lambda x: x[0] not in self.strong)
        v = sync.compare(ref, gap, sub, target, duration, cfg())
        if v["kind"] != "in_sync":
            return None, None
        track, kw = self.check_plan(ch, anime)[0]
        return {**v, "ref": code, "detail": say("Compared with the subtitles: {name}. {detail}", name=languages.name(code), detail=v['detail'])}, {**track, "kw": kw}

    OTHER = {"in_sync": "in_sync", "offset": "out_of_sync", "drift": "out_of_sync", "cut": "out_of_sync", "mismatch": "bad"}

    def check_others(self, app, f, local, src, sub, v, ch, duration, anime):
        """The other subtitle files in this language: a player may pick any of them. Only reported."""
        lang = languages.primary()
        for path in src.get("others") or []:
            if not media.readable_name(path):
                continue
            self.checkpoint()
            w = None
            try:
                other = self.load_sub(local, {"kind": "sidecar", "path": path, "lang": lang})
                if v["kind"] == "in_sync":      # same words, one of them known to be right: no need to listen
                    w = sync.compare(sub, v["offset"] or 0.0, other, lang, duration, cfg())
                if not w or w["kind"] not in self.OTHER:
                    w, _ = self.run_check(local, other, {**src, "path": path}, ch, duration, anime=anime)
                status, detail = self.OTHER.get(w["kind"], "review"), w["detail"]
                if lang not in self.in_sync:
                    self.remember(lang, other, w)      # the main one is no good, but this one tells when the lines are said
            except (subs.Unsure, OSError) as e:
                status, detail = "review", say("Not checked: {x}.", x=e)
            db.x("INSERT OR REPLACE INTO other_files (app, file_id, lang, path, status, detail, verdict, last_check) "
                 "VALUES (?,?,?,?,?,?,?,?)", (app, f["file_id"], lang, path, status, detail, json.dumps(w) if w else None, now()))

    def compare_languages(self, v, sub, target, duration):
        """Compare with this file's subtitle in another language that was just found in sync. It decides when the audio
        couldn't; when the two say different things, nobody decides."""
        tried = []
        if not v.get("firm"):
            refused = {code for code, x in self.told.items() if x.get("refused")}         # what was heard is still true
            for code in sorted(((self.strong & self.in_sync.keys()) | refused) & self.asis.keys() & self.told.keys() - {target}):
                was = self.told[code]
                if was["kind"] in ("in_sync",) + sync.FIXABLE and sync.same_times(sub, self.asis[code]):
                    # line for line the same times: what the words say of the one is just as true of the other
                    return {**was, "firm": False, "ref": code, "strong": True, "mode": "same", "cues": v.get("cues"), "audio_windows": v["windows"],
                            "detail": say("The same times as in the subtitles: {name}, so the same result. {detail}", name=languages.name(code), detail=was["detail"])}
        for code, (ref, gap) in sorted(self.in_sync.items(), key=lambda x: x[0] not in self.strong):
            if code == target:
                continue
            other = languages.name(code)
            w = sync.compare(ref, gap, sub, target, duration, cfg(), v["windows"])
            against = sync.words_against(w, v["windows"], lambda gap: -v["accept"][0] <= gap <= v["accept"][1])
            if against:
                return {**v, "kind": "review", "firm": False, "against": code,
                        "detail": say("{detail} The subtitles in another language ({other}) say these should be moved, but the words heard speak against it at {n} of {of} spots. So those may be the ones that are off.",
                                      detail=v["detail"], other=other, n=against[0], of=against[1])}
            decided = w["kind"] in ("in_sync",) + sync.FIXABLE
            if code in self.strong and v["kind"] != "mismatch" and (w.get("part") or w["kind"] == "cut"):
                theirs, left = self.whose(code, w)
                blamed = bool(theirs) and self.blame(code, *theirs[0])
                whole = w["part"]["whole"] if w.get("part") else None
                if blamed and not left:          # all of it is the other one's doing: these are right there, too
                    if not whole or whole["kind"] == "cut":       # compared with those, they can't be judged
                        continue
                    w, decided = whole, True
                elif theirs or whole:
                    part = left[0] if left else w["part"] if whole else {"at": theirs[0][0], "detail": self.not_sure(theirs[0][0])}
                    at, detail = part["at"], part["detail"]
                    if part.get("these"):
                        detail = detail.replace("That part of one of the two subtitles may", "That part of these subtitles may")
                    return {**v, "kind": "review", "firm": False, "ref": code, "around": at,
                            "detail": say("Compared with the subtitles: {name}. {detail}", name=other, detail=detail)}
            if v["kind"] in ("review", "unclear"):
                if decided:
                    w["ref"], w["strong"] = code, code in self.strong
                    w["detail"] = say("The audio wasn't enough, so it was compared with the subtitles: {other}. {detail}", other=other, detail=w['detail'])
                    w["audio_windows"] = v["windows"]
                    return w
                tried.append(other)
            elif code in self.strong and decided and not v.get("firm") and v["kind"] != "mismatch" and \
                    not (v["kind"] == w["kind"] == "in_sync") and not sync.disagree(v, w):
                # the rhythm of speech is measured to a few tenths of a second, heard words and the starts of lines exactly
                w.update(ref=code, strong=True, audio_windows=v["windows"],
                         detail=say("Compared with the subtitles: {name}. {detail}", name=other, detail=w["detail"]))
                return w
            elif v.get("firm") and code not in self.strong:
                if w["kind"] == v["kind"] and not sync.disagree(v, w):
                    v["detail"] += say(" Agrees with the subtitles: {other}.", other=other)
                    return v
            elif sync.disagree(v, w) or (v["kind"] in sync.FIXABLE and w["kind"] == "in_sync"):
                return {**v, "kind": "review", "detail": say("Two measurements disagree. By the audio: {detail} By the subtitles ({other}): {detail2}", detail=v['detail'], other=other, detail2=w['detail'])}
            elif decided and v["kind"] != "mismatch":      # one agreement says it all, however many languages there are
                v["detail"] += say(" Agrees with the subtitles: {other}.", other=other)
                return v
        if tried:
            v["detail"] += say(" Comparing with subtitles ({tried}) gave no answer either.", tried=', '.join(tried))
        return v

    def heard_there(self, code, at):
        """How far another language's subtitle, known to be in sync on the whole, is from what is said around this moment: at two
        spots, or fewer if the sound doesn't tell."""
        out = []
        if not self.place:
            return out
        app, file_id, local, duration = self.place
        src = self.silent.get(code) or db.jload((results.rows(app, file_id).get(code) or {}).get("source"), {}) or {}
        if "audio_n" not in src:
            return out
        sub, gap = self.in_sync[code]
        c = sync.Checker(self.clip_fn(local, src["audio_n"]), sub, code, src.get("audio_lang"), duration, cfg(), **(src.get("check_kw") or {}))
        try:
            for t in (at - 15, at + 15, at - 45, at + 45):
                w = c.measure(max(0.0, min(t, duration - 30))) if c.text_ok else {"status": ""}
                if w["status"] == "ok" and len(w.get("pairs") or ()) >= 3 and w["spread"] <= .25:
                    out.append(w["offset"] - gap)
                    if len(out) == 2:
                        break
        except media.CantRead as e:
            log.warning("can't listen to %s around %d s: %s", local, at, e)
        return out

    @staticmethod
    def not_sure(at):
        return f"Around {int(at // 60)}:{int(at % 60):02d} one of the two subtitles comes from another cut, and it isn't certain which."

    def whose(self, code, w):
        """These subtitles and another language's differ in some parts. Listen there: ([(when, how far the others are off)] of those
        parts that are the others' doing, and the rest: {at, detail, these: the others are right there})."""
        places, whole = list((w.get("part") or {}).get("places") or ()), (w.get("part") or {}).get("whole") or w
        if whole["kind"] == "cut":
            duration, ends, start = (self.place or (0, 0, 0, 0))[3], [], 0.0
            for s, end in zip(whole["segments"], [*sync.cut_times(whole), duration]):
                ends.append((end - start, (start + end) / 2, s["offset"]))
                start = end
            rest = max(ends)[2]          # the longest stretch is the measure
            places += [{"at": at, "gap": x - rest, "detail": self.not_sure(at)} for _, at, x in ends if abs(x - rest) > sync.STRAY]
        theirs, left = [], []
        for p in places:
            offs = self.heard_there(code, p["at"]) if len(theirs) + len(left) < 5 else []
            off = next((x for x in offs if p["gap"] is not None and abs(x) > sync.STRAY and abs(p["gap"] + x) <= sync.STRAY), None)
            if off is not None:
                theirs.append((p["at"], off))
            else:
                left.append({**p, "these": len(offs) > 1 and all(abs(x) <= sync.STRAY for x in offs)})
        return theirs, left

    def blame(self, code, at, off):
        """The language the others were compared with has a part that is off itself. False: you rated it, so it stays as it is."""
        app, file_id, _, _ = self.place
        if code in self.silent:         # nobody asked about those: they're just no help any more
            self.told.pop(code, None)
            self.blamed[code] = self.in_sync.pop(code)
            self.strong.discard(code)
            return True
        r = results.rows(app, file_id)[code]
        if results.judged(r):
            return False
        was, time_ = self.told.get(code) or {}, f"{int(at // 60)}:{int(at % 60):02d}"
        if was.get("kind") == "cut" and r["status"] not in OK_STATES:       # they were compared as they'd be after the fix
            detail = say("Around {time} that correction would be {sec} off, so it isn't certain.", time=time_, sec=f"{off:+.2f}s")
        else:
            detail = say("Around {time} these subtitles are {sec} off, unlike in the rest of the film. That part may come from another cut.",
                         time=time_, sec=f"{off:+.2f}s")
        if was.get("kind") in sync.FIXABLE and r["status"] not in OK_STATES:          # still so: that has to be said as well
            detail = f"{was['detail']} {detail}"
        f = db.q1("SELECT f.item_id, f.label, i.title FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id WHERE f.app=? AND f.file_id=?", (app, file_id))
        if self.unsure is not None and f and not self.quiet:
            self.unsure.append((code, app, f["item_id"], file_id, f"{f['title']} {f['label'] if app == 'sonarr' else ''}".strip(), detail))
        with languages.using(code):
            self._set(app, file_id, status="review", detail=detail, verdict=json.dumps({**(db.jload(r["verdict"], {}) or {}), "kind": "review", "firm": False, "around": at, "detail": detail}))
        self.told.pop(code, None)
        self.blamed[code] = self.in_sync.pop(code)
        self.strong.discard(code)
        return True

    def run_check(self, local, sub, src, ch, duration, anime=False):
        """Check against the same-language audio first; if that can't decide, try the main audio track.
        Anime: see check_plan. The returned track carries how it was checked ("kw"), so a fix is verified the
        same way."""
        c = cfg()
        results = []
        for a, kw in self.check_plan(ch, anime):
            v = sync.check(self.clip_fn(local, a["n"]), sub, src["lang"], a["lang"], duration, c, **kw)
            if anime:
                lname = languages.name(a["lang"]) if a["lang"] else "main"
                v["detail"] += (f" (Anime: timing checked against the {lname} audio"
                                + (f", a dub, so within {kw['tolerance']:.2f}s counts as in sync" if kw.get("tolerance")
                                   else "") + ".)")
            t = {**a, "kw": kw}
            results.append((v, t))
            if v["kind"] in ("in_sync",) + sync.FIXABLE:
                return v, t
        if len(results) > 1:
            (v1, _), (v2, a2) = results[0], results[1]
            # a dub's script rarely matches the subtitles word for word: don't call it wrong on that alone.
            # The words being only partly alike ("unclear") is just as much a dub's doing as not at all.
            if v1["kind"] in ("mismatch", "unclear") and v2["kind"] != "mismatch":
                return v2, a2
        return results[0]

    def apply_verdict(self, app, f, item, name, local, sig, src, sub, v, duration, manual, force_fix=False,
                      report=False):
        file_id = f["file_id"]
        kind = v["kind"]
        dry = settings.get("dry_run") or report
        store = {"verdict": json.dumps(v), "source": json.dumps(src), "sig": sig, "last_check": now()}
        where = "subtitle next to the video" if src["kind"] == "sidecar" else "embedded subtitle"
        if kind == "in_sync":
            self._set(app, file_id, status="in_sync", detail=f"{v['detail']} ({where})", **store)
        elif kind in sync.FIXABLE and v.get("refused"):        # the same times as in another language, whose fix has just been refused
            self._set(app, file_id, status="out_of_sync", detail=f"{v['detail']} " + say("The correction of those subtitles didn't check out, so nothing was changed here, either."), **store)
        elif kind in sync.FIXABLE:
            automatic = settings.get("auto_fix") and not self.left_alone()
            deep = whole.trusted(v)
            may = bool(settings.get("autopilot") and not self.left_alone() and dense.sure(v)) if deep else automatic and sync.auto_ok(v)
            if manual and self.sure_only and not dense.sure(v):      # one of many: only what's beyond doubt
                self._set(app, file_id, status="out_of_sync", detail=f"{v['detail']} " + say("Left out when many are fixed at once: look at this one yourself, then press “Fix”."), **store)
                return self.refresh_item(app, f["item_id"])
            history.unplan(app, file_id, languages.primary(), unless=sub.sha or sig)
            if manual and settings.get("dry_run"):      # Fix: worked out and confirmed, but only put on the list
                self._set(app, file_id, status="out_of_sync", **store)
                self.fix(app, f, item, name, local, src, sub, v, duration, manual, sig)
            elif dry or not (may or manual or force_fix):
                why = (say("The correction is ready: press “Fix” to save it.") if deep and not dry else
                       say("Not certain enough to be fixed automatically, but you can press “Fix”.") if automatic and
                       not may and not dry else"Not monitored, so nothing was changed: press Fix to re-time it." if report else
                       "Dry run: would re-time it." if dry and (may or manual) else
                       say("Dry run: nothing was changed.") if dry else "Re-time it with the Fix button.")
                self._set(app, file_id, status="out_of_sync", detail=f"{v['detail']} {why}", **store)
            else:
                self._set(app, file_id, **store)
                self.fix(app, f, item, name, local, src, sub, v, duration, manual, sig)
        elif kind == "mismatch" or (kind == "unclear" and features.GENERATE):
            anime = self.is_anime(item)
            auto = self.will_replace(anime)
            msg = v["detail"] + (" Not monitored, so nothing was changed." + self.new_hint() if report else
                                 " Dry run: would replace it." if dry else
                                 " A replacement is queued." if auto and not manual else
                                 self.new_hint())
            self._set(app, file_id, status="bad", detail=msg, **store)
            if auto and not manual and not dry:
                self.replace(app, file_id, name, "the subtitle can't be fixed", manual, anime=anime)
        else:
            self._set(app, file_id, status="review", detail=v["detail"], **store)
            if not report:  # a library-wide Check All shouldn't flood Activity and notifications
                args = (languages.primary(), app, f["item_id"], file_id, name, v["detail"])
                if self.unsure is None:
                    self.ask_you(*args)
                else:
                    self.unsure.append(args)
        self.refresh_item(app, f["item_id"])

    @staticmethod
    def in_lang(name, lang=None):
        """A title with the language an entry is about: "Harbour S01E02 (PL)". Just the title when only one is checked."""
        return f"{name} ({languages.file_code(lang or languages.primary()).upper()})" if len(languages.wanted()) > 1 else name

    def ask_you(self, lang, app, item_id, file_id, name, detail):
        """A result only you can decide about."""
        if settings.get("clips_auto"):
            self.enqueue("clips_later", app, file_id)
        name = self.in_lang(name, lang)
        db.log("review", f"Needs review: {name}", detail, app, item_id, file_id)
        notify.send("review", f"Needs review: {name}", detail)

    # ------------------------------------------------------------- fixing
    STALE = say("The file changed while it was being measured, so nothing was saved. Check it again.")

    def fix(self, app, f, item, name, local, src, sub, v, duration, manual, sig=None):
        """Work out the corrected subtitle, confirm it, then write it (dry run: put it on the list instead)."""
        file_id = f["file_id"]
        lang = languages.primary()
        deep = whole.trusted(v)
        new = dense.apply(sub, v) if deep else sync.apply_fix(sub, v)
        # worked out from every other line and tried on the rest, all over the film: a few more clips couldn't add anything
        vv = {"kind": "in_sync", "offset": 0.0, "windows": [], "mode": v.get("mode"), "cues": v.get("cues"), "detail": say("Tried on lines all over the film.")} if deep else \
            self.twin_heard(app, file_id, local, v, duration) or \
            sync.verify(self.clip_fn(local, src["audio_n"]), new, src["lang"], src.get("audio_lang"), duration, cfg(),
                        before=sub, make=self.by_lines(v, src["lang"], duration), **(src.get("check_kw") or {}))
        if vv["kind"] == "in_sync":
            self.confirmed.add(lang)
        else:
            self.in_sync.pop(lang, None)        # so it doesn't tell when the lines of the others should be, either
            self.strong.discard(lang)
            msg = f"{v['detail']} Re-timing didn't check out ({vv['detail']}) " + say("Nothing was changed. Listen to these subtitles: a small difference may not bother you.")
            v["refused"] = True         # not again by itself or together with others; the words may be fine, so nothing is replaced
            history.unplan(app, file_id, lang)
            self._set(app, file_id, status="out_of_sync", detail=msg, verdict=json.dumps(v))
            db.log("failed", f"Couldn't re-time {self.in_lang(name)}", msg, app, f["item_id"], file_id)
            notify.send("failed", f"Couldn't re-time {self.in_lang(name)}", msg)
            return
        done = self.write_fixed(app, f, item, name, local, src, sub, new, sig, v["detail"], "realign" if (v.get("deep") or {}).get("each") else "retime", v["kind"])
        if not done:
            return
        path, cid = done
        awaiting.drop(app, file_id, lang, "search")        # good ones now: Bazarr mustn't bring others
        self.resign(app, file_id, (results.file(app, file_id) or {}).get("sig"), local)
        extra = self.strip_if_bad(app, f, local, src, bad=True)
        msg = f"{v['detail']} Re-timed and confirmed: {vv['detail']}{extra}"
        # what was heard after the fix: as good as a new measurement for as long as the file stays as it was written
        v["confirmed"] = {k: vv.get(k) for k in ("offset", "windows", "mode", "cues")} | {
            "detail": say("In sync since Napisync's fix, which was tried on lines all over the film.") if deep else say("In sync since Napisync's fix, confirmed at {n} other spots.", n=sum(w["status"] == "ok" for w in vv["windows"]))}
        if v.get("mark"):
            v["mark"] = {**v["mark"], "of": self.inputs(local, lang, self.original_language(item))}
        self._set(app, file_id, status="fixed", detail=msg, sig=local_sig(local), verdict=json.dumps(v),
                  source=json.dumps({**src, "written": path, "change": cid}))
        db.log("fixed", f"Re-timed {self.in_lang(name)}", msg, app, f["item_id"], file_id)
        notify.send("fixed", f"Re-timed {self.in_lang(name)}", msg)
        self.media_changed(app, f)

    def twin_heard(self, app, file_id, local, v, duration):
        """The same times as in another language, but only this one is being corrected: comparing the two would always agree, whatever the
        correction. So the sound is asked about the other one, corrected the same way. What it said if that was no, else None."""
        twin = v.get("ref") if v.get("mode") == "same" else None
        if not twin or twin in self.confirmed:
            return None
        src, sub = self.silent.get(twin) or db.jload(results.rows(app, file_id)[twin]["source"], {}), self.asis[twin]
        vv = sync.verify(self.clip_fn(local, src["audio_n"]), sync.apply_fix(sub, v), twin, src.get("audio_lang"), duration, cfg(),
                         before=sub, **(src.get("check_kw") or {}))
        return vv if vv["kind"] != "in_sync" else None

    def by_lines(self, v, lang, duration):
        """How to confirm a fix that comes from comparing languages: the audio couldn't decide, so it can't confirm either."""
        if not v.get("ref"):
            return None
        ref, gap = self.in_sync.get(v["ref"]) or self.blamed[v["ref"]]
        return lambda s: sync.LineChecker(ref, gap, s, lang, duration, cfg())

    def write_fixed(self, app, f, item, name, local, src, sub, new, sig, detail, kind, why, args=None):
        """Write a corrected subtitle; in dry run put it on the list instead. (path, change id), or None with the result
        saying why nothing was written."""
        file_id, lang = f["file_id"], languages.primary()
        if src["kind"] == "sidecar":
            path, was = src["path"], None
        else:       # the track in the video stays as it is; the corrected copy gets a name that says so
            path, was = writer.fixed_path(local, src["lang"], src["fmt"]), sub.dumps()
        if sig and local_sig(local) != sig:
            self._set(app, file_id, status="unchecked", detail=self.STALE)
            return None
        try:
            writer.same_text(was if was is not None else subs.read(path), new.dumps(), path, src["lang"])
        except writer.TextLost as e:
            self._set(app, file_id, status="review", detail=f"{detail} {e}")
            db.log("review", say("Not saved: {name}", name=self.in_lang(name)), str(e), app, f["item_id"], file_id)
            return None
        if settings.get("dry_run"):
            history.plan(app, file_id, lang, path, detail, sub.sha or sig,
                         history.preview(sub.dumps(), new.dumps(), path, src["lang"]), args)
            self._set(app, file_id, status="out_of_sync", detail=say("{detail} The fix is ready and confirmed. Dry run: nothing was saved, it waits in History on the “To apply” list.", detail=detail))
            return None
        if not writer.writable(path):
            self._set(app, file_id, status="out_of_sync",
                      detail=f"{detail} Napisync can't write next to the video (media mounted read-only?).")
            return None
        try:
            cid = writer.save(app, f["item_id"], file_id, kind, path, new.dumps(),
                              extra={"verdict": why, "detail": detail, "lang": src["lang"],
                                     # set by hand: kept with what was measured, for app/calibration.py
                                     **({"args": args, "measured": db.jload(results.rows(app, file_id)[lang]["verdict"], None)} if args else {})},
                              expect={path: sub.sha}, was=was, lang=lang, batch=self.batch)
        except settings.DryRun as e:   # switched on while this check was running
            self._set(app, file_id, status="out_of_sync", detail=f"{detail} {e}")
            return None
        except writer.Changed:
            self._set(app, file_id, status="unchecked", detail=self.STALE)
            return None
        except (OSError, RuntimeError) as e:      # disk full, no permission, a symbolic link, or the NAS went away
            self.require_library(item)
            msg = say("Couldn't save the fix ({getattr}). The previous subtitles stayed in place.", getattr=getattr(e, 'strerror', None) or e)
            self._set(app, file_id, status="out_of_sync", detail=f"{detail} {msg}")
            db.log("failed", say("Not saved: {name}", name=self.in_lang(name)), msg, app, f["item_id"], file_id)
            return None
        if settings.get("_media_writable") is not True:
            settings.set("_media_writable", True)
        results.order_failed(app, file_id, lang)        # an order that came to nothing before was about the file as it was then
        return path, cid

    # ------------------------------------------------------------- judged by you: clips, a shift by hand
    def job_clips_later(self, app, file_id):
        self.job_clips(app, file_id)

    def clips_wanted(self, app, file_id):
        """Are clips of this file being made, or waiting their turn?"""
        with self.pending_lock:
            jobs = [j for lane in self.lanes.values() for _, j in lane]
        return any(j and j[0] in ("clips", "clips_later") and j[1:3] == (app, file_id) for j in (*jobs, self.current))

    def job_clips(self, app, file_id, change_id=None):
        """A few short clips of the film and the subtitle lines around them, for the page where you judge by ear."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        self.require_library(item)
        f = self.seek(app, f, "clips")
        if not f:
            return
        local, original = settings.map_path(f["path"]), self.original_language(item)
        try:
            st = os.stat(local)
        except OSError:
            db.log("error", say("Clips not made"), self._missing_file_msg(f["path"]), app, f["item_id"], file_id)
            return
        stamp, old = f"{st.st_size}:{int(st.st_mtime)}", clips.meta(app, file_id)
        if old and old["stamp"] != stamp:
            old = None
        self.at(app, f, "clips")
        found, track, duration, around = {}, None, 0, []
        for code, r in results.rows(app, file_id).items():
            self.checkpoint()
            around += [x for x in [(db.jload(r["verdict"], {}) or {}).get("around")] if x is not None]
            with languages.using(code):
                ch, err = self.choose(local, self.dub_info(app, f), original)
            if err:
                db.log("error", say("Clips not made"), err, app, f["item_id"], file_id)
                return
            duration = ch["info"]["duration"]
            track = track or next(iter(ch["audio"]), None) or ch["info"]["audio"][0]
            src = ch["source"]
            if not src or src["kind"] == "image":
                continue
            try:
                found[code] = (r["status"], src, self.load_sub(local, src))
            except (subs.Unsure, OSError, RuntimeError) as e:
                log.warning("clips of %s: no %s lines: %s", local, code, e)
        if not found:
            db.log("info", say("Clips not made"), say("There are no subtitles that could be shown."), app, f["item_id"], file_id)
            return
        os.makedirs(clips.folder(app, file_id), exist_ok=True)
        def shown(times):          # the place the page speaks of has to be among them
            return all(any(t + 1 < x < t + clips.LENGTH - 1 for t in times) for x in around)
        if old and old.get("audio_n") == track["n"] and (old.get("around") == around or shown(old["times"])):
            times, made, speech = old["times"], old["made"], old.get("speech") or []
        else:
            good = next((x for s, _, x in found.values() if s in OK_STATES), None) or next(iter(found.values()))[2]
            times, made, speech = clips.moments(good.speech_cues(), duration), now(), []
            for x in around:
                if not shown(times):
                    t = max(0.0, min(x - clips.LENGTH / 2, duration - clips.LENGTH))
                    times = sorted([*(y for y in times if y != min(times, key=lambda y: abs(y - t))), t])
            for n, t in enumerate(times):
                self.checkpoint()
                self.on_spot(n + 1, len(times))
                clips.cut(local, track["n"], t, clips.path(app, file_id, n))
                speech.append(self.heard(local, track["n"], t))
        m = {"stamp": stamp, "sig": local_sig(local), "audio_n": track["n"], "times": times, "around": around, "speech": speech, "made": made, "length": clips.LENGTH, "changes": (old or {}).get("changes") or {},
             "subs": {code: {"sha": sub.sha or stamp, "cues": clips.lines(sub, times)} for code, (_, _, sub) in found.items()}}
        if change_id:
            both = self.both_versions(change_id, local)
            if both:
                m["changes"][str(change_id)] = [clips.lines(x, times) for x in both]
        clips.save(app, file_id, m)
        clips.prune(keep=clips.folder(app, file_id))

    def heard(self, local, audio_n, t):
        """Where somebody talks in a clip, in seconds from the start of the film; [] if it can't be told."""
        try:
            return [[round(t + a, 2), round(t + b, 2)] for a, b in asr.backend.vad(self.clip_fn(local, audio_n)(t, clips.LENGTH))]
        except Exception as e:  # noqa: BLE001
            log.warning("no speech track for the clips of %s: %s", local, e)
            return []

    def both_versions(self, change_id, local):
        """(the subtitle before a change, after it), or None."""
        ch = db.q1("SELECT * FROM changes WHERE id=?", (change_id,)) or {}
        extra = db.jload(ch.get("extra"), {}) or {}
        copy = next((c for p, c, *_ in extra.get("files") or [] if p == ch["path"]), None)
        lang = ch.get("lang") or extra.get("lang")
        try:
            after = subs.load(ch["path"], lang)
            if copy:
                return subs.parse(subs.decode(subs.read(copy), lang), subs.fmt_of(ch["path"])), after
            src = db.jload((results.rows(ch["app"], ch["file_id"]).get(lang) or {}).get("source"), {}) or {}
            return (self.load_sub(local, src), after) if src.get("kind") == "embedded" else None
        except (OSError, RuntimeError, subs.Unsure) as e:
            log.warning("clips of change %s: %s", change_id, e)
            return None

    def job_adjust(self, app, file_id, lang, t0, a, t1, b, sha=None, batch=None):
        """Your own correction: `a` seconds at t0, `b` seconds at t1, evenly in between and beyond."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        self.require_library(item)
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        local = settings.map_path(f["path"])
        with languages.using(lang):
            sig = local_sig(local)
            ch, err = self.choose(local, self.dub_info(app, f), self.original_language(item))
            src = (ch or {}).get("source")
            if err or not src or src["kind"] == "image":
                self._set(app, file_id, status="error", detail=err or say("There are no subtitles that could be shifted."))
                return self.refresh_item(app, f["item_id"])
            try:
                sub = self.load_sub(local, src)
                st = os.stat(local)
            except (subs.Unsure, OSError) as e:
                self._set(app, file_id, status="review", detail=say("Nothing was changed: {x}.", x=e))
                return self.refresh_item(app, f["item_id"])
            if sha and sha != (sub.sha or f"{st.st_size}:{int(st.st_mtime)}"):
                self._set(app, file_id, status="unchecked", detail=say("The subtitles have changed since they were rated, so nothing was saved. Check them again."))
                return self.refresh_item(app, f["item_id"])
            slope = (b - a) / (t1 - t0) if t1 > t0 else 0.0

            def fn(s, e):
                move = a + slope * (s - t0)
                return s + move, e + move

            def sec(x):
                return f"{x:+.1f} s".replace("-", "−")
            detail = say("Shifted by hand: ") + (sec(a) + "." if abs(a - b) < .05 else say("{sec} at the start and {sec2} at the end.", sec=sec(a), sec2=sec(b)))
            new = sub.copy().retime(fn)
            self.batch = batch
            try:
                done = self.write_fixed(app, f, item, name, local, src, sub, new, sig, detail, "manual", "manual",
                                        args=[t0, a, t1, b, sha])
            finally:
                self.batch = None
            if done:
                results.resign(app, file_id, (results.file(app, file_id) or {}).get("sig"), local_sig(local))
                self._set(app, file_id, status="fixed", detail=detail, sig=local_sig(local), verdict=None, last_check=now(),
                          source=json.dumps({**src, "written": done[0], "change": done[1]}))
                db.log("fixed", say("Shifted: {name}", name=self.in_lang(name)), detail, app, f["item_id"], file_id)
                self.media_changed(app, f)
            self.refresh_item(app, f["item_id"])

    def job_set_aside(self, app, file_id, lang, other_id=None):
        """Take one of several files in the same language away from the film (undo: History). None: the one in use."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        self.require_library(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])))
        local = settings.map_path(f["path"])
        if other_id:
            path = (db.q1("SELECT path FROM other_files WHERE id=? AND app=? AND file_id=? AND lang=?", (other_id, app, file_id, lang)) or {}).get("path")
        else:
            src = db.jload((results.rows(app, file_id).get(lang) or {}).get("source"), {}) or {}
            path = src.get("path") if src.get("kind") == "sidecar" else None
        there = [s["path"] for s in media.sidecars(local) if s["lang"] in (lang, "")]
        if path not in there or len(there) < 2:
            db.log("error", say("The file wasn't put aside"), say("It's the only file in this language, or it's gone."), app, f["item_id"], file_id)
            return
        writer.remove_sidecar(app, f["item_id"], file_id, path, say("Put aside at your request."), lang=lang)
        db.log("info", say("Subtitle file put aside"), os.path.basename(path), app, f["item_id"], file_id)
        self.media_changed(app, f)
        self.enqueue("check_now", app, file_id)

    # ------------------------------------------------------------- guarded subtitles: has another program changed them?
    @staticmethod
    def as_seen(path):
        """A file's size and time, to notice a change without reading it."""
        try:
            st = os.stat(path)
            return f"{st.st_size}:{st.st_mtime_ns}"
        except FileNotFoundError:
            return guarded.GONE

    def watch_all(self, away=()):
        """Every guarded file, monitored or not. Only sizes and times are looked at, unless something has changed."""
        for app, file_id in guarded.files():
            self.checkpoint()
            f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
            item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) if f else None
            if not item or library.root_of(item["path"]) in away:
                continue
            try:
                library.require(item)
                self.watch(app, f)
            except library.LibraryOffline:
                continue

    def watch(self, app, f):
        for g in guarded.rows(app, f["file_id"]):
            try:
                self.look_at_guarded(app, f, g)
            except (OSError, RuntimeError, subs.Unsure) as e:       # the next scan looks again
                log.warning("couldn't look at the guarded %s: %s", g["path"], e)

    def look_at_guarded(self, app, f, g):
        """One of them. What Napisync itself did on your order isn't a swap: new times for the same words are guarded from now on, other
        words end it. Nothing is brought back here."""
        local, lang = settings.map_path(f["path"]), g["lang"]
        try:
            film = os.stat(local).st_size
        except FileNotFoundError:
            return
        if film != g["film"]:
            guarded.forget(app, [f["file_id"]], lang)
            db.log("info", say("Not guarded any more: {name}", name=self.in_lang(self.name_of(app, f), lang)), say("There is another video now, so the good version of its subtitles means nothing any more."), app, f["item_id"], f["file_id"])
            return
        path, seen = g["path"], self.as_seen(g["path"])
        if seen == guarded.GONE:            # renamed together with the video?
            for p in self.subtitle_files(local, lang):
                if writer.sha(subs.read(p)) == g["sha"]:
                    return guarded.note(g, path=p, seen=self.as_seen(p), swapped=None, other=None)
        if seen == g["seen"]:
            return
        data = None if seen == guarded.GONE else subs.read(path)
        checksum = writer.sha(data)
        if checksum == g["sha"]:
            return guarded.note(g, seen=seen, swapped=None, other=None)
        own = self.made_by_us(app, f["file_id"], path, checksum)
        good = guarded.copy_of(g)
        if own in ("bazarr", "translate", "remove_sidecar", "generate"):
            guarded.forget(app, [f["file_id"]], lang)
        elif (same := bool(data and good) and self.same_subtitles(data, good, path, lang)) or (own and not g["swapped"]):
            guarded.keep(app, f["file_id"], lang, path, data, film, seen, self.known(app, f["file_id"], lang, local) or (db.jload(g["result"], None) if same else None), bool(g["rated"]))
        elif checksum != g["other"] or not g["swapped"]:
            guarded.note(g, seen=seen, swapped=g["swapped"] or now(), other=checksum)
            if own:
                return
            name = self.in_lang(self.name_of(app, f), lang)
            what = say("Another program has changed these subtitles, although you had marked them as good. Napisync has a copy of the good version: “Bring back the good ones” on the page of the title. Often it's Bazarr, which upgrades subtitles and shifts them by itself.") if data else \
                say("Another program has deleted these subtitles, although you had marked them as good. Napisync has a copy: “Bring back the good ones” on the page of the title.")
            what += offers.ALIKE[offers.alike(good, path, data, path, lang)]
            db.log("review", say("Good subtitles were swapped: {name}", name=name), what, app, f["item_id"], f["file_id"])
            notify.send("review", say("Good subtitles were swapped: {name}", name=name), what)
        else:
            guarded.note(g, seen=seen)
        db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (now(), app, f["file_id"]))

    @staticmethod
    def name_of(app, f):
        i = db.q1("SELECT title FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        return f"{i.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()

    @staticmethod
    def made_by_us(app, file_id, path, checksum):
        """The kind of the last change by Napisync, if that is what lies there now, else None."""
        for c in db.q("SELECT kind, extra FROM changes WHERE app=? AND file_id=? AND status!='pending' ORDER BY id DESC", (app, file_id)):
            for p, _, _, after in (db.jload(c["extra"], {}) or {}).get("files") or []:
                if p == path:
                    return c["kind"] if after == checksum else None
        return None

    @staticmethod
    def same_subtitles(a, b, path, lang):
        """The same lines at the same times, only stored in another way (letters, line ends)?"""
        try:
            x, y = ([(round(c.start, 2), round(c.end, 2), " ".join(c.plain.split())) for c in subs.parse(subs.decode(d, lang), subs.fmt_of(path)).cues] for d in (a, b))
        except (subs.Unsure, ValueError, KeyError, IndexError):
            return False
        return bool(x) and x == y

    @staticmethod
    def known(app, file_id, lang, local):
        """The result of these very subtitles, to be put back together with them. None if it's about others."""
        r = results.rows(app, file_id).get(lang) or {}
        return {k: r[k] for k in ("status", "detail", "verdict", "source")} if r.get("sig") and r["sig"] == local_sig(local) else None

    def job_guard(self, app, file_id, lang, rated=False):
        """These subtitles are good: keep a copy and watch over them. What is there now counts, also after a swap."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        r = results.rows(app, file_id).get(lang) if f else None
        if not r:
            return
        self.require_library(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])))
        local, src, was = settings.map_path(f["path"]), db.jload(r["source"], {}) or {}, guarded.get(app, file_id, lang)
        path = was["path"] if was else src.get("written") or (src.get("path") if src.get("kind") == "sidecar" else None)
        with languages.using(lang):
            if not path or not os.path.isfile(path):
                if not rated:
                    self.not_done(app, file_id, say("Only subtitles in a file next to the video can be guarded."))
                return
            if rated and r["sig"] != local_sig(local):         # not the ones you listened to
                return
            seen = self.as_seen(path)
            guarded.keep(app, file_id, lang, path, subs.read(path), os.stat(local).st_size, seen, self.known(app, file_id, lang, local), rated and not (was and not was["rated"]))
        db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (now(), app, file_id))

    def job_guard_restore(self, app, file_id, lang):
        """You clicked: the good version comes back. What is there now goes to the backup, and it can be undone."""
        f, g = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id)), guarded.get(app, file_id, lang)
        if not f or not g:
            return
        settings.guard_dry_run(say("bringing back the original"))
        self.require_library(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])))
        self.watch(app, f)
        g, local = guarded.get(app, file_id, lang), settings.map_path(f["path"])
        with languages.using(lang):
            if not g or not g["swapped"]:
                return self.not_done(app, file_id, say("The good version is there already, or these subtitles aren't guarded any more."))
            data = guarded.copy_of(g)
            if data is None:
                return self.not_done(app, file_id, say("The copy of the good version is gone or damaged, so nothing was changed. The backups in History may still have it."))
            sig = local_sig(local)
            try:
                cid = writer.put_back(app, f["item_id"], file_id, g["path"], data, lang, g["other"], say("Another program had changed these guarded subtitles."))
            except (writer.Changed, OSError, RuntimeError) as e:
                return self.not_done(app, file_id, self.STALE if isinstance(e, writer.Changed) else (e.strerror or str(e)) if isinstance(e, OSError) else str(e))
            self.resign(app, file_id, sig, local)
            guarded.note(g, seen=self.as_seen(g["path"]), swapped=None, other=None)
            was, new = db.jload(g["result"], None), local_sig(local)
            if was:             # the film is the same and so is every byte of the subtitles: no need to listen again
                v, src = db.jload(was["verdict"], None), db.jload(was["source"], {}) or {}
                if v and v.get("mark"):
                    v["mark"] = {**v["mark"], "of": self.inputs(local, lang, self.original_language(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"]))))}
                self._set(app, file_id, status=was["status"], detail=was["detail"], verdict=json.dumps(v) if v else was["verdict"], source=json.dumps({**src, "written": g["path"], "change": cid}), sig=new)
            else:
                self._set(app, file_id, status="unchecked", detail=say("The file was brought back and waits to be checked."), verdict="{}", sig=new)
                self.enqueue("check_now", app, file_id)
            results.order_failed(app, file_id, lang)
        db.log("fixed", say("Good subtitles brought back: {name}", name=self.in_lang(self.name_of(app, f), lang)), say("What the other program had put there is in the backup. You can undo this in History."), app, f["item_id"], file_id)
        self.media_changed(app, f)
        self.refresh_item(app, f["item_id"])

    # ------------------------------------------------------------- replacing: Bazarr first, then Whisper
    @staticmethod
    def new_hint():
        """What you can do about a subtitle that re-timing can't save."""
        return " Use Generate to make a new one." if features.GENERATE else say(" Choose other subtitles in Bazarr.")

    @staticmethod
    def bazarr_on():
        return bazarr.Bazarr().configured and bool(settings.get("bazarr_replace"))

    @staticmethod
    def auto_generates(anime=False):
        """Whisper may generate on its own. Not for anime unless allowed: a translation made by Whisper from
        Japanese is rough, so for anime only Bazarr is asked automatically and Generate is up to you."""
        return features.GENERATE and (not anime or bool(settings.get("anime_auto_generate")))

    only = None

    def left_alone(self):
        """You had one language fixed: the others are measured, to compare it with them, but nothing is done about them on its own."""
        return self.only not in (None, languages.primary())

    def will_replace(self, anime=False):
        return not self.left_alone() and ((bool(settings.get("auto_generate_bad")) and self.auto_generates(anime)) or self.bazarr_on())

    def replace(self, app, file_id, name, why, manual=False, missing=False, model=None, anime=None):
        """A file needs a new subtitle: ask Bazarr for a better one if it's set up, otherwise generate."""
        if (settings.get("dry_run") or self.left_alone()) and not manual:
            return
        if anime is None:
            f = db.q1("SELECT item_id FROM files WHERE app=? AND file_id=?", (app, file_id)) or {}
            anime = self.is_anime(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f.get("item_id"))))
        gen_after = features.GENERATE and bool(manual or (settings.get("auto_generate_missing" if missing else "auto_generate_bad")
                                    and self.auto_generates(anime)))
        if self.bazarr_on():
            self._set(app, file_id, status="bazarr_queued", detail=f"Asking Bazarr for a better subtitle ({why}).")
            if manual:
                self.enqueue("bazarr_now", app, file_id, gen_after, model)
            else:
                self.enqueue("bazarr", app, file_id, gen_after)
        elif gen_after:
            self.queue_generation(app, file_id, name, why, manual, model)

    @staticmethod
    def bazarr_downloads_today():
        midnight = settings.local_now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        return (db.q1("SELECT COUNT(*) n FROM bazarr_tried WHERE ts>=? AND what!=?", (midnight, Engine.NOTHING)) or {}).get("n", 0)

    def put_off(self, app, file_id, human, why, after, counts=False, away=None):
        """Bazarr can't be asked now: the order waits. False: it has waited often enough."""
        code = languages.primary()
        if not awaiting.put_off(app, file_id, code, "human" if human else "search", why, after, counts, away):
            return False
        if not human:
            self.as_it_was(app, file_id, code, why=why)
        return True

    @staticmethod
    def item_of(app, file_id):
        return (db.q1("SELECT item_id FROM files WHERE app=? AND file_id=?", (app, file_id)) or {}).get("item_id")

    def job_bazarr_now(self, app, file_id, gen_after, model=None):
        self.job_bazarr(app, file_id, gen_after, manual=True, model=model)

    def job_bazarr(self, app, file_id, gen_after, manual=False, model=None):
        """Every language that waits for Bazarr, one after another."""
        for code, r in results.rows(app, file_id).items():
            if r["status"] in ("bazarr_queued", "bazarr_wait"):
                order = awaiting.find(app, file_id, code, "search")
                if order and order["after"] > now():        # asked for once more by a check, say
                    self.as_it_was(app, file_id, code, r)
                    continue
                if not awaiting.begin(app, file_id, code, "search"):        # an error every time: not for ever
                    self.as_it_was(app, file_id, code, r)
                    awaiting.drop(app, file_id, code, "search")
                    continue
                with languages.using(code):
                    if not self.ask_bazarr(app, file_id, gen_after, manual, model):
                        awaiting.drop(app, file_id, code, "search")

    def job_human_now(self, app, file_id, lang):
        """Replace a machine translation with what a person wrote, if Bazarr has it and it fits. Otherwise all stays. The order is
        struck off only when it has been answered: whatever goes wrong here, it's taken up again."""
        with languages.using(lang):
            if not awaiting.begin(app, file_id, lang, "human"):
                awaiting.drop(app, file_id, lang)
                return self.not_done(app, file_id, say("Looking for a human translation was cut off again and again, so Napisync gives up. The present subtitles stay."))
            if not self.ask_bazarr(app, file_id, False, manual=True, human=True):
                awaiting.drop(app, file_id, lang)

    job_human = job_human_now

    def ask_bazarr(self, app, file_id, gen_after, manual=False, model=None, human=False):
        """Try Bazarr's other subtitles for this file, checking each one, until one is in sync (or fixable).

        A bad subtitle Bazarr downloaded is blacklisted in Bazarr: Bazarr deletes it, never picks it again, and
        searches for another one on its own, which is checked next. Otherwise Subarr asks for Bazarr's list of
        candidates and downloads the best-scoring one it hasn't tried. The first bad subtitle is kept for Restore.
        True: no answer yet, the order waits for another day (put_off)."""
        f = results.file(app, file_id)
        if not f or (not human and f["status"] not in ("bazarr_queued", "bazarr_wait")):
            return
        settings.guard_dry_run(say("replacing subtitles through Bazarr"))
        cap = int(settings.get("bazarr_daily_limit") or 20)
        used_up = f"Bazarr's daily limit ({cap} download{'s' if cap != 1 else ''}) is used up. Napisync tries again tomorrow."
        if self.bazarr_downloads_today() >= cap:         # before the film is touched: the disks may be asleep
            return self.put_off(app, file_id, human, used_up, 0)
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        if not item.get("enabled") and not manual:
            self._set(app, file_id, status="bad", detail="Not monitored any more: Bazarr wasn't asked.")
            return self.refresh_item(app, f["item_id"])
        b, silent = bazarr.Bazarr(), say("Bazarr doesn't answer. Napisync tries again in an hour.")
        if not gen_after and b.configured and not b.answers():
            return self.put_off(app, file_id, human, silent, now() + awaiting.HOUR)
        self.require_library(item)
        media_id = self.bazarr_id(app, f)
        local = settings.map_path(f["path"])
        target = languages.primary()
        sig = local_sig(local)
        if self.still_waiting(app, file_id):
            if human:
                return self.not_done(app, file_id, self.AT_IT)
            self._set(app, file_id, status="review", detail=self.AT_IT)
            return self.refresh_item(app, f["item_id"])
        code2 = languages.file_code(target)
        max_tries = int(settings.get("bazarr_candidates") or 3)
        tried = {r["key"] for r in db.q("SELECT key FROM bazarr_tried WHERE app=? AND file_id=? AND what!=?", (app, file_id, self.NOT_BROUGHT))}
        notes, original, current, attempts = [], None, None, 0
        swap = None         # copies of this language's files, made before Bazarr is asked for anything

        def mine():
            return self.subtitle_files(local, target)

        def log_try(key, what):
            db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (?,?,?,?,?)",
                 (now(), app, file_id, key, what))

        waits = refused = False

        def later(why, after=0, counts=False, away=None):
            """Everything as it was, and the order waits (waits), unless Bazarr is still at it. False, with nothing done: it has waited
            often enough."""
            nonlocal waits
            if not self.put_off(app, file_id, human, why, after, counts, away):
                return False
            if swap and not self.let_go(b, swap, mine):
                self._set(app, file_id, status="review", detail=self.AT_IT)
            else:
                waits = True
                results.resign(app, file_id, sig, local_sig(local))
            self.refresh_item(app, f["item_id"])
            return True

        def someone_rests():
            """Nothing was found, but some providers can't be asked at the moment. Bazarr leaves them out without a word. One that has
            brought something this week will be back; one that hasn't may never be, so that is tried only so many times."""
            away = b.resting()
            alive = {r["key"].split(":")[0] for r in db.q("SELECT key FROM bazarr_tried WHERE what='download' AND ts>?", (now() - 7 * 86400,))}
            return bool(away) and later(say("Bazarr can't ask some subtitle providers at the moment ({names}). Napisync tries again tomorrow.", names=", ".join(away)),
                                        awaiting.tomorrow(), not alive & set(away), away)

        def give_up(reason):
            # leave things as they were (the original bad subtitle back in place), then generate if allowed
            if swap and not self.let_go(b, swap, mine):
                self._set(app, file_id, status="review", detail=self.AT_IT)
                return self.refresh_item(app, f["item_id"])
            if human:
                results.resign(app, file_id, sig, local_sig(local))
                self.not_done(app, file_id, say("Bazarr has no human translation that fits ({reason}). The present subtitles stay.", reason=reason) +
                              (f" Tried: {'; '.join(notes)}." if notes else ""))
                return self.refresh_item(app, f["item_id"])
            msg = f"Bazarr had nothing better ({reason})." + (f" Tried: {'; '.join(notes)}." if notes else "")
            db.log("info", f"Bazarr: nothing in sync for {self.in_lang(name)}", msg, app, f["item_id"], file_id)
            if gen_after:
                self._set(app, file_id, status="bad", detail=msg + " Generating one instead.")
                self.queue_generation(app, file_id, name, "Bazarr had no subtitle in sync", manual, model)
            else:       # what was measured is still true: subtitles that are only off can still be fixed
                if not (swap and swap.another()):       # the old file is back: a new date on it is no reason to measure it again with every scan
                    self.resign(app, file_id, sig, local)
                log_try(target, self.NOTHING)
                was = self.before_order(f, msg) if (db.jload(f["source"], {}) or {}).get("kind") != "image" and db.jload(f["verdict"], None) else {"status": "bad"}
                self._set(app, file_id, **(was if was["status"] != "bad" else {"status": "bad", "detail": msg + self.new_hint()}))
            self.refresh_item(app, f["item_id"])

        if media_id is None:
            return give_up("Sonarr doesn't list an episode for this file")
        ch, err = self.choose(local, self.dub_info(app, f), self.original_language(item))
        if err:
            return give_up(err)
        anime = self.is_anime(item)
        if not self.check_plan(ch, anime):
            return give_up(ch["why"] or say("no reliable audio track to compare with"))
        src = ch["source"]
        if src and src["kind"] == "sidecar":
            original = current = src["path"]
        if human:
            current = None        # nothing wrong with it as a file: nothing to put on a blacklist
            self.at(app, f, "bazarr", lang=target)
        duration = ch["info"]["duration"]
        self.references(app, f, self.original_language(item), sig)
        try:
            swap = writer.Swap(app, f["item_id"], file_id, "bazarr", dict.fromkeys([*mine(), *([original] if original else [])]), target)
            if settings.get("bazarr_set_profile"):
                did = b.ensure_profile(app, f["item_id"], code2, target, settings.get("bazarr_profile") or "")
                if did:
                    notes.append(did)
                    db.log("info", f"Bazarr: set up {item.get('title', '?')}", did[0].upper() + did[1:] + ", so Bazarr "
                           "can search it now and keeps looking after it.", app, f["item_id"])
            while attempts < max_tries:
                if self.bazarr_downloads_today() >= cap and later(used_up):
                    return waits
                new = []
                if current:
                    hist = b.downloaded_by_bazarr(app, media_id, current)
                    if hist and manual:   # only when you asked: a blacklist entry in Bazarr is hard to undo
                        log_try(f"{hist['provider']}:{hist['subs_id']}", "blacklist")
                        new, _ = self.order(b, swap, bazarr.SEARCH, mine,      # Bazarr deletes it and searches again
                                            lambda: b.blacklist(app, f["item_id"], media_id, hist))
                        notes.append(f"blacklisted the {hist['provider']} subtitle")
                        attempts += 1
                    else:      # a candidate that's no good goes; the original stays until there's something better
                        swap.drop(current)
                    current = None
                if not new:
                    try:
                        found = b.candidates(app, media_id)
                    except bazarr.BazarrError as e:
                        if (e.status or 0) < 500:
                            raise
                        raise bazarr.BazarrError(b.explain_search_error(app, f["item_id"], e), e.status) from None
                    cands = [c for c in found
                             if (c.get("language") or "").split(":")[0] == code2 and c.get("forced") != "True"
                             and offers.key(c) not in tried]
                    if not cands and someone_rests():
                        return waits
                    if not cands:
                        return give_up("no more candidates" if notes else "Bazarr found no other subtitles")
                    c = cands[0]
                    key = offers.key(c)
                    tried.add(key)
                    log_try(key, "download")
                    new, why = self.order(b, swap, bazarr.DOWNLOAD, mine, lambda: b.download(app, f["item_id"], media_id, c))
                    attempts += 1
                    if not new and c.get("provider") in b.resting():        # its own limit, most likely: this one may be tried again
                        db.x("UPDATE bazarr_tried SET what=? WHERE app=? AND file_id=? AND key=?", (self.NOT_BROUGHT, app, file_id, key))
                        refused = True
                    if not new:
                        notes.append(f"{c.get('provider')} download didn't arrive" + (f": {why}" if why else ""))
                        continue
                    picked, origin = f"{c.get('provider')} (score {c.get('score')}%)", self.origin_of(c)
                else:
                    picked, origin = "Bazarr's own pick", None
                path = self.brought(swap, new)
                try:
                    measured = writer.sha(subs.read(path))
                    if human and content.machine(self.load_sub(local, {"kind": "sidecar", "path": path, "lang": target}).cues):
                        notes.append(say("{picked} is a machine translation, too", picked=picked))
                        current = path
                        continue
                    v, track, cand_src, text = self.weigh(local, path, ch, duration, anime, (app, file_id, item))
                except subs.Unsure as e:
                    notes.append(f"{picked}: {e}")
                    current = path
                    continue
                alike = offers.alike(swap.before.get(original), original or path, subs.read(path), path, target)
                if v["kind"] == "in_sync" or text:
                    v["detail"] = after_swap(v["detail"])
                    result = f"{picked}: {v['detail']}{offers.ALIKE[alike]}" + (" Re-timed and confirmed." if text else "")
                    cid = swap.finish(path, text, [original] if original else [], {"picked": picked, "lang": target, "origin": origin}, measured)
                    swap = None
                    msg = f"Replaced via Bazarr. {result}" + (f" (Before that: {'; '.join(notes)}.)" if notes else "")
                    msg += self.strip_if_bad(app, f, local, src)
                    self.resign(app, file_id, sig, local)      # the other languages are as they were
                    results.order_failed(app, file_id, target)        # what didn't work before doesn't matter any more
                    self._set(app, file_id, status="replaced", detail=msg, sig=local_sig(local), last_check=now(),
                              verdict=json.dumps(v),
                              source=json.dumps({**cand_src, "written": path, "change": cid, "check_kw": track["kw"],
                                                 "audio_n": track["n"], "audio_lang": track["lang"]}))
                    db.log("fixed", f"Replaced via Bazarr: {self.in_lang(name)}", msg, app, f["item_id"], file_id)
                    notify.send("fixed", f"Replaced via Bazarr: {self.in_lang(name)}", msg)
                    self.media_changed(app, f)
                    return self.refresh_item(app, f["item_id"])
                notes.append(f"{picked} wasn't in sync ({v['kind'].replace('_', ' ')})" + (say(" (the same text as before)") if alike in ("all", "text") else ""))
                current = path
            if refused and someone_rests():
                return waits
            return give_up(f"tried {attempts}")
        except bazarr.Unreachable as e:
            return waits if not gen_after and later(silent, now() + awaiting.HOUR) else give_up(str(e))
        except bazarr.BazarrError as e:
            return give_up(str(e))
        except (writer.Changed, writer.TextLost) as e:
            return give_up(self.STALE if isinstance(e, writer.Changed) else str(e))
        except BaseException:   # stopped, dry run switched on, a crash: never leave the video without its subtitle
            if swap:
                self.let_go(b, swap, mine)
            raise

    # ------------------------------------------------------------- orders to Bazarr: it answers at once, the file comes later
    NOTHING = "nothing"         # in bazarr_tried, with the language as the key: a search that ended without anything that fits
    NOT_BROUGHT = "not brought"         # in bazarr_tried: a download that failed because the provider wanted a rest
    AT_IT = (say("Bazarr is still working on the subtitles for this file. The current ones are in the backup. When new ones come, Napisync checks them, and you can undo the change in History."))
    WAIT = 20 * 60              # seconds for a download, with whatever Bazarr has to finish first
    WAIT_TRANSLATION = 60 * 60

    def bazarr_id(self, app, f):
        """What Bazarr knows this file by: the episode (None: Sonarr doesn't list one) or the film."""
        if app != "sonarr":
            return f["item_id"]
        ids = db.jload(f.get("ep_ids"), []) or [] or self.lookup_ep_ids(app, f)
        return ids[0] if ids else None

    @staticmethod
    def subtitle_files(local, *langs):
        """{path: what changes when somebody writes it} of the subtitle files in these languages."""
        out = {}
        for s in media.sidecars(local):
            if s["lang"] in langs and not s["forced"] and os.path.isfile(s["path"]):
                st = os.stat(s["path"])
                out[s["path"]] = (st.st_mtime_ns, st.st_size, st.st_ino)
        return out

    @staticmethod
    def still_waiting(app, file_id):
        return any((ch["app"], ch["file_id"]) == (app, file_id) for ch in writer.waiting_orders())

    def order(self, b, swap, names, there, call, limit=None):
        """Have Bazarr do something and wait until it's done: (files it wrote, why there are none)."""
        swap.protect(there())
        before, order = there(), b.about_to_order(names)
        if order:
            order["clicked"] = self.lane in self.CLICKED
            swap.ordered(order)
        failed = None
        try:
            call()
        except settings.DryRun:
            swap.arrived()
            raise
        except bazarr.BazarrError as e:
            if not order or e.status is not None:       # it said no, or never heard us
                swap.arrived()
                raise
            failed = e                      # no answer, but it may have heard us
        why = ""
        if order:
            done, why = b.wait(order, limit or self.WAIT, self.checkpoint, lambda ids: swap.ordered(order), self.on_spot)
            if not done:
                raise bazarr.Late(say("Bazarr didn't finish in time"))
        new = []
        for look in range(3):       # a network share may show a new file a moment later
            new = [p for p, m in there().items() if before.get(p) != m]
            if new or not order:
                break
            time.sleep(bazarr.POLL)
        # in this language Bazarr writes one file, under its own kind of name: anything else came from somebody else
        mine, no = [p for p in new if self.named_by_bazarr(p, languages.primary())], bool(order["failed"] if order and "failed" in order else failed)
        swap.arrived(new, *((mine, no) if len(mine) == 1 else ((), no, mine)))
        new = [] if no else mine or new
        if failed and not new:
            raise failed
        return new, why

    @staticmethod
    def named_by_bazarr(path, lang):
        """Film.pl.srt, Film.pl.hi.srt, Film.pt-BR.srt: the names Bazarr gives to what it saves in this language."""
        return bool(re.search(r"\." + re.escape(languages.file_code(lang)) + r"(-[a-z]{2,4})?(\.(hi|sdh|cc|forced))?\.(srt|ass|ssa|vtt)$", path, re.I))

    def from_video(self, local, info, path):
        """Is all of this English file in an English track of the video? Then nothing is lost with it. If in doubt: no."""
        def plain(cue):
            return re.sub(r"\W", "", cue.plain).lower()
        try:
            mine = subs.parse(subs.decode(subs.read(path), "eng"), subs.fmt_of(path)).cues
            for t in info["subs"] if mine else ():
                if t["lang"] != "eng" or not t["text"]:
                    continue
                said = collections.defaultdict(list)
                for c in self.load_sub(local, {"kind": "embedded", "n": t["n"], "fmt": "ass" if t["codec"] in ("ass", "ssa") else "srt"}).cues:
                    said[plain(c)].append(c.start)
                if all(any(abs(c.start - at) < .1 for at in said[plain(c)]) for c in mine):
                    return True
            return False
        except (subs.Unsure, OSError, RuntimeError, KeyError) as e:
            log.warning("%s stays: %s", path, e)
            return False

    @staticmethod
    def brought(swap, new):
        """Which of the new files to measure: the one that surely came from the order, else the newest."""
        return next((p for p in new if p in swap.theirs), None) or max(new, key=os.path.getmtime)

    def let_go(self, b, swap, there):
        """Everything as it was. False: Bazarr may still bring a file, so the copies stay and job_late sees to the rest."""
        if swap.order and not b.withdraw(swap.order):
            log.warning("Bazarr is still working on change %s: its file will be accounted for when it comes", swap.cid)
            return False
        if swap.order and not swap.order.get("withdrawn"):      # stopped just as Bazarr finished
            swap.unaccounted([p for p in there() if self.named_by_bazarr(p, languages.primary())])
        swap.cancel(there())
        return True

    def job_late(self, change_id):
        """An order nobody waited for any longer (it took too long, Stop, a restart). When Bazarr is done with it: is there a
        file? Then it's a change like any other, measured and undoable."""
        ch = next((c for c in writer.waiting_orders() if c["id"] == change_id), None)
        if not ch:
            return
        order = db.jload(ch["extra"], {})["order"]
        if now() - order["at"] < writer.LATE_LIMIT and bazarr.Bazarr().working(order):
            return            # the scheduler asks again
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (ch["app"], ch["file_id"]))
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (ch["app"], ch["item_id"]))
        self.require_library(item)
        if not f:
            # the film is gone, or its number means another one now: what this order touched is known all the same
            paths = [p for p, *_ in db.jload(ch["extra"], {}).get("files") or []]
            if not all(os.path.isdir(os.path.dirname(p)) for p in paths):
                return          # the copies stay
            came = writer.settle_late(ch, (), paths)
            db.log("info", say("Late answer from Bazarr"), say("{name}: Bazarr changed the file, the previous one is in the backup. You can undo the change in History.", name=os.path.basename(ch["path"] or "")) if came else
                   say("{name}: Bazarr didn't save any subtitles, so everything is as it was.", name=os.path.basename(ch["path"] or "")))
            return
        local = settings.map_path(f["path"])
        there = self.subtitle_files(local, ch["lang"], *(["eng"] if ch["kind"] == "translate" else []))
        wanted = self.subtitle_files(local, ch["lang"]) if os.path.isfile(local) else None
        came = writer.settle_late(ch, there, wanted)
        with languages.using(ch["lang"]):
            if came:
                name = f"{(item or {}).get('title', '?')} {f['label'] if ch['app'] == 'sonarr' else ''}".strip()
                db.log("info", say("Late subtitles from Bazarr: {name}", name=self.in_lang(name)), say("Bazarr saved them when Napisync was no longer waiting. The previous ones are in the backup, and you can undo the change in History."), ch["app"], ch["item_id"], ch["file_id"])
                self.media_changed(ch["app"], f)
            else:
                why = bazarr.Bazarr().outcome(order)
                self.not_done(ch["app"], ch["file_id"], say("{rstrip}. The subtitles stay as they were.", rstrip=(why or say("Bazarr didn't save any subtitles")).rstrip('. ')))
            self._set(ch["app"], ch["file_id"], status="unchecked", detail=say("Waits to be checked after Bazarr's answer."))
        self.refresh_item(ch["app"], ch["item_id"])
        self.enqueue("check_now", ch["app"], ch["file_id"])

    def job_late_now(self, change_id):
        self.job_late(change_id)

    # ------------------------------------------------------------- measuring what came
    def references(self, app, f, original, sig):
        """This film's other subtitles that are known to be in sync, to compare a new one with (self.in_sync)."""
        self.know_nothing()
        local = settings.map_path(f["path"])
        for code, r in results.rows(app, f["file_id"]).items():
            v = db.jload(r["verdict"], {}) or {}
            off = r["status"] == "out_of_sync" and v.get("firm")
            if code == languages.primary() or not (off or r["status"] in ("in_sync", "fixed", "replaced")) or r["sig"] != sig:
                continue
            with languages.using(code):
                ch, err = self.choose(local, self.dub_info(app, f), original)
                if err or not ch["source"] or ch["source"]["kind"] == "image":
                    continue
                try:
                    sub = self.load_sub(local, ch["source"])
                    if results.judged(r) or r["status"] in ("fixed", "replaced") or v.get("kind") not in ("in_sync",) + sync.FIXABLE:
                        self.in_sync[code] = (sub, 0.0)
                        if results.judged(r) or v.get("firm"):
                            self.strong.add(code)
                    else:
                        self.remember(code, sub, v)
                except (subs.Unsure, OSError, RuntimeError) as e:
                    log.warning("can't compare with the %s subtitle of %s: %s", code, local, e)

    def weigh(self, local, path, ch, duration, anime, at=None):
        """Measure a file that Bazarr brought, by ear and against the other languages:
        (verdict, audio track, its source, the corrected text if it needed and stood a correction).
        at: (app, file id, item), to go by what was heard in the whole film, if it was listened to."""
        target = languages.primary()
        src = {"kind": "sidecar", "path": path, "fmt": "ass" if path.lower().endswith((".ass", ".ssa")) else "srt", "lang": target}
        sub = self.load_sub(local, src)
        known = self.weigh_whole(*at[:2], local, at[2], ch, sub, target) if at else None
        if known:
            track, kw = self.check_plan(ch, anime)[0]
            known["content"], known["machine"] = content.notes(sub.speech_cues(), target), content.machine(sub.cues)
            return known, {**track, "kw": kw}, src, dense.apply(sub, known).dumps() if known["kind"] in sync.FIXABLE else None
        v, track = self.run_check(local, sub, src, ch, duration, anime=anime)
        v = self.compare_languages(v, sub, target, duration)
        v["content"], v["machine"] = content.notes(sub.speech_cues(), target), content.machine(sub.cues)
        if v["kind"] in sync.FIXABLE:
            fixed = sync.apply_fix(sub, v)
            vv = sync.verify(self.clip_fn(local, track["n"]), fixed, target, track["lang"], duration, cfg(), before=sub,
                             make=self.by_lines(v, target, duration), **track["kw"])
            if vv["kind"] == "in_sync":
                return v, track, src, fixed.dumps()
        return v, track, src, None

    # ------------------------------------------------------------- chosen by you: one of Bazarr's offers, or a translation
    MOST_OFFERS = 60

    def offers_wanted(self, app, file_id, lang):
        """Is Bazarr being asked for its list right now, or about to be?"""
        with self.pending_lock:
            jobs = [j for lane in self.lanes.values() for _, j in lane]
        return ("offers", app, file_id, lang) in (*jobs, self.current)

    def job_offers(self, app, file_id, lang):
        """What Bazarr's providers have for this file. Only a list: nothing changes, in Bazarr neither."""
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        if not f:
            return
        self.at(app, f, "offers", lang=lang)
        out = {"at": now(), "rows": [], "error": "", "history": []}
        b, code2 = bazarr.Bazarr(), languages.file_code(lang)
        try:
            media_id = self.bazarr_id(app, f)
            if media_id is None:
                raise bazarr.BazarrError("Sonarr doesn't list an episode for this file")
            try:
                found = b.candidates(app, media_id)
            except bazarr.BazarrError as e:
                raise (bazarr.BazarrError(b.explain_search_error(app, f["item_id"], e)) if (e.status or 0) >= 500 else e) from None
            out["rows"] = [c for c in found if (c.get("language") or "").split(":")[0] == code2 and c.get("forced") != "True"][:self.MOST_OFFERS]
            try:
                out["history"] = b.history(app, media_id)
            except bazarr.BazarrError as e:          # the list is good without it
                log.info("couldn't read Bazarr's history: %s", e)
        except bazarr.BazarrError as e:
            out["error"] = str(e)
        while len(self.offers) > 50:
            self.offers.pop(next(iter(self.offers)))
        self.offers[app, file_id, lang] = out
        db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (now(), app, file_id))      # the page looks again

    def about_offers(self, app, file_id, listed, video):
        """What to say of each subtitle on a list of job_offers (offers.notes)."""
        if not listed:
            return []
        tried = {r["key"]: r["ts"] for r in db.q("SELECT key, MAX(ts) ts FROM bazarr_tried WHERE app=? AND file_id=? AND what!=? GROUP BY key", (app, file_id, self.NOT_BROUGHT))}
        return offers.notes(listed["rows"], os.path.basename(video or ""), tried, listed.get("history") or [])

    def job_pick(self, app, file_id, lang, at, n):
        """You chose offer no. n of the list made at `at`. It stays even when the measurement can't tell: you decide then."""
        listed = self.offers.get((app, file_id, lang)) or {}
        with languages.using(lang):
            if listed.get("at") != at or not 0 <= n < len(listed["rows"]):
                return self.not_done(app, file_id, say("The list of subtitles is out of date. Get it again."))
            c = listed["rows"][n]
            cap = int(settings.get("bazarr_daily_limit") or 20)
            if self.bazarr_downloads_today() >= cap:
                return self.not_done(app, file_id, say("The daily download limit ({cap}) is used up. You can change it in Settings.", cap=cap))

            def call(b, f, media_id):
                db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (?,?,?,?,?)",
                     (now(), app, file_id, offers.key(c), "picked"))
                b.download(app, f["item_id"], media_id, c)
            self.bring(app, file_id, "bazarr", say("Chosen by you: {provider} (score {score}%).", provider=c.get('provider'), score=c.get('score')), bazarr.DOWNLOAD, call,
                       origin=self.origin_of(c))

    def job_translate(self, app, file_id, lang):
        """You clicked: Bazarr translates the English subtitle, which has to be in sync, because the times come from it."""
        with languages.using(lang):
            sources = {}

            def ready(f, item, sig):
                self.references(app, f, self.original_language(item), sig)
                if "eng" not in self.in_sync:
                    return say("A translation takes its timing from the English subtitles, so they have to be in sync first. Press “Check”.")
                with languages.using("eng"):
                    sources["eng"] = self.choose(settings.map_path(f["path"]), self.dub_info(app, f), self.original_language(item))[0]["source"]
                return ""

            def call(b, f, media_id):
                sub = self.known_to_bazarr(b, app, media_id, sources["eng"])
                if not sub:
                    b.scan_disk(app, f["item_id"])
                    sub = self.known_to_bazarr(b, app, media_id, sources["eng"])
                if not sub:
                    raise bazarr.BazarrError(say("Bazarr doesn't see these English subtitles. Look at this title's list of subtitles in Bazarr."), 404)
                b.translate(app, media_id, sub, languages.file_code(lang))
            self.bring(app, file_id, "translate", say("Machine translation of the English subtitles. The timing is the same as in the English ones, but the text may have mistakes."), bazarr.TRANSLATE, call, ready, self.WAIT_TRANSLATION)

    @staticmethod
    def origin_of(offer):
        release = offer.get("release_info") or []
        return {"provider": str(offer.get("provider") or ""), "release": str(release[0] if isinstance(release, list) and release else release or "")}

    @staticmethod
    def known_to_bazarr(b, app, media_id, src):
        """Bazarr's own entry for a subtitle source of ours, or None."""
        subtitles = [s for s in b.subtitles(app, media_id) if s.get("code2") == languages.file_code(src["lang"]) and not s.get("forced")]
        if src["kind"] == "sidecar":
            return next((s for s in subtitles if s.get("path") and os.path.basename(s["path"]) == os.path.basename(src["path"])), None)
        tracks = [s for s in subtitles if not s.get("path") and s.get("embedded_track_id") is not None and s.get("id") is not None]
        return min(tracks, key=lambda s: (bool(s.get("hi")), s["embedded_track_id"]), default=None)

    def not_done(self, app, file_id, why):
        """Your order came to nothing; the subtitle and its result stay as they were."""
        f = db.q1("SELECT f.item_id, f.label, i.title FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id WHERE f.app=? AND f.file_id=?",
                  (app, file_id)) or {}
        results.order_failed(app, file_id, languages.primary(), why)
        db.log("failed", say("Subtitles not changed: {name}", name=self.in_lang(f"{f.get('title', '?')} {f.get('label') if app == 'sonarr' else ''}".strip())), why, app, f.get("item_id"), file_id)

    def bring(self, app, file_id, kind, what, names, call, ready=None, limit=None, origin=None):
        """One order to Bazarr that you gave yourself: copies first, then the order, the measurement and a change to undo."""
        f = results.file(app, file_id)
        if not f:
            return
        settings.guard_dry_run(say("subtitles from Bazarr"))
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        self.require_library(item)
        if self.still_waiting(app, file_id):
            return self.not_done(app, file_id, self.AT_IT)
        local, target, b = settings.map_path(f["path"]), languages.primary(), bazarr.Bazarr()
        sig, original = local_sig(local), self.original_language(item)
        ch, err = self.choose(local, self.dub_info(app, f), original)
        media_id = self.bazarr_id(app, f)
        why = err or ("Sonarr doesn't list an episode for this file" if media_id is None else ready(f, item, sig) if ready else "")
        if why:
            return self.not_done(app, file_id, why)
        if not ready:
            self.references(app, f, original, sig)
        results.order_failed(app, file_id, target)
        self.at(app, f, "translate" if kind == "translate" else "bazarr", lang=target)
        used = ch["source"]["path"] if ch["source"] and ch["source"]["kind"] == "sidecar" else None

        def there():
            return self.subtitle_files(local, target)

        def all_there():         # a translation may first take the English track out of the video
            return self.subtitle_files(local, target, "eng")
        swap = writer.Swap(app, f["item_id"], file_id, kind, dict.fromkeys([*all_there(), *([used] if used else [])]), target)

        def unmeasured(why):
            return {"kind": "review", "detail": why, "windows": [], "content": content.notes(self.load_sub(local, src).speech_cues(), target)}

        def tidy():          # Bazarr takes an English track out of the video to translate it, and leaves it there
            english = self.subtitle_files(local, "eng") if kind == "translate" and not swap.order else {}
            if not any(p in swap.before for p in english):
                with writer.undoing():
                    for p in english:
                        if self.named_by_bazarr(p, "eng") and self.from_video(local, ch["info"], p):
                            swap.arrived(swap.new, [p])
                            swap.drop(p)
        try:
            new, why = self.order(b, swap, names, there, lambda: call(b, f, media_id), limit)
            if not new:
                raise bazarr.BazarrError(why or say("Bazarr didn't save any subtitles. The reason should be in Bazarr → System → Logs."))
            tidy()
            path = self.brought(swap, new)
            measured = writer.sha(subs.read(path))
            anime, duration, text = self.is_anime(item), ch["info"]["duration"], None
            src = {"kind": "sidecar", "path": path, "fmt": "ass" if path.lower().endswith((".ass", ".ssa")) else "srt", "lang": target}
            if self.check_plan(ch, anime):
                try:
                    v, track, src, text = self.weigh(local, path, ch, duration, anime, (app, file_id, item))
                    src |= {"check_kw": track["kw"], "audio_n": track["n"], "audio_lang": track["lang"]}
                except media.CantRead as e:       # you asked for these subtitles: they stay, only nobody could measure them
                    v = unmeasured(say("ffmpeg couldn't read the sound ({e}), so these subtitles weren't measured. Press “Check” later.", e=e))
            else:
                v = unmeasured(ch["why"] or say("There is no reliable audio track to compare with."))
            if kind == "translate":
                v["machine"] = v.get("machine") or "Bazarr"
            good = v["kind"] == "in_sync" or bool(text)
            v["detail"] = after_swap(v["detail"])
            alike = offers.alike(swap.before.get(used), used, subs.read(path), path, target) if kind == "bazarr" else ""
            detail = f"{what} {v['detail']}{offers.ALIKE[alike]}" + (" Re-timed and confirmed." if text else "")
            cid = swap.finish(path, text, [used] if used else [], {"picked": what, "detail": detail, "lang": target, "origin": origin}, measured)
        except (bazarr.BazarrError, subs.Unsure, OSError, writer.Changed, writer.TextLost) as e:
            tidy()
            if self.let_go(b, swap, all_there):
                if swap.another():         # Bazarr correcting the times by itself, for example: what was known is about the old file
                    why = say("While Napisync was at it, another program saved another version of these subtitles, perhaps Bazarr. That version is there now and hasn't been measured. Press “Check”.")
                    name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
                    db.log("info", say("The subtitles have been changed by another program: {name}", name=self.in_lang(name)), why, app, f["item_id"], file_id)
                    self._set(app, file_id, status="unchecked", detail=why)
                    return self.refresh_item(app, f["item_id"])
                why = self.STALE if isinstance(e, writer.Changed) else str(e)
                return self.not_done(app, file_id, say("{rstrip}. The subtitles stay as they were.", rstrip=why.rstrip('. ')))
            self._set(app, file_id, status="review", detail=self.AT_IT)
            return self.refresh_item(app, f["item_id"])
        except BaseException:
            tidy()
            self.let_go(b, swap, all_there)
            raise
        results.resign(app, file_id, sig, local_sig(local))
        self._set(app, file_id, status="replaced" if good else "review", detail=detail, sig=local_sig(local), last_check=now(),
                  verdict=json.dumps(v), source=json.dumps({**src, "written": path, "change": cid}))
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        db.log("fixed" if good else "review", (KIND_DONE[kind] if good else "Needs review: ") + self.in_lang(name), detail, app, f["item_id"], file_id)
        self.media_changed(app, f)
        self.refresh_item(app, f["item_id"])

    def strip_if_bad(self, app, f, local, src, bad=None):
        """With "Remove out-of-sync embedded tracks" on, remux out the embedded track (text or picture) that
        Subarr found to be bad. Never a track that checked out fine or couldn't be judged."""
        on = settings.get("remove_bad_embedded") or settings.get("subs_only_mine")
        if not features.REMOVE_TRACKS or not on or not src or src.get("kind") not in ("embedded", "image"):
            return ""
        if bad is None:
            kind = (db.jload(f.get("verdict"), {}) or {}).get("kind")
            bad = kind in ("mismatch", "unclear") + sync.FIXABLE
        if not bad:
            return ""
        try:
            writer.remove_embedded(app, f["item_id"], f["file_id"], local, src["n"])
            return " The bad embedded track was removed from the video (no re-encode; original kept)."
        except Exception as e:  # noqa: BLE001
            return f" (The embedded track was kept: {e}.)"

    # ------------------------------------------------------------- subtitle clean-up
    TIDY_STATES = OK_STATES + ("out_of_sync", "bad", "missing", "review", "image_only")

    @staticmethod
    def keep_langs():
        keep = {languages.primary()}
        for w in re.split(r"[,;\s]+", settings.get("subs_also_keep") or ""):
            if w and languages.known(w.lower()):
                keep.add(languages.canonical(w.lower()))
        return keep

    def queue_tidy(self, app, item_id):
        """Monitored files whose subtitles haven't been tidied since they last changed."""
        if not features.REMOVE_TRACKS or not settings.get("subs_only_mine") or settings.get("dry_run"):
            return
        item = db.q1("SELECT enabled FROM items WHERE app=? AND item_id=?", (app, item_id))
        if not item or not item["enabled"]:
            return
        marks = ",".join("?" * len(self.TIDY_STATES))
        for f in db.q(f"SELECT file_id, sig, tidy_sig, tidy_ts FROM files WHERE app=? AND item_id=? "
                      f"AND status IN ({marks}) AND sig IS NOT NULL", (app, item_id, *self.TIDY_STATES)):
            t = f["tidy_sig"] or ""
            if t == f["sig"] or (t == "dubbarr:" + f["sig"] and time.time() - (f["tidy_ts"] or 0) < 86400):
                continue  # done, or Dubbarr took it on in the last day
            self.enqueue("tidy", app, f["file_id"])

    @staticmethod
    def good_subtitle(f):
        """(embedded track number, file path) of the subtitle that checked out: one of them is set.
        A re-timed, Bazarr or generated subtitle is the file Subarr wrote ("written"), never the track it came
        from (that one was the bad one)."""
        src = db.jload(f.get("source"), {}) or {}
        if src.get("written"):
            return None, os.path.realpath(src["written"])
        if src.get("kind") == "sidecar" and src.get("path"):
            return None, os.path.realpath(src["path"])
        if src.get("kind") in ("embedded", "image") and src.get("n") is not None:
            return src["n"], None
        return None, None

    def tidy_plan(self, f, local, everything=False):
        """What to remove so only your language's subtitles stay (plus "also keep" languages):
        one regular, one SDH, one forced. Returns (embedded [(track, why)], sidecars [(file, why)]).

        * Other languages: embedded tracks and files next to the video. Untagged embedded tracks are kept;
          an untagged file counts as your language when that setting is on.
        * Your language: once Subarr has a subtitle that checked out, every other regular one (embedded or a
          file) is a duplicate, or the bad one it replaced, and goes. Without one that checked out, they all
          stay: there's no telling which works. SDH and forced: one each (a file first, else the checked or
          default track).
        * everything (the "Remove other subtitles" button): keep only the subtitle that checked out."""
        info = media.probe(local)
        if not info:
            return [], []
        keep, target = self.keep_langs(), languages.primary()
        good = f["status"] in OK_STATES
        checked_n, checked_path = self.good_subtitle(f) if good else (None, None)
        assume = settings.get("assume_untagged_sidecar")
        entries = [("emb", s, s["lang"]) for s in info["subs"]]
        entries += [("side", sc, sc["lang"] or (target if assume else "")) for sc in media.sidecars(local)]

        def label(lang, x):
            return ((languages.name(lang) if lang else "untagged") + (" forced" if x.get("forced") else "")
                    + (" SDH" if x.get("sdh") else ""))

        def why(kind, x, lang, extra=""):
            return (f"{extra}{label(lang, x)} subtitles" if kind == "emb"
                    else f"{extra}{label(lang, x)} subtitle file ({os.path.basename(x['path'])})")

        def is_checked(kind, x):
            return (x["n"] == checked_n) if kind == "emb" else (os.path.realpath(x["path"]) == checked_path)

        drop = []
        if everything:
            if good and (checked_n is not None or checked_path):
                # your language's SDH and forced subtitles stay (one of each): they do a different job
                spare = {}
                if settings.get("keep_sdh_forced"):
                    for role in ("sdh", "forced"):
                        xs = [(k, x) for k, x, lang in entries if lang == target and not is_checked(k, x)
                              and (x.get("forced") if role == "forced" else (x.get("sdh") and not x.get("forced")))]
                        if xs:
                            spare[role] = sorted(xs, key=lambda e: (e[0] != "side", not e[1].get("default"),
                                                                     not e[1].get("text"), e[1].get("n", 0),
                                                                     e[1].get("path", "")))[0]
                keepers = list(spare.values())
                drop = [(k, x, why(k, x, lang)) for k, x, lang in entries
                        if not is_checked(k, x) and (k, x) not in keepers]
        else:
            mine = {}
            for k, x, lang in entries:
                if lang and lang not in keep:
                    drop.append((k, x, why(k, x, lang)))
                elif lang == target:
                    role = "forced" if x.get("forced") else "sdh" if x.get("sdh") else "regular"
                    mine.setdefault(role, []).append((k, x))
            good_role = next((r for r, xs in mine.items() for k, x in xs if is_checked(k, x)), None)
            for role, xs in mine.items():
                checked = [(k, x) for k, x in xs if is_checked(k, x)]
                if role == "regular" and good_role != "regular":
                    continue  # no regular subtitle that checked out: leave them all
                if checked:
                    keepers = checked
                elif len(xs) > 1:
                    keepers = [sorted(xs, key=lambda e: (e[0] != "side", not e[1].get("default"),
                                                         not e[1].get("text"), e[1].get("n", 0), e[1].get("path", "")))[0]]
                else:
                    continue
                drop += [(k, x, why(k, x, target, "extra ")) for k, x in xs if (k, x) not in keepers]
        return ([(x, w) for k, x, w in drop if k == "emb"], [(x, w) for k, x, w in drop if k == "side"])

    def job_tidy_now(self, app, file_id):
        """The "Remove other subtitles" button: keep only the subtitle that checked out."""
        return self.job_tidy(app, file_id, everything=True)

    def job_tidy(self, app, file_id, everything=False):
        f = results.file(app, file_id)
        if not features.REMOVE_TRACKS:
            return
        if not f or settings.get("dry_run") or f["status"] not in (OK_STATES if everything else self.TIDY_STATES):
            return
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        if not everything and (not settings.get("subs_only_mine") or not item.get("enabled")):
            return
        local = settings.map_path(f["path"])
        sig = local_sig(local)
        if not sig:
            return
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        emb, side = self.tidy_plan(f, local, everything)
        done, notes, handed = [], [], False
        for sc, why in side:
            try:
                writer.remove_sidecar(app, f["item_id"], file_id, sc["path"], why)
                done.append(f"moved {why} to the backup folder")
            except OSError as e:
                notes.append(f"kept {os.path.basename(sc['path'])}: {e}")
        if emb:
            whys = ", ".join(w for _, w in emb)
            tracks = [{"n": s["n"], "codec": s["codec"], "lang": s["lang"], "title": s["title"], "why": w}
                      for s, w in emb]
            if peer.request_strip(app, file_id, f["path"], tracks):
                handed = True
                done.append(f"asked Dubbarr to remove {whys} in its next remux")
            else:
                try:
                    writer.remove_embedded(app, f["item_id"], file_id, local, [s["n"] for s, _ in emb])
                    done.append(f"removed {whys} from the video (no re-encode; original kept)")
                except Exception as e:  # noqa: BLE001
                    notes.append(f"kept {whys}: {e}")
        new_sig = local_sig(local)
        upd = {"tidy_sig": ("dubbarr:" + sig) if handed else new_sig, "tidy_ts": time.time()}
        if new_sig != sig and f["sig"] == sig:
            # Subarr's own remux: the subtitle verdict still stands; renumber the checked track
            upd["sig"] = new_sig
            src = db.jload(f.get("source"), {}) or {}
            if src.get("kind") in ("embedded", "image") and src.get("n") is not None and not src.get("written"):
                src["n"] -= sum(1 for s, _ in emb if s["n"] < src["n"])
                upd["source"] = json.dumps(src)
        db.x("UPDATE files SET " + ", ".join(f"{k}=?" for k in upd) + " WHERE app=? AND file_id=?",
             (*upd.values(), app, file_id))
        self.count_extras(app, file_id)
        if everything and not (done or notes):
            done.append("there were no other subtitles")
        if done or notes:
            db.log("info" if not notes else "error", f"Tidied subtitles: {name}", "; ".join(done + notes).capitalize() + ".",
                   app, f["item_id"], file_id)
        if done and not handed:
            self.media_changed(app, f)

    # ------------------------------------------------------------- generating
    def queue_generation(self, app, file_id, name, why, manual=False, model=None):
        if settings.get("dry_run") and not manual:
            return
        self._set(app, file_id, status="gen_queued")
        if manual:
            self.enqueue("generate_now", app, file_id, model, False)
        else:
            self.enqueue("generate", app, file_id)
        db.log("info", f"Queued a new subtitle for {name}", f"Because {why}.", app,
               (db.q1("SELECT item_id FROM files WHERE app=? AND file_id=?", (app, file_id)) or {}).get("item_id"),
               file_id)

    @staticmethod
    def lookup_ep_ids(app, f):
        """Ask Sonarr which episode(s) a file is (rows from before Subarr kept episode IDs, or a missed sync)."""
        try:
            ids = sorted(e["id"] for e in arr.client(app).episodes(f["item_id"])
                         if e.get("episodeFileId") == f["file_id"] and e.get("id"))
        except Exception as e:  # noqa: BLE001
            log.warning("Couldn't look up episode IDs for file %s: %s", f["file_id"], e)
            return []
        if ids:
            db.x("UPDATE files SET ep_ids=? WHERE app=? AND file_id=?", (json.dumps(ids), app, f["file_id"]))
        return ids

    def job_generate_now(self, app, file_id, model=None, regen=False):
        self.job_generate(app, file_id, manual=True, model=model, regen=regen)

    def original_subtitle(self, local, orig, target):
        """The subtitle that was there before Subarr changed anything (for names and its own lines)."""
        if not orig:
            return None
        try:
            if orig.get("kind") == "sidecar" and orig.get("backup") and os.path.isfile(orig["backup"]):
                with open(orig["backup"], "rb") as fh:
                    return subs.parse(subs.decode(fh.read(), target), subs.fmt_of(orig.get("path") or orig["backup"]))
            if orig.get("kind") == "embedded":
                info = media.probe(local) or {"subs": []}
                s = info["subs"][orig["n"]] if orig["n"] < len(info["subs"]) else None
                if s and s["codec"] == orig.get("codec") and s["lang"] == target:  # still the same track
                    return self.load_sub(local, orig)
        except Exception:  # noqa: BLE001
            return None
        return None

    def job_generate(self, app, file_id, manual=False, model=None, regen=False):
        f = results.file(app, file_id)
        if not f or f["status"] != "gen_queued":
            return
        settings.guard_dry_run(say("generating subtitles"))
        if not features.GENERATE:
            return self.undo_queued_status(("generate", app, file_id), say("Generating subtitles is switched off."))
        it = db.q1("SELECT enabled FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        if not it.get("enabled") and not manual:
            self._set(app, file_id, status="bad" if f["verdict"] else "missing")
            return self.refresh_item(app, f["item_id"])
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) or {}
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        local = settings.map_path(f["path"])
        ch, err = self.choose(local, self.dub_info(app, f), self.original_language(item))
        if err or not ch["audio"]:
            self._set(app, file_id, status="error", detail=err or ch["why"])
            return self.refresh_item(app, f["item_id"])
        target = ch["target"]
        src = ch["source"]
        prev = db.jload(f.get("source"), {}) or {}
        ours = prev.get("kind") in ("generated", "realigned")
        regen = regen or ours
        audio = ch["audio"][0]
        if audio["lang"] != target and len(ch["audio"]) > 1:
            audio = ch["audio"][-1]  # the main track; translate from it
        path = writer.target_path(local, target, "srt")
        if not writer.writable(path):
            self._set(app, file_id, status="error", detail="Napisync can't write next to the video (media read-only?).")
            return self.refresh_item(app, f["item_id"])
        old, orig = None, None
        if regen:
            # the subtitle next to the video is Subarr's own earlier output: borrowing names or lines from it
            # would copy its mistakes. Go back to what was there before Subarr touched the file.
            orig = prev.get("orig")
            old = self.original_subtitle(local, orig, target)
        elif src and src["kind"] in ("sidecar", "embedded"):
            orig = dict(src)
            try:
                old = self.load_sub(local, src)
            except Exception:  # noqa: BLE001 - no old text to borrow from: fine
                old = None
        names = vocab.from_subtitle(old) if old else []
        mine = vocab.parse_list(item.get("words"))
        show = self.show_names(app, f["item_id"])
        hints = vocab.hotwords(mine, names, show,
                               [item.get("title") or ""] + [x for x in (f.get("ep_title") or "").split(" / ") if x])
        casing = vocab.case_map(mine, names, show, allow_ambiguous=mine)
        t = now()
        samples = media.audio(local, audio["n"])
        if samples.size < asr.SR * 10:
            self._set(app, file_id, status="error", detail="Couldn't read the audio.")
            return self.refresh_item(app, f["item_id"])
        try:
            sub, info = generate.generate(samples, audio["lang"], target, model=model, hotwords=hints, old=old,
                                          names=casing)
        except generate.GenerateError as e:
            self._set(app, file_id, status="review", detail=str(e))
            db.log("review", f"Couldn't generate {name}", str(e), app, f["item_id"], file_id)
            return self.refresh_item(app, f["item_id"])
        del samples
        # the bad subtitle (if it was a file) is moved aside so players don't pick it
        replace = []
        if regen:
            if prev.get("written") and os.path.isfile(prev["written"]):
                replace.append(prev["written"])  # the earlier version goes to the backup: Restore steps back to it
        elif src and src["kind"] == "sidecar":
            replace.append(src["path"])
        realigned = info.get("realigned")
        if realigned and sub.fmt != "srt":
            path = writer.target_path(local, target, sub.fmt)  # keep ASS styling / VTT
        cid = writer.save(app, f["item_id"], file_id, "realign" if realigned else "generate", path, sub.dumps(),
                          replace, {"lines": info["lines"], "task": info["task"], "model": info["model"]})
        took = now() - t
        if realigned:
            msg = (f"Re-timed line by line: kept the old subtitle's own lines ({info['matched']:.0%} of the dialogue "
                   f"matched what's said) and placed each one where it's spoken ({info['model']} model, "
                   f"{took / 60:.0f} min).")
        else:
            how = "translated to English" if info["task"] == "translate" else "transcribed"
            msg = (f"Generated {info['lines']} lines ({how} with the {info['model']} model, {took / 60:.0f} min)."
                   + (f" Name hints: {hints[:120]}{'…' if len(hints) > 120 else ''}." if hints else "")
                   + (" The old subtitle was moved to the backup folder." if replace else ""))
        if regen:
            msg = "Regenerated. " + msg.replace(" The old subtitle was moved to the backup folder.", "") + \
                " The previous version was kept (Restore original goes back to it)."
        else:
            msg += self.strip_if_bad(app, f, local, src)
            if orig and orig.get("kind") == "sidecar":
                ch_row = db.q1("SELECT extra FROM changes WHERE id=?", (cid,)) or {}
                for o, bak in (db.jload(ch_row.get("extra"), {}) or {}).get("moved") or []:
                    if o == orig.get("path"):
                        orig["backup"] = bak
        self._set(app, file_id, status="fixed" if realigned else "generated", detail=msg, sig=local_sig(local),
                  source=json.dumps({"kind": "realigned" if realigned else "generated", "written": path,
                                     "change": cid, "lang": target, "model": info["model"], "orig": orig}))
        what = "Re-timed line by line" if realigned else "Generated subtitles for"
        db.log("fixed" if realigned else "generated", f"{what} {name}", msg, app, f["item_id"], file_id)
        notify.send("fixed" if realigned else "generated", f"{what} {name}", msg)
        self.media_changed(app, f)
        self.refresh_item(app, f["item_id"])

    # ------------------------------------------------------------- buttons
    def job_survey_now(self, app, item_id, season=None, fresh=False):
        """Check all on one title or season: right away, with its file list read first."""
        self.job_survey_item(app, item_id, season, fresh, ("check_now", "check_now"))

    def job_survey_item(self, app, item_id, season=None, fresh=False, jobs=("check", "check_once")):
        """Check All: list the item's files and check each once. Unmonitored: report only. What hasn't changed since it was
        measured is left out, unless you want it all from scratch (fresh)."""
        if not db.q1("SELECT 1 FROM items WHERE app=? AND item_id=?", (app, item_id)):
            self.sync_library(app)
        self.sync_files(app, item_id)
        it = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, item_id)) or {}
        if fresh:
            results.forget(app, item_id, season)
        chosen, same = [], 0
        for f in db.q("SELECT * FROM files WHERE app=? AND item_id=?", (app, item_id)):
            if (season is not None and (f["season"] or 0) != season) or all(x["status"] in self.HANDS_OFF for x in results.rows(app, f["file_id"]).values()):
                continue
            self.checkpoint()
            if not fresh and self.nothing_new(app, f, it):
                same += 1
            else:
                chosen.append(f["file_id"])
        for fid in chosen:
            self.enqueue(jobs[0] if it.get("enabled") else jobs[1], app, fid, many=len(chosen) > 1)
        self.surveyed[app, item_id] = {"at": now(), "season": season, "same": same, "of": same + len(chosen)}
        with self.pending_lock:
            hurried = self.hurried.pop((app, item_id), ())
        for season in [None] if None in hurried else hurried:
            self.first(app, item_id, season, split=True)

    def nothing_new(self, app, f, item):
        """Is everything known about this file, CC in the picture included? Looks at the files, but reads none of them."""
        local = settings.map_path(f["path"])
        try:
            st = os.stat(local)
            return f["cc_sig"] == f"{st.st_size}:{int(st.st_mtime)}" and not self.cc_untold(f) and self.still_good(app, f, item, local) >= results.rows(app, f["file_id"]).keys()
        except OSError:
            return False

    def job_check_once(self, app, file_id):
        self.job_check(app, file_id, forced=True)

    def job_check_now(self, app, file_id):
        self.job_check(app, file_id, manual=False, forced=True)

    sure_only = False

    def job_fix_now(self, app, file_id, lang=None, batch=None, sure_only=False):
        """Fix button: re-check if anything has changed, and re-time even if auto-fix is off. In dry run the fix is
        worked out and confirmed all the same, but it only goes on the list."""
        if not results.file(app, file_id):
            return
        self.batch, self.sure_only, self.only = batch, sure_only, lang if sure_only else None
        try:
            self.job_check(app, file_id, manual=True, lang=lang)
        finally:
            self.batch, self.sure_only, self.only = None, False, None

    def job_restore(self, change_id, force=False, batch=None):
        self.before = None       # not the one of another file
        ch = db.q1("SELECT * FROM changes WHERE id=?", (change_id,)) or {}
        at = (ch.get("app"), ch.get("item_id"), ch.get("file_id"))
        self.require_library(db.q1("SELECT * FROM items WHERE app=? AND item_id=?", at[:2]))
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (at[0], at[2]))
        local = settings.map_path(f["path"]) if f else None
        sig = local_sig(local) if f else None
        halfway, self.halfway = self.halfway, None
        self.before = sig
        if halfway and halfway[0] == change_id:         # it was at it when the database failed: if the file is back, only the result wasn't noted
            sig = self.before = halfway[1] or sig
            if db.q1("SELECT 1 FROM changes WHERE kind='undo' AND undo_of=? AND status='active'", (change_id,)):
                db.x("UPDATE changes SET status='restored' WHERE id=? AND status='active'", (change_id,))
                force = None
            elif ch.get("status") == "restored":
                force = None
        try:
            with writer.undoing():   # you clicked Restore: allowed in dry run
                if force is not None:
                    writer.restore(change_id, force, batch)
        except (writer.CantRestore, writer.Changed, OSError) as e:
            why = writer.STALE if isinstance(e, writer.Changed) else (e.strerror or str(e)) if isinstance(e, OSError) else str(e)
            db.log("error", say("The change wasn't undone"), f"{os.path.basename(ch.get('path') or '')}: {why}", *at)
            return
        if ch["kind"] == "strip_cc":      # the film is back as it was, its subtitles never changed
            if f:
                st = os.stat(local)
                self.resign(at[0], at[2], sig, local)
                self.set_cc(at[0], at[2], 1, f"{st.st_size}:{int(st.st_mtime)}")
                self.media_changed(at[0], f)
            db.log("info", say("The original video was brought back"), say("{basename}: the CC are in the picture again.", basename=os.path.basename(ch['path'])), *at)
            return
        # undone twice: the correction is back; or a file put aside is back. Either way it has to be looked at again
        again = ch["kind"] in ("undo", "remove_sidecar")
        if f:
            lang = ch["lang"] or (db.jload(ch["extra"], {}) or {}).get("lang")
            self.resign(at[0], at[2], sig, local)       # the other language isn't touched by this
            results.change(at[0], at[2], lang if lang in languages.wanted() else None, status="unchecked" if again else "ignored",
                           sig=local_sig(local), updated_at=now(), verdict="{}",
                           detail=say("The file was brought back and waits to be checked.") if again else
                           "Restored the original. Napisync leaves this file alone until you press Check.")
            self.refresh_item(at[0], f["item_id"])
            self.media_changed(at[0], f)
            if again:
                self.enqueue("check_now", at[0], at[2], many=bool(batch))
        db.log("info", say("File brought back") if again else "Restored original subtitle", ch["path"], *at)


engine = Engine()
