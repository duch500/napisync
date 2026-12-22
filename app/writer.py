"""Writing subtitles next to videos, with every replaced file kept for undo.

Originals go to a hidden `.subarr-backup` folder next to the video (a rename on the same disk, nothing copied),
and are deleted after the backup period. Restore puts them back exactly.
"""
import json
import logging
import os
import shutil
import threading
import time
from contextlib import contextmanager

from . import db, features, languages, media, peer, settings

log = logging.getLogger("subarr.writer")
BACKUP_DIR = ".subarr-backup"
_undo = threading.local()


@contextmanager
def undoing():
    """Putting originals back is allowed in dry run too: a Restore you clicked, or a job that was interrupted."""
    before = getattr(_undo, "on", False)
    _undo.on = True
    try:
        yield
    finally:
        _undo.on = before


def _note(folder):
    """Remember what this backup folder holds, so the Settings page needn't wake the disks to show it."""
    known = settings.get("_backup_sizes") or {}
    v = [0, 0, 0, 0]
    try:
        names = os.listdir(folder)
    except OSError:
        names = []
    for name in names:
        try:
            size = os.path.getsize(os.path.join(folder, name))
        except OSError:
            continue
        k = 0 if name.lower().endswith(VIDEO_EXT) else 2
        v[k] += 1
        v[k + 1] += size
    known.pop(folder, None)
    if any(v):
        known[folder] = v
    settings.set("_backup_sizes", known)


def guard(what):
    """Every function here that changes the library calls this first."""
    if not getattr(_undo, "on", False):
        settings.guard_dry_run(what)


def target_path(video, lang, ext):
    """Show.en.srt: the name Bazarr, Plex, Jellyfin and Emby all read the language from. (An extra word, as in
    Show.en.subarr.srt, makes Bazarr think the subtitle is missing and download another one.)"""
    stem = os.path.splitext(video)[0]
    return ".".join([stem, languages.file_code(lang), ext])


def writable(path):
    d = os.path.dirname(path) or "."
    return os.path.isdir(d) and os.access(d, os.W_OK)


def backup(path):
    """Move a file into the backup folder next to it. Returns the backup path."""
    guard("przeniesienie pliku do kopii")
    folder = os.path.join(os.path.dirname(path), BACKUP_DIR)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, f"{time.strftime('%Y%m%d-%H%M%S')}.{os.path.basename(path)}")
    os.replace(path, dest)
    _note(folder)
    return dest


def keep_copy(path):
    """Copy a file into the backup folder (for when something else is about to delete it)."""
    guard("kopia pliku")
    folder = os.path.join(os.path.dirname(path), BACKUP_DIR)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, f"{time.strftime('%Y%m%d-%H%M%S')}.{os.path.basename(path)}")
    shutil.copy2(path, dest)
    _note(folder)
    return dest


def record(app, item_id, file_id, kind, path, moved, extra=None):
    """Log a change made outside save() so Restore can undo it."""
    return db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, backup_path, extra) VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), app, item_id, file_id, kind, path, None, json.dumps({**(extra or {}), "moved": moved})))


def delete(path):
    guard("usunięcie pliku napisów")
    os.remove(path)


def put_back(bak, path):
    """A kept original returns to its place."""
    guard("przywrócenie pliku")
    os.replace(bak, path)
    _note(os.path.dirname(bak))


def rename(old, new):
    guard("zmiana nazwy pliku napisów")
    os.rename(old, new)


def write_text(path, text):
    guard("zapis napisów")
    tmp = path + ".subarr-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def save(app, item_id, file_id, kind, path, text, replace=(), extra=None):
    """Write `text` to `path`. Files in `replace` (and an existing file at `path`) are backed up first.

    Returns the change id."""
    moved = []
    for p in dict.fromkeys(list(replace) + [path]):
        if p and os.path.isfile(p):
            moved.append([p, backup(p)])
    try:
        write_text(path, text)
    except OSError:
        for orig, bak in moved:  # put things back the way they were
            os.replace(bak, orig)
        raise
    return db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, backup_path, extra) VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), app, item_id, file_id, kind, path, None,
                 json.dumps({**(extra or {}), "moved": moved})))


def remove_embedded(app, item_id, file_id, video, sub_n):
    """Remux the video without one subtitle track, or a list of them. Original kept in the backup folder."""
    guard("zmiana pliku wideo")
    if not features.REMOVE_TRACKS:
        raise RuntimeError("usuwanie ścieżek z wideo jest wyłączone")
    st = os.stat(video)
    if st.st_nlink > 1:
        raise RuntimeError("the file is hardlinked (probably still seeding), so it wasn't rewritten")
    with peer.file_lock(app, file_id):  # Dubbarr may want to rewrite this video too: take turns
        return _remove_embedded(app, item_id, file_id, video, sub_n)


