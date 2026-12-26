"""The checks that wait in the queue, written down, so that a restart doesn't lose what you clicked.

Only checks: they change nothing that a second run wouldn't. A fix, a download, a translation or cutting CC may have been done
already when the program stopped, so those are never taken up again on their own.
"""
from . import db, settings

KEY = "_waiting_checks"
FILE = ("check_now", "check", "check_once")     # (kind, app, file id)
TITLE = ("survey_now", "survey_item")           # (kind, app, item id)
KINDS = FILE + TITLE


def save(lanes):
    """lanes: {lane: [job, ...]}, in the order they'd run."""
    settings.set(KEY, {lane: [list(job) for job in jobs] for lane, jobs in lanes.items() if jobs})


def load():
    """[(lane, job)] as they were left, without what Sonarr or Radarr has dropped meanwhile."""
    said = settings.get(KEY)
    if not isinstance(said, dict):
        return []
    files = {(r["app"], r["file_id"]) for r in db.q("SELECT app, file_id FROM files")}
    titles = {(r["app"], r["item_id"]) for r in db.q("SELECT app, item_id FROM items")}
    out = []
    for lane, jobs in said.items():
        for job in jobs if isinstance(jobs, list) else []:
            if isinstance(job, list) and len(job) == 3 and all(isinstance(x, (str, int)) for x in job) and \
                    tuple(job[1:]) in (files if job[0] in FILE else titles if job[0] in TITLE else ()):
                out.append((lane, tuple(job)))
    return out
