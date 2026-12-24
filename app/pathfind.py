"""Work out path mappings automatically.

Sonarr says a show lives at e.g. /tv/Breaking Bad, but inside Subarr the share is mounted at /media.
For each Sonarr/Radarr root folder that Subarr can't see, look for the show folders under the folders that
*are* mounted in this container, and if several shows agree on where that root is, add the mapping.
"""
import logging
import os

from . import db, settings
from .words import say

log = logging.getLogger("subarr.pathfind")

SYSTEM = {"proc", "sys", "dev", "run", "etc", "usr", "bin", "sbin", "lib", "lib32", "lib64", "libx32", "boot",
          "var", "tmp", "opt", "root", "home", "srv", "app", "config", "lost+found", "snap"}
MAX_DIRS = 40000


def search_roots():
    env = os.environ.get("SUBARR_SEARCH_ROOTS")
    if env:
        return [p for p in env.split(":") if os.path.isdir(p)]
    out = []
    try:
        for name in sorted(os.listdir("/")):
            p = "/" + name
            if name not in SYSTEM and not name.startswith(".") and os.path.isdir(p) and not os.path.islink(p):
                out.append(p)
    except OSError:
        pass
    return out


def find_dirs(names, roots, depth=5):
    """{folder name: [paths]} for folders with one of these names, searching breadth-first."""
    found = {n: [] for n in names}
    todo = [(r, 0) for r in roots]
    seen = 0
    while todo and seen < MAX_DIRS:
        path, d = todo.pop(0)
        try:
            entries = os.scandir(path)
        except OSError:
            continue
        with entries:
            for e in entries:
                if not e.is_dir(follow_symlinks=False) or e.name.startswith("."):
                    continue
                seen += 1
                if e.name in found:
                    found[e.name].append(e.path)
                elif d + 1 < depth:
                    todo.append((e.path, d + 1))
    return found


def same_name(path):
    """The one mounted folder with the same name as this one of Sonarr's or Radarr's, or None. Only a suggestion."""
    name = os.path.basename(path.rstrip("/"))
    hits = find_dirs({name}, search_roots(), depth=3)[name] if name else []
    return hits[0] if len(hits) == 1 else None


def auto_map(app):
    """Add mappings for roots Subarr can't see at all. Returns the list of (arr_root, local_root) added.

    A title without a folder says nothing about the root: it may just not be downloaded yet. So a root is only looked for when
    none of its titles is in sight, the root folder itself isn't there either (an empty one is storage that's away), and
    nobody has said yet where it is."""
    roots_of = {}
    for i in db.q("SELECT path FROM items WHERE app=? AND path IS NOT NULL AND path!=''", (app,)):
        root, name = os.path.split(i["path"].rstrip("/"))
        if name:
            roots_of.setdefault(root, []).append(name)
    missing = {}
    for root, names in roots_of.items():
        if any(root == a or root.startswith(a + "/") for a, _ in settings.path_mappings()):
            doubt(app, root, names)
        elif not os.path.isdir(root) and not any(os.path.isdir(f"{root}/{n}") for n in names):
            missing[root] = names
    if not missing:
        return []
    roots = search_roots()
    added = []
    for root, names in missing.items():
        sample = names[:8]
        hits = find_dirs(set(sample), roots)
        votes = {}
        for n in sample:
            for h in hits.get(n, []):
                base = os.path.dirname(h)
                votes[base] = votes.get(base, 0) + 1
        if not votes:
            continue
        best = max(votes, key=votes.get)
        need = min(2, len(sample))
        if votes[best] < need or sum(1 for v in votes.values() if v == votes[best]) > 1:
            continue  # not sure: leave it for the person
        lines = (settings.get("path_mappings") or "").splitlines()
        lines.append(f"{root}={best}")
        settings.set("path_mappings", "\n".join(ln for ln in lines if ln.strip()))
        added.append((root, best))
        db.log("info", "Path mapping added automatically",
               f"{app.title()} keeps files under {root}; in Napisync that's {best} "
               f"({votes[best]} of {len(sample)} folders checked were found there). Change it in Settings if wrong.")
        log.info("auto path mapping %s=%s", root, best)
    return added


def doubt(app, root, names):
    """A mapping that leads away from folders that are in place without it (up to 0.9.0 one could be added by mistake).
    It's yours to change, so this only says so, once."""
    there, mapped = sum(os.path.isdir(f"{root}/{n}") for n in names), settings.map_path(root)
    line, told = f"{root}={mapped}", settings.get("_mapping_doubts") or []
    if there and there > sum(os.path.isdir(f"{mapped}/{n}") for n in names) and line not in told:
        settings.set("_mapping_doubts", [*told, line])
        db.log("error", say("A path mapping looks wrong"), say("{app} keeps files under {root}, and Napisync has {there} of those folders in that very place. But the mapping {line} sends it elsewhere. Remove that line in Settings if it isn't yours.", app=app.title(), root=root, there=there, line=line))