def _remove_embedded(app, item_id, file_id, video, sub_n):
    before = media.probe(video)
    tmp = os.path.join(os.path.dirname(video), "." + os.path.basename(video) + ".subarr-tmp" +
                       os.path.splitext(video)[1])
    try:
        media.remove_sub_track(video, sub_n, tmp)
        after = media.probe(tmp)
        gone = 1 if isinstance(sub_n, int) else len(set(sub_n))
        if not after or len(after["audio"]) != len(before["audio"]) or len(after["subs"]) != len(before["subs"]) - gone \
                or abs(after["duration"] - before["duration"]) > 1.5:
            raise RuntimeError("the remuxed file didn't check out (tracks or length changed)")
        bak = backup(video)
        os.replace(tmp, video)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, backup_path, extra) VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), app, item_id, file_id, "remove_embedded", video, bak,
                 json.dumps({"moved": [[video, bak]], "track": sub_n})))


def remove_sidecar(app, item_id, file_id, path, why=""):
    """Move a subtitle file next to the video into the backup folder (Restore puts it back)."""
    bak = backup(path)
    return record(app, item_id, file_id, "remove_sidecar", path, [[path, bak]], {"why": why})


def restore(change_id):
    """Undo a change: remove what Subarr wrote and put the originals back."""
    guard("przywrócenie oryginału")
    ch = db.q1("SELECT * FROM changes WHERE id=?", (change_id,))
    if not ch or ch["status"] != "active":
        raise RuntimeError("nothing to restore")
    extra = db.jload(ch["extra"], {}) or {}
    moved = extra.get("moved") or []
    missing = [bak for _, bak in moved if not os.path.isfile(bak)]
    if missing:
        raise RuntimeError("the kept original is gone (backup period over?)")
    if ch["kind"] != "remove_embedded" and ch["path"] and os.path.isfile(ch["path"]):
        if ch["path"] not in [o for o, _ in moved]:
            os.remove(ch["path"])
    for orig, bak in moved:
        os.replace(bak, orig)
        _note(os.path.dirname(bak))
    db.x("UPDATE changes SET status='restored' WHERE id=?", (change_id,))
    return ch


def cleanup(days, video_days=None):
    """Delete originals older than the backup period (original videos: their own, shorter period)."""
    if settings.get("dry_run"):
        return 0
    cutoff = time.time() - days * 86400
    vcut = time.time() - (video_days if video_days is not None else days) * 86400
    n = 0
    for ch in db.q("SELECT * FROM changes WHERE status='active' AND ((kind!='remove_embedded' AND ts<?) OR "
                   "(kind='remove_embedded' AND ts<?))", (cutoff, vcut)):
        for _, bak in (db.jload(ch["extra"], {}) or {}).get("moved") or []:
            try:
                if os.path.isfile(bak):
                    os.remove(bak)
                    n += 1
                folder = os.path.dirname(bak)
                _note(folder)
                if os.path.isdir(folder) and not os.listdir(folder):
                    shutil.rmtree(folder, ignore_errors=True)
            except OSError as e:
                log.warning("couldn't remove %s: %s", bak, e)
        db.x("UPDATE changes SET status='expired' WHERE id=?", (ch["id"],))
    return n


VIDEO_EXT = (".mkv", ".mp4", ".m4v", ".avi", ".ts", ".m2ts", ".mov", ".wmv", ".webm")


def backup_folders():
    """Every .subarr-backup folder: next to the files Subarr knows, and wherever a change put one."""
    dirs = set()
    for r in db.q("SELECT DISTINCT path FROM files"):
        dirs.add(os.path.join(os.path.dirname(settings.map_path(r["path"])), BACKUP_DIR))
    for ch in db.q("SELECT extra FROM changes WHERE status='active'"):
        for _, bak in (db.jload(ch["extra"], {}) or {}).get("moved") or []:
            dirs.add(os.path.dirname(bak))
    return sorted(d for d in dirs if os.path.isdir(d))


def backup_usage():
    """{videos: {n, bytes}, subtitles: {n, bytes}, folders}, from the database: opening a page never wakes the disks."""
    rows = list((settings.get("_backup_sizes") or {}).values())
    total = [sum(r[i] for r in rows) for i in range(4)]
    return {"videos": {"n": total[0], "bytes": total[1]}, "subtitles": {"n": total[2], "bytes": total[3]},
            "folders": len(rows)}


def clear_backups(videos_only=False):
    """Delete backups now (the "Clear backups" button). Restore no longer works for what's deleted.
    Returns (files, bytes) deleted."""
    guard("usunięcie kopii")
    n = size = 0
    for d in backup_folders():
        for name in os.listdir(d):
            if videos_only and not name.lower().endswith(VIDEO_EXT):
                continue
            p = os.path.join(d, name)
            try:
                if os.path.isfile(p):
                    size += os.path.getsize(p)
                    os.remove(p)
                    n += 1
            except OSError as e:
                log.warning("couldn't delete %s: %s", p, e)
        try:
            if not os.listdir(d):
                os.rmdir(d)
        except OSError:
            pass
        _note(d)
    q = "UPDATE changes SET status='expired' WHERE status='active'"
    db.x(q + (" AND kind='remove_embedded'" if videos_only else ""))
    return n, size
