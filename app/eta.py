"""How long until the queue, a title, a season or a file is done. Goes by how long such jobs took here lately.

Reads nothing but the database and the queue: no library, no measuring. Always a guess, so it's shown as "about", and where
there's nothing to go by it says so."""
import collections
import logging
import math
import threading
import time
from datetime import datetime

from . import db, i18n, results, settings

log = logging.getLogger("subarr.eta")

KEEP = 50           # as many jobs of a kind are remembered
ENOUGH = 3          # fewer than that say nothing
SHORT = 10.0        # seconds: what a small job (a list, a shift, a restore) is taken for until its time is known
FRESH = 15          # seconds a forecast is good for while the queue stays as it is
STEP = 900          # seconds: hours start on a quarter in every time zone
NEVER = 8 * 86400    # seconds without a single open hour: there won't be one next week either
SAME = {"check_once": "check", "check_now": "check", "bazarr_now": "bazarr", "generate_now": "generate", "tidy_now": "tidy", "survey_item": "survey",
        "survey_now": "survey", "cc_item_now": "cc_item", "late_now": "late", "clips_later": "clips", "human": "human_now"}
LONG = ("check", "deep", "fix_now", "bazarr", "human_now", "pick", "translate", "offers", "generate", "cut_cc", "cc_item", "full_scan", "late")     # these take minutes
ITEM = ("sync_item", "hook_item", "list_item", "survey_item", "survey_now", "cc_item", "cc_item_now")      # (kind, app, item id)
OTHER = ("full_scan", "list_library", "cleanup", "confirm_removal", "clear_backups", "restore", "drop_original", "late", "late_now")   # no file id in them


def kind(job):
    return SAME.get(job[0], job[0])


def key(job):
    """Jobs that take about as long: the same work, on films or on episodes, in a dry run or for real."""
    app = job[1] if len(job) > 2 and job[0] not in OTHER else ""
    return f"{kind(job)}:{app}:{'dry' if settings.get('dry_run') else 'real'}"


class Forecast:
    def __init__(self, engine):
        self.engine = engine
        self._lock = threading.Lock()
        self._seen, self._at, self._told = None, 0.0, None
        self._files, self._files_at = {}, 0.0       # (app, file id) -> (item id, season)
        self.done = set()       # files finished in the title that's still being worked on

    # ------------------------------------------------------------- how long things take
    def learn(self, job, seconds):
        """A job is through. Never stands in the way of the next one."""
        try:
            k, known = key(job), settings.get("_job_times")
            known = known if isinstance(known, dict) else {}
            settings.set("_job_times", {**known, k: [*(known.get(k) or []), round(seconds, 1)][-KEEP:]})
            if job[0] not in ITEM + OTHER and len(job) > 2:
                with self._lock:
                    self.done.add(tuple(job[1:3]))
            self.look(fresh=True)       # so that what's finished is forgotten with its title, also when no page is open
        except Exception:  # noqa: BLE001
            log.exception("couldn't note how long %s took", job[0])

    @staticmethod
    def takes(job, known):
        """Seconds, or None: nothing to go by yet."""
        k = key(job)
        for name in (k, k.replace("fix_now:", "check:", 1)):        # a fix is a check and a little more
            past = [x for x in known.get(name) or [] if isinstance(x, (int, float))]
            if len(past) >= ENOUGH:
                return sum(past) / len(past)
        return None if kind(job) in LONG else SHORT

    def _so_far(self, job, since):
        """The first film that's listened to: how long it takes, by the minutes of it that are done. None: too early to tell."""
        p = self.engine.progress or {}
        if job[0] != "deep" or p.get("file_id") != job[2] or p.get("what") != "listen" or p.get("n", 0) < 5 or not p.get("of"):
            return None
        return (time.time() - since) * p["of"] / p["n"]

    # ------------------------------------------------------------- what's in the queue
    def look(self, fresh=False):
        """{scope: {...}} for ("all",), ("item", app, id), ("season", app, id, season), ("file", app, id)."""
        e = self.engine
        with self._lock:
            lanes = e.snapshot(None)
            now = (e.current, e.current_since)
            sign = (now, e.paused, tuple(e.offline), len(e.parked), tuple((at, len(which)) for at, which in list(e.hurried.items())), tuple((n, total, jobs[0][0] if jobs else 0, jobs[-1][0] if jobs else 0) for n, jobs, total in lanes))
            if not fresh and sign == self._seen and time.monotonic() - self._at < FRESH:
                return self._told
            self._told = self._count(lanes, now)
            self._seen, self._at = sign, time.monotonic()
            return self._told

    def _places(self, files):
        if time.monotonic() - self._files_at > 600:
            self._files, self._files_at = {}, time.monotonic()
        missing = {}
        for app, fid in files:
            if (app, fid) not in self._files:
                missing.setdefault(app, []).append(fid)
        for app, ids in missing.items():
            for i in range(0, len(ids), 500):
                part = ids[i:i + 500]
                for r in db.q(f"SELECT file_id, item_id, season FROM files WHERE app=? AND file_id IN ({','.join('?' * len(part))})", (app, *part)):
                    self._files[app, r["file_id"]] = (r["item_id"], r["season"])
        return self._files

    def _spread(self, lanes, current):
        """Checking a whole title is one job that turns into one per file: count them from the start, where they'll be put."""
        jobs = {name: [job for _, job in jobs] for name, jobs, _ in lanes}
        looks = 0
        there = {job[:3] for queued in jobs.values() for job in queued} | ({current[:3]} if current else set())
        for lane, job in [("now", current)] * bool(current) + [(n, j) for n in jobs for j in list(jobs[n])]:
            if job[0] not in ("survey_item", "survey_now"):
                continue
            rows = db.q("SELECT file_id, season FROM files WHERE app=? AND item_id=? ORDER BY file_id", job[1:3])
            season, fresh = job[3:5] if len(job) > 4 else (None, False)
            looks += 1
            same = results.marked(*job[1:3]) if not fresh and looks <= 20 else ()        # these will most likely be left out
            rows = [r for r in rows if season in (None, r["season"] or 0) and r["file_id"] not in same]
            to, name = ("many" if len(rows) > 1 else "urgent", "check_now") if job[0] == "survey_now" else ("light", "check")
            hurried, ahead = self.engine.hurried.get(job[1:3], ()), []
            for r in rows:
                one = (name, job[1], r["file_id"])
                if one not in there:
                    there.add(one)
                    (ahead if None in hurried or r["season"] in hurried else jobs[to]).append(one)
            jobs["many"][:0] = ahead
        return jobs

    def _count(self, lanes, now):
        e, (current, since) = self.engine, now
        jobs = self._spread(lanes, current)
        known = settings.get("_job_times")
        known = known if isinstance(known, dict) else {}
        parked = [job for _, job in list(e.parked)]
        every = [current] * bool(current) + [j for n in e.LANES for j in jobs[n]] + parked
        with_file = {tuple(j[1:3]) for j in every if j[0] not in ITEM + OTHER and len(j) > 2}
        places = self._places(with_file)
        self._places(self.done)
        base = settings.local_now()
        gates = {"sync": settings.checks_allowed, "light": settings.checks_allowed, "heavy": settings.generation_allowed}
        opened, took, out = {}, {}, {}
        clock = {"at": base.timestamp(), "work": 0.0, "closed": False, "least": False, "stuck": None}

        def is_open(lane, ts):
            t = datetime.fromtimestamp(ts, base.tzinfo)
            k = (lane, t.weekday(), t.hour)
            if k not in opened:
                opened[k] = gates[lane](t)
            return opened[k]

        def scopes(job):
            yield ("all",)
            if job[0] in OTHER or len(job) < 3:
                return
            if job[0] in ITEM:
                yield ("item", job[1], job[2])
                return
            yield ("file", job[1], job[2])
            if tuple(job[1:3]) in places:
                item, season = places[tuple(job[1:3])]
                yield ("item", job[1], item)
                yield ("season", job[1], item, season)

        def tell(job, stuck=None, lane="urgent"):
            for s in scopes(job):
                o = out.setdefault(s, {"files": set(), "now": False, "back": False, "hours": False})
                o["back"] |= lane in ("many", "sync", "light")        # it could go sooner
                o["hours"] |= lane in ("sync", "light")
                o.update(clock, stuck=stuck or clock["stuck"], now=o["now"] or job is current)
                if kind(job) in LONG and job[0] not in ITEM + OTHER:        # clips and the like don't make a file undone
                    o["files"].add(tuple(job[1:3]))

        def seconds(job):
            """None: nobody knows."""
            k = (job[0], job[1] if len(job) > 2 else "")
            if k not in took:       # the same for every job of a kind on one side (films, episodes)
                took[k] = self.takes(job, known)
                if took[k] is None and current and key(job) == key(current):
                    took[k] = self._so_far(current, since)
            return took[k]

        def work(n):
            clock["at"] += n
            clock["work"] += n

        if current:
            t = seconds(current)
            if t is None:
                clock["least"] = True
            else:       # past its usual time: it can't be long now, but nobody knows
                work(max(t - (time.time() - since), t * 0.1))
            tell(current)
        # the same choice as Engine.take() makes, only faster: the first lane that has something and is open
        ahead = {n: collections.deque(jobs[n]) for n in e.LANES}
        rest, shut = {}, 0          # rest: what is left of the first job of a lane whose hours ended
        while any(ahead.values()):
            lane = next((n for n in e.LANES if ahead[n] and (n not in gates or (not e.paused and is_open(n, clock["at"])))), None)
            if lane is None:
                shut += STEP
                if e.paused or shut > NEVER:
                    clock["stuck"] = "paused" if e.paused else "never"
                    for n in e.LANES:
                        for job in ahead[n]:
                            tell(job, lane=n)
                    break
                clock["closed"], clock["at"] = True, (clock["at"] // STEP + 1) * STEP
                continue
            shut, job = 0, ahead[lane][0]
            t = rest.pop(lane) if lane in rest else seconds(job)
            if t is None:
                clock["least"], t = True, 0.0
            part = min(t, (clock["at"] // STEP + 1) * STEP - clock["at"]) if lane in gates else t
            work(part)
            if t - part > 1e-6:
                rest[lane] = t - part
                continue
            ahead[lane].popleft()
            tell(job, lane=lane)
        for job in parked:
            tell(job, "away")

        # finished files count ("3 of 24 to go") for as long as their title or season has some left
        for f in list(self.done):
            place = self._files.get(f)
            mine = place and ("item", f[0], place[0])
            if mine not in out:
                self.done.discard(f)
                continue
            for s in (mine, ("season", f[0], *place)):
                if s in out and f not in out[s]["files"]:
                    out[s]["done"] = out[s].get("done", 0) + 1
        for o in out.values():
            o["left"] = len(o.pop("files"))
            o["of"] = o["left"] + o.pop("done", 0)
        return out

    # ------------------------------------------------------------- in words
    def texts(self, scopes):
        """{name: what the page says}, for {name: scope}. Left out: where nothing's waiting."""
        told, now = self.look(), settings.local_now()
        return {name: self._text(s, told[s], now) for name, s in scopes(told).items() if s in told}

    PLAN = 100       # episodes named at most

    def plan(self, only=None):
        """[{key, name, url, text, first, seasons: [{key, name, text, first, files: [{name, text, now}], more}]}]: the titles in the
        queue, the one that's done first at the top. only: (app, item id). first: what the button "First" sends, None: no button."""
        told, now, room, out = self.look(), settings.local_now(), self.PLAN, []
        titles = sorted((s for s in told if s[0] == "item"), key=lambda s: (not told[s]["now"], told[s]["at"]))
        front = titles[:1]
        titles = [s for s in titles if only in (None, s[1:])]
        shut = self.engine.paused or not settings.checks_allowed(now)

        def first(o, app, item, season=None):
            if not o["back"]:
                return None
            ask = i18n.t("Part of it waits for the working hours. It will start now, and the disks will wake up. Go on?") if o["hours"] and shut else ""
            return {"body": {"app": app, "item_id": item, "season": season}, "ask": ask}

        places = dict(self._files)
        files = {}
        for s in told:
            if s[0] == "file" and s[1:] in places:
                files.setdefault((s[1], *places[s[1:]]), []).append(s)
        for _, app, item in titles[:30]:
            r = db.q1("SELECT title FROM items WHERE app=? AND item_id=?", (app, item)) or {}
            t = {"key": f"{app}-{item}", "name": r.get("title") or "?", "url": f"/item/{app}/{item}", "text": self._text(("item", app, item), told["item", app, item], now),
                 "first": None if ("item", app, item) in front else first(told["item", app, item], app, item), "seasons": []}
            out.append(t)
            if app != "sonarr":
                continue
            mine = {s[3]: told[s] for s in told if s[:3] == ("season", app, item)}
            for i, (season, o) in enumerate(sorted(mine.items(), key=lambda x: (not x[1]["now"], x[1]["at"]))):
                fs = sorted(files.get((app, item, season), []), key=lambda s: (not told[s]["now"], told[s]["at"]))
                shown, room = fs[:max(0, room)], room - len(fs)
                labels = {x["file_id"]: x["label"] for x in db.q(
                    f"SELECT file_id, label FROM files WHERE app=? AND file_id IN ({','.join('?' * len(shown))})", (app, *(s[2] for s in shown)))} if shown else {}
                t["seasons"].append({"key": f"{app}-{item}-{season}", "name": i18n.t("Season ") + str(season) if season else i18n.t("Specials"), "text": self._text(("season",), o, now),
                                     "first": first(o, app, item, season) if len(mine) > 1 and (i or ("item", app, item) not in front) else None,
                                     "files": [{"name": labels.get(s[2]) or "?", "text": self._text(s, told[s], now), "now": told[s]["now"]} for s in shown],
                                     "more": len(fs) - len(shown)})
        return out

    @staticmethod
    def _text(scope, o, now):
        whole = scope[0] in ("item", "season") and o["of"] > 1
        front = i18n.t("{n} of {of} to go: ", n=o["left"], of=o["of"]) if whole and o["left"] else ""
        if o["stuck"]:
            return front + (i18n.t("background work is paused") if o["stuck"] == "paused" else
                            i18n.t("waiting for the library, it doesn't answer") if o["stuck"] == "away" else i18n.t("the schedule leaves no time for it"))
        left = max(0.0, o["at"] - now.timestamp())
        if o["least"]:
            return front + (i18n.t("at least {time} left", time=words(left)) if left >= 50 and not o["closed"] else i18n.t("it isn't known yet how long it will take"))
        about = i18n.t("about {time}", time=words(left)) if left >= 50 else i18n.t("less than a minute")
        if scope[0] == "file" and not o["closed"]:
            return i18n.t("{about} left", about=about) if o["now"] else i18n.t("in the queue, until the result: {about}", about=about)
        if o["closed"]:
            work = i18n.t("about {time}", time=words(o["work"])) if o["work"] >= 50 else i18n.t("less than a minute")
            return front + i18n.t("{about} of work, done around {at}", about=work, at=moment(o["at"], now))
        return front + i18n.t("{about} left, done around {at}", about=about, at=moment(o["at"], now))


def words(seconds):
    """No more exact than a guess can be: 8 min, 1 h 20 min, 14 h."""
    m = max(1, math.ceil(seconds / 60 - 0.2))
    if m >= 20:
        m = math.ceil(m / 5) * 5
    if m >= 600:
        return f"{round(m / 60)} h"
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "") if m >= 60 else f"{m} min"


def moment(ts, now):
    """18:40, tomorrow 11:20, Fri 11:20, 12.01 11:20. To five minutes, up."""
    t = datetime.fromtimestamp(math.ceil(ts / 300) * 300, now.tzinfo)
    days = (t.date() - now.date()).days
    day = "" if days <= 0 else i18n.t("tomorrow") if days == 1 else i18n.t(i18n.DAYS[t.weekday()]) if days < 7 else \
        t.strftime("%d.%m") if i18n.ui() == "pl" else f"{t.day} {t.strftime('%b')}"
    return f"{day} {t.strftime('%H:%M')}".strip()
