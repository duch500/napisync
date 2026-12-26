"""Every change to the library goes through here: written safely, with the original kept, and undoable.

Subtitle originals are kept in the app's own folder (originals/<change id>/), on another disk than the library, until you
delete them. A change goes: copy and its checksum, a note in the database ("pending"), the new file under a hidden name
next to the film, one more look whether the old file is still the one that was measured, then an atomic switch. So a film
has its old subtitle or the new one at every moment, and recover() can finish or take back a change that was cut short.

A video is changed in one case only: you clicked to have the closed captions taken out (strip_cc). The original goes to
`.subarr-backup` next to it and stays until you say it may go.
"""
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import stat
import threading
import time
from contextlib import contextmanager

from . import cc, db, features, history, i18n, languages, library, media, peer, settings, subs
from .words import say

log = logging.getLogger("subarr.writer")
BACKUP_DIR = ".subarr-backup"
MAX_BYTES = 200 * 1024 * 1024      # nothing bigger is read into memory
_undo = threading.local()
REJECTED_DAYS, REJECTED_BYTES = 30, 200 * 1024 * 1024      # how long and how much of what came through Bazarr and was no good is kept
LATE_LIMIT = 24 * 3600     # seconds after which an order to Bazarr is taken for dead
SAME_TEXT = ("retime", "clean", "manual")      # changes that mustn't add or lose a single word


STALE = say("The file has changed in the meantime, so nothing was saved. Try again.")


class Changed(RuntimeError):
    """The file isn't the one that was measured any more. Nothing was written."""


class TextLost(RuntimeError):
    """The new file wouldn't have everything the old one says. Nothing was written."""


class CantCut(RuntimeError):
    """The captions weren't taken out, and the film is as it was; the message says why."""


class CantRestore(RuntimeError):
    """This change can't be undone; the message says why."""


class ChangedSince(CantRestore):
    """Somebody else changed the file after Napisync did: undoing needs your word for it."""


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


def fixed_path(video, lang, ext):
    """For a corrected copy of a track inside the video: a name of its own, so players show which one is which.
    The name is in the language of the pages; a copy that is already there keeps the name it has."""
    made = []
    for code in dict.fromkeys((i18n.ui(), *i18n.UI)):
        with i18n.using(code):
            made.append(".".join([os.path.splitext(video)[0], i18n.t("Corrected by Napisync"), languages.file_code(lang), ext]))
    return next((p for p in made if os.path.lexists(p)), made[0])


OFF_LIMITS = ("/etc", "/proc", "/sys", "/dev", "/boot", "/usr", "/bin", "/sbin", "/lib")


def in_library(path):
    """Raises unless this can be a place in the library. Paths come from Sonarr and Radarr, and somebody else may put links into
    the folders. A folder of the library that is itself a link is fine, as long as it doesn't lead to the program's own files."""
    folder = os.path.realpath(os.path.dirname(path) or ".")
    own = [os.path.realpath(p) for p in (db.CONFIG_DIR, os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *OFF_LIMITS)]
    if ".." in path.split("/") or any(folder == p or folder.startswith(p + os.sep) for p in own):
        raise RuntimeError(say("{basename} isn't in the library, so it stays as it is", basename=os.path.basename(path)))


def backups_of(folder):
    """The backup folder of a film's folder. Raises when it's a link: what is behind it isn't Napisync's."""
    path = os.path.join(folder, BACKUP_DIR)
    if os.path.islink(path):
        raise CantCut(say("The {x} folder next to the video is a symbolic link, so nothing was changed.", x=BACKUP_DIR))
    return path


def writable(path):
    d = os.path.dirname(path) or "."
    return os.path.isdir(d) and os.access(d, os.W_OK)


# ------------------------------------------------------------------ the pieces of a safe change

def sha(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def _read(path):
    """The file's bytes, None if there's no such file (in a folder that is there)."""
    if os.path.islink(path):
        raise RuntimeError(say("{basename} is a symbolic link, so it stays as it is", basename=os.path.basename(path)))
    try:
        with subs.ordinary(path) as f:
            if os.fstat(f.fileno()).st_size > MAX_BYTES:
                raise RuntimeError(say("{basename} is too big for subtitles, so it stays as it is", basename=os.path.basename(path)))
            return f.read()
    except subs.Unsure as e:
        raise RuntimeError(f"{os.path.basename(path)}: {e}") from None
    except FileNotFoundError:
        if not os.path.isdir(os.path.dirname(path) or "."):
            raise
        return None


def same_text(old, new, path, lang=None):
    """Raises TextLost unless a re-timed or cleaned file says exactly what the old one did. old: bytes or text."""
    fmt = subs.fmt_of(path)
    try:
        old = old if isinstance(old, str) else subs.decode(old, lang)
        was, now = subs.parse(old, fmt), subs.parse(new, fmt)
    except subs.Unsure as e:
        raise TextLost(say("Nothing was saved: {x}.", x=e)) from None
    if was.unread:
        raise TextLost(say("Nothing was saved: the times of {unread} lines in the file can't be read, so their text would be lost. Correct the file or choose other subtitles.", unread=was.unread))
    a, b = subs.words(old, fmt), subs.words(new, fmt)
    if a != b or len(was.cues) != len(now.cues):
        some = ", ".join(w[:30] for w in list((a - b) or (b - a))[:5])
        n = {"cues": len(was.cues), "cues2": len(now.cues)}
        raise TextLost(say("Nothing was saved: the text after the fix differs from the original (lines: {cues} and {cues2}; words: {some}).", some=some, **n) if some else
                       say("Nothing was saved: the text after the fix differs from the original (lines: {cues} and {cues2}).", **n))


def _sync_folder(folder):
    if os.name == "posix":
        try:                 # some network shares can't: the switch itself is atomic all the same, and it's done by now
            fd = os.open(folder, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)


def _fresh(path):
    """A new file to write into. Whatever has this name goes away first; a link is never followed."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0), 0o666), "wb")


def _write_through(path, data):
    with _fresh(path) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    with open(path, "rb") as f:
        if f.read() != data:
            raise OSError(say("the saved file differs from what should be in it"))


def _tmp(cid, path):
    return os.path.join(os.path.dirname(path), f".napisync-{cid}.tmp")


def _unlink(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _gone(path):
    """Like _unlink, but a file that couldn't be deleted is an error: something still has to see to it."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        try:
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):       # a read-only disk complains also about a file that isn't there
            return
        except OSError:       # a disk that doesn't answer is no "it isn't there"
            pass
        raise e


def _switch(cid, path, data, before):
    """path becomes `data` (None: it goes away), if it still is what it was: `before`, a checksum."""
    in_library(path)
    if data is None:
        if sha(_read(path)) != before:
            raise Changed(path)
        os.remove(path)
        return
    tmp = _tmp(cid, path)
    try:
        _write_through(tmp, data)
        try:
            os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode))
        except OSError:
            pass
        if sha(_read(path)) != before:
            raise Changed(path)
        if before is None:
            _place(tmp, path)
        else:
            os.replace(tmp, path)
    except BaseException:
        _unlink(tmp)
        raise
    _sync_folder(os.path.dirname(path))


def _place(tmp, path):
    """The new file gets its name, unless somebody else's file has got it in this very moment."""
    try:
        os.link(tmp, path)
    except OSError as e:
        there = os.path.lexists(path)
        if not (there and os.path.samefile(tmp, path)):       # a network share can do it and lose the answer
            if there or isinstance(e, FileExistsError):
                raise Changed(path) from None
            os.replace(tmp, path)          # no hardlinks on this disk
            return
    _unlink(tmp)


def originals():
    return os.path.join(db.CONFIG_DIR, "originals")


def rejected():
    return os.path.join(db.CONFIG_DIR, "rejected")


def _short(name, most=200):
    """The end of a file name, so that something can still be put before it: a disk takes 255 bytes at most."""
    while len(name.encode(errors="surrogateescape")) > most:
        name = name[1:]
    return name


def prune_rejected():
    """Drop what's older than REJECTED_DAYS, and the oldest beyond REJECTED_BYTES."""
    there = sorted(((os.path.getmtime(p), size, p) for p, size in _files_in(rejected())), reverse=True)
    room = REJECTED_BYTES
    for when, size, p in there:
        room -= size
        if room < 0 or time.time() - when > 86400 * REJECTED_DAYS:
            _unlink(p)
            _rmdir(os.path.dirname(p))


def _rmdir(folder):
    try:
        os.rmdir(folder)
    except OSError:
        pass


def _keep(cid, before):
    """Copy what's there now to the app's own folder. {path: copy, or None where there was no file}"""
    folder, out = os.path.join(originals(), str(cid)), {}
    for n, (path, data) in enumerate(before.items()):
        out[path] = None
        if data is not None:
            os.makedirs(folder, exist_ok=True)
            out[path] = os.path.join(folder, f"{n}.{_short(os.path.basename(path))}")
            _write_through(out[path], data)
    if os.path.isdir(folder):
        _sync_folder(folder)
    return out


def _tell(at, spare, rows):
    """Copies of other versions that no undoing would bring back: where they are goes into Activity. Returns them."""
    used = {copy for _, copy, *_ in rows}
    left = [[p, copy, mark] for p, copy, mark in spare if copy not in used and _now(p) != mark]
    for p, copy, _ in left:
        db.log("info", say("Another version of the subtitles was kept"),
               say("{name} was saved by somebody else, or left unfinished by Bazarr, while Napisync was replacing subtitles. The copy: {copy}",
                   name=os.path.basename(p), copy=copy), *at)
    return {"spare": left} if left else {}


def _forget(cid):
    """A change that never happened. If some other version of a file gave way meanwhile, that is what can be undone."""
    ch = db.q1("SELECT * FROM changes WHERE id=? AND status='pending'", (cid,)) or {}
    extra = db.jload(ch.get("extra"), {}) or {}
    for p, *_ in extra.get("files") or []:
        _gone(_tmp(cid, p))         # can't be deleted now? Then this change isn't over: recover() comes back to it
    spare = extra.get("spare") or []
    last = {p: [p, copy, mark, _now(p)] for p, copy, mark in spare if os.path.isfile(copy)}
    rows = [r for r in last.values() if r[2] != r[3]]
    if rows:
        _describe(cid, rows, _tell((ch["app"], ch["item_id"], ch["file_id"]), spare, rows))
        db.x("UPDATE changes SET status='active', path=? WHERE id=?", (rows[0][0], cid))
        return
    shutil.rmtree(os.path.join(originals(), str(cid)), ignore_errors=True)
    db.x("DELETE FROM changes WHERE id=? AND status='pending'", (cid,))


def _open_change(app, item_id, file_id, kind, path, lang=None, batch=None, undo_of=None):
    """Its number is the name of the folder with its originals. After an older copy of the database was put back, the numbers
    of later changes would come round again, and so would their folders: those are skipped."""
    last = (db.q1("SELECT seq FROM sqlite_sequence WHERE name='changes'") or {"seq": 0})["seq"]
    try:
        taken = max((int(n) for n in os.listdir(originals()) if n.isascii() and n.isdecimal() and len(n) < 16), default=0)
    except FileNotFoundError:
        taken = 0
    return db.x("INSERT INTO changes (id, ts, app, item_id, file_id, kind, path, lang, batch, undo_of, status) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,'pending')",
                (taken + 1 if taken > last else None, time.time(), app, item_id, file_id, kind, path, lang, batch, undo_of))


def _describe(cid, rows, extra=None):
    """rows: [path, copy, checksum before, checksum after]; no file: None. The film's own path is noted with them: after a
    renaming it tells which part of their names was the film's (see _follow)."""
    ch = db.q1("SELECT app, file_id, extra FROM changes WHERE id=?", (cid,)) or {}
    film = (db.jload(ch.get("extra"), {}) or {}).get("film")
    if not film and ch:
        f = db.q1("SELECT path FROM files WHERE app=? AND file_id=?", (ch["app"], ch["file_id"]))
        film = settings.map_path(f["path"]) if f and f["path"] else None
    db.x("UPDATE changes SET extra=? WHERE id=?", (json.dumps(
        {**({"film": film} if film else {}), **(extra or {}), "files": rows, "moved": [[p, bak] for p, bak, _, _ in rows if bak]}), cid))


def _now(path):
    """The checksum of what's there; None also when the folder itself is gone. Only for when the library is known to be there."""
    try:
        return sha(_read(path))
    except FileNotFoundError:
        return None


def _kept(bak, checksum):
    """The bytes of a kept original, proven to be the right ones."""
    try:
        with open(bak, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        raise CantRestore(say("The backup of the original is gone.")) from None
    if sha(data) != checksum:
        raise CantRestore(say("The backup of the original is damaged (different checksum), so nothing was changed."))
    return data


def _take_back(cid, tried, before, files, refused):
    """After an error: every file as it was, by looking at it. An error doesn't mean that nothing happened: a network share can
    do what it was told and lose the answer. refused: the last one was somebody else's by then and wasn't touched.
    Raises when that can't be brought about, and then the copies have to stay."""
    for n, p in enumerate(reversed(tried)):
        now = sha(_read(p))
        if now == sha(before[p]) or (refused and n == 0):
            continue
        if now != sha(files[p]):
            raise Changed(p)
        _switch(cid, p, before[p], now)


def _apply(app, item_id, file_id, kind, path, files, extra=None, expect=None, was=None, **row):
    """files: {path: new bytes, or None to remove it}. expect: {path: checksum it was measured with, None: no file}.
    was: the old text, when it isn't a file (a track inside the video). All of it happens, or nothing. Returns the id."""
    guard(say("saving subtitles"))
    before = {p: _read(p) for p in files}
    for p, want in (expect or {}).items():
        if sha(before.get(p)) != want:
            raise Changed(p)
    if kind in SAME_TEXT:
        same_text(before.get(path) if was is None else was, files[path].decode("utf-8"), path, row.get("lang"))
    view = history.preview(before.get(path) if was is None else was, files.get(path), path, row.get("lang"))
    cid, tried = _open_change(app, item_id, file_id, kind, path, **row), []
    try:
        copies = _keep(cid, before)
        rows = [[p, copies[p], sha(before[p]), sha(new)] for p, new in files.items()]
        _describe(cid, rows, {**(extra or {}), "preview": view})
        for p in sorted(files, key=lambda p: files[p] is None):      # write first, remove after
            if files[p] != before[p]:
                guard(say("saving subtitles"))       # switched on a moment ago?
                tried.append(p)
                _switch(cid, p, files[p], sha(before[p]))
        db.x("UPDATE changes SET status='active' WHERE id=?", (cid,))
    except BaseException as why:
        try:
            _take_back(cid, tried, before, files, isinstance(why, Changed))
            _forget(cid)
        except (OSError, RuntimeError) as e:      # the library went away: recover() sees to it when it's back
            log.warning("change %s stays unfinished: %s", cid, e)
        raise
    return cid


def recover():
    """Changes that were cut short (power, a killed container, the NAS): finish them or take them back."""
    for ch in db.q("SELECT * FROM changes WHERE status='pending' ORDER BY id DESC"):
        extra = db.jload(ch["extra"], {}) or {}
        rows = extra.get("files") or []
        if extra.get("order"):
            continue          # Bazarr may still bring its file: see settle_late()
        try:
            if ch["kind"] == "strip_cc":
                with undoing():
                    _settle_cut(ch, extra)
                continue
            if not all(os.path.isdir(os.path.dirname(p)) for p, *_ in rows):
                continue      # that folder isn't there now: later
            with undoing():
                for p, *_ in rows:
                    _gone(_tmp(ch["id"], p))
                now = {p: sha(_read(p)) for p, *_ in rows}
                if not rows or any(now[p] != after for p, _, _, after in rows):
                    for p, bak, was, after in rows:
                        if was != now[p] and (now[p] is None or now[p] == after):
                            _switch(ch["id"], p, _kept(bak, was) if bak else None, now[p])
                    now = {p: sha(_read(p)) for p, *_ in rows}
                    if all(now[p] == was for p, _, was, _ in rows):
                        _forget(ch["id"])
                        log.info("change %s was cut short: taken back", ch["id"])
                        continue
                    # somebody else's version is there by now: it stays, and the original can still be put back
                    _describe(ch["id"], [[p, bak, was, now[p]] for p, bak, was, _ in rows], extra)
            db.x("UPDATE changes SET status='active' WHERE id=?", (ch["id"],))
            _tell((ch["app"], ch["item_id"], ch["file_id"]), extra.get("spare") or [], rows)
            log.info("change %s was cut short: it's complete", ch["id"])
        except (OSError, RuntimeError) as e:
            log.warning("couldn't settle change %s yet: %s", ch["id"], e)


# ------------------------------------------------------------------ changes

def save(app, item_id, file_id, kind, path, text, replace=(), extra=None, **kw):
    """Write `text` to `path`; files in `replace` go away. Their originals are kept. Returns the change id."""
    files = {path: text.encode("utf-8")}
    files.update({p: None for p in replace if p and p != path and os.path.isfile(p)})
    return _apply(app, item_id, file_id, kind, path, files, extra, **kw)


def put_back(app, item_id, file_id, path, data, lang, expect, detail):
    """The good version of guarded subtitles, byte for byte, instead of what another program put there. expect: checksum of that, None: no file."""
    in_library(path)
    return _apply(app, item_id, file_id, "guard", path, {path: data}, {"lang": lang, "detail": detail}, expect={path: expect}, lang=lang)


def remove_sidecar(app, item_id, file_id, path, why="", **kw):
    """Take a subtitle file away from the video (Restore puts it back)."""
    return _apply(app, item_id, file_id, "remove_sidecar", path, {path: None}, {"why": why}, **kw)


class Swap:
    """While Bazarr changes the files itself: copies of all of them first, then finish() or cancel().

    Bazarr takes its time, and it isn't alone in the folder: its own search, an import or you may save a file meanwhile.
    Only what surely came from the order (`theirs`) may go without a copy. The copy of what was here first (`before`) is
    never given up for another one; every other version that has to give way gets a copy of its own (`spare`)."""

    def __init__(self, app, item_id, file_id, kind, paths, lang=None):
        guard(say("replacing subtitles"))
        self.at = (app, item_id, file_id)
        self.order = None      # what Bazarr was asked for and hasn't finished yet
        self.new = []          # files that came from it
        self.theirs = {}       # {path: checksum} of what the order brought, as it was then
        self.failed = {}       # the same, of what was there after an order that failed: half a file of Bazarr's, or somebody's
        self.spare = []        # [path, copy, checksum] of the other versions there have been
        self.refused = {}      # {checksum: copy} of what came through Bazarr and was no good
        self.lang = lang
        self.before = {p: _read(p) for p in paths}
        self.back = dict(self.before)       # what cancel() brings back: the same, or what somebody saved between two orders
        self.seen = {p: sha(d) for p, d in self.before.items()}       # as the last order left them
        self.cid = _open_change(app, item_id, file_id, kind, next(iter(paths), None), lang)
        try:
            self.copies = _keep(self.cid, self.before)
            self._note()
        except BaseException:
            shutil.rmtree(os.path.join(originals(), str(self.cid)), ignore_errors=True)
            _forget(self.cid)
            raise

    def _note(self):
        _describe(self.cid, [[p, self.copies[p], sha(d), "?"] for p, d in self.before.items()] + [[p, None, None, "?"] for p in self.new if p not in self.before],
                  {**({"order": self.order} if self.order else {}), **({"spare": self.spare} if self.spare else {})})

    def _brought(self, path, data):
        return data is not None and self.theirs.get(path) == sha(data)

    def _copy(self, path, data):
        folder, n = os.path.join(originals(), str(self.cid)), len(self.before)
        os.makedirs(folder, exist_ok=True)
        while os.path.exists(copy := os.path.join(folder, f"{n}.{_short(os.path.basename(path))}")):
            n += 1
        _write_through(copy, data)
        _sync_folder(folder)
        return copy

    def _spare(self, path, data):
        """The copy of a version that has to give way, written down before it does."""
        for p, copy, mark in self.spare:
            if p == path and mark == sha(data):
                return copy
        self.spare.append([path, self._copy(path, data), sha(data)])
        self._note()
        return self.spare[-1][1]

    def _refuse(self, path, data):
        """What came through Bazarr and has to go is copied first: somebody may have saved a file under the very same name just
        then, and there's no telling them apart. Nothing to undo, only a folder where it can be found for a while."""
        mark = sha(data)
        if mark in self.refused or mark in map(sha, (*self.before.values(), *self.back.values())):
            return
        folder = os.path.join(rejected(), str(self.cid))
        os.makedirs(folder, exist_ok=True)
        copy = os.path.join(folder, f"{len(self.refused)}-{secrets.token_hex(4)}.{_short(os.path.basename(path))}")
        _write_through(copy, data)
        self.refused[mark] = copy

    def _tell_refused(self):
        if self.refused:
            db.log("info", say("Rejected subtitles are kept for {n} days", n=REJECTED_DAYS),
                   say("Files that came through Bazarr and didn't fit: {n}. If one of them was yours, it's in {folder}", n=len(self.refused),
                       folder=os.path.join(rejected(), str(self.cid))), *self.at)
            self.refused = {}

    def protect(self, there):
        """Before the next order, which may overwrite them: copies of what isn't surely Bazarr's and has none yet. Did it change
        since the last order ended? Then somebody saved it, and that's what comes back if nothing better is found."""
        for p in there:
            data = _read(p)
            if data and self._brought(p, data):
                self._refuse(p, data)
            if not data or data in (self.before.get(p), self.back.get(p)) or self._brought(p, data):
                continue
            saved = self.seen.get(p) != sha(data)
            if saved and p not in self.before:
                self.copies[p] = self._copy(p, data)
                self.before[p] = data
                self._note()
            else:
                self._spare(p, data)
            if saved:
                self.back[p] = data

    def unaccounted(self, there):
        """The order ended, but nobody looked at what it brought: files that changed and may be Bazarr's or anybody's."""
        new = [p for p in there if _read(p) != self.before.get(p) and not self._brought(p, _read(p))]
        self.arrived(new, new, failed=True)

    def ordered(self, order):
        """Written down before Bazarr is asked: whatever happens to Napisync, the copies stay until the file is accounted for."""
        self.order = order
        self._note()

    def arrived(self, new=(), sure=(), failed=False, unsure=()):
        """Bazarr is done. new: the files that appeared or changed meanwhile; sure: those of them that must be the ones it was
        asked for. failed: it says it couldn't do it. unsure: one of these is Bazarr's, but which?"""
        self.order = None
        (self.failed if failed else self.theirs).update({p: sha(_read(p)) for p in sure})
        self.failed.update({p: sha(_read(p)) for p in unsure if p in self.before})
        self.new = list(dict.fromkeys([*(p for p in self.new if os.path.isfile(p)), *(p for p in new if p not in self.before)]))
        self.seen = {p: sha(_read(p)) for p in (*self.before, *self.new, *new)}
        self._note()

    def drop(self, path):
        """A candidate that's no good. What was there before stays until something better is in place."""
        guard(say("deleting a subtitle file"))
        if path not in self.before and os.path.isfile(path) and self._brought(path, data := _read(path)):
            self._refuse(path, data)
            os.remove(path)

    def _other_versions(self, rows):
        return _tell(self.at, self.spare, rows)

    def finish(self, path, text=None, gone=(), extra=None, measured=None):
        """Keep `path` (rewritten as `text`), without the files in `gone`. measured: the checksum it was measured with.
        Returns the change id."""
        guard(say("saving subtitles"))
        data = _read(path)
        if measured and sha(data) != measured:
            raise Changed(path)
        if text is not None:
            same_text(data, text, path, (extra or {}).get("lang"))
            _switch(self.cid, path, text.encode("utf-8"), sha(data))
        for p in gone:
            if p != path and os.path.isfile(p) and _read(p) == self.before.get(p):       # there's a copy of exactly this
                os.remove(p)
        rows, spent = [], []
        for p in dict.fromkeys([*self.before, path, *self.new]):
            old, new = self.before.get(p), _read(p)
            if p not in self.before and p != path and not self._brought(p, new):
                if new and self.failed.get(p) == sha(new):       # half a file, most likely: players would take it for a good one
                    self._spare(p, new)
                    _switch(self.cid, p, None, sha(new))
                continue          # not ours to undo
            if old != new:
                rows.append([p, self.copies.get(p), sha(old), sha(new)])
            elif self.copies.get(p):
                spent.append(self.copies[p])       # it's in its place
        old = next((d for d in (self.before.get(p) for p in (path, *gone)) if d is not None), None)
        _describe(self.cid, rows, {**(extra or {}), **self._other_versions(rows), "preview": history.preview(old, _read(path), path)})
        db.x("UPDATE changes SET status='active', path=? WHERE id=?", (path, self.cid))
        for copy in spent:
            _unlink(copy)
        self._tell_refused()
        return self.cid

    def another(self):
        """After cancel(): is a file there now that isn't the one from before? Then somebody else has saved it meanwhile."""
        return any(_read(p) != data for p, data in self.before.items())

    def cancel(self, there):
        """Everything as it was, except for what somebody else has saved meanwhile. there: the files that are there now."""
        with undoing():
            try:
                rows = []
                for p, data in self.back.items():
                    now = _read(p)
                    if now != data and (not now or self._brought(p, now)):
                        if now:
                            self._refuse(p, now)
                        _switch(self.cid, p, data, sha(now))
                        now = data
                    elif now != data and self.failed.get(p) == sha(now):      # no telling whose: the old one is back, and this is kept
                        copy, half = self._spare(p, now), sha(now)
                        _switch(self.cid, p, data, half)
                        now = data
                        if data == self.before.get(p):
                            rows.append([p, copy, half, sha(data)])
                    if now != self.before.get(p):       # their version is in place, and the one from before can still be put back
                        rows.append([p, self.copies.get(p), sha(self.before.get(p)), sha(now)])
                for p in there:
                    if p in self.back or not os.path.isfile(p):
                        continue
                    now = _read(p)
                    if self._brought(p, now):
                        self._refuse(p, now)
                        os.remove(p)
                    elif self.failed.get(p) == sha(now):
                        copy = self._spare(p, now)
                        _switch(self.cid, p, None, sha(now))
                        rows.append([p, copy, sha(now), None])
                self._tell_refused()
                if not rows:
                    return _forget(self.cid)       # or what's left of it: see there
                p, copy, was, _ = rows[0]
                old = _kept(copy, was) if copy else None
                _describe(self.cid, rows, {**self._other_versions(rows), "preview": history.preview(old, _read(p), p, self.lang)})
                db.x("UPDATE changes SET status='active', path=? WHERE id=?", (p, self.cid))
            except (OSError, RuntimeError) as e:
                log.warning("change %s stays unfinished: %s", self.cid, e)


def _undo_order(ch, rows):
    """Nothing came: what Bazarr removed or emptied on the way returns. Returns the rows that are still different."""
    left = []
    with undoing():
        for row in rows:
            p, bak, was, after = row
            if not os.path.isdir(os.path.dirname(p)) or (_read(p) or b"").strip():
                left.append(row)          # somebody's file, or no folder to put it in: it stays, and the change can be undone
                continue
            try:
                _switch(ch["id"], p, _kept(bak, was) if bak else None, after)
            except CantRestore as e:
                log.warning("%s can't be put back: %s", p, e)
                left.append(row)
    return left


def settle_late(ch, there, wanted=None):
    """What an order to Bazarr came to that nobody waited for any longer. there: the files there now that it could have
    written; wanted: those of them it was asked for. A file that came makes a change like any other, which can be undone;
    without one everything is put back as it was. Returns the files that came."""
    extra = db.jload(ch["extra"], {}) or {}
    extra.pop("order", None)
    rows, there = extra.get("files") or [], list(there)
    film, now_at = extra.get("film"), _films_now(ch)
    if _renamed_since(rows, film, now_at):
        rows = [[p if _now(p) else next((q for q in _names_now(p, film, now_at) if q in there and (film or _now(q) == was)), p), bak, was, after]
                for p, bak, was, after in rows]
        extra["film"] = now_at[0]
    rows = [[p, bak, was, _now(p)] for p, bak, was, _ in rows]
    known = {p for p, *_ in rows}
    rows += [[p, None, None, _now(p)] for p in there if p not in known]
    rows = [r for r in rows if r[2] != r[3]]
    if not rows:
        _forget(ch["id"])
        return []
    empty = wanted is not None and not any(p in wanted and after and (_read(p) or b"").strip() for p, _, _, after in rows)
    if empty:
        rows = _undo_order(ch, rows)
        if not rows:
            _forget(ch["id"])
            return []
    path = next((p for p, _, _, after in rows if after), rows[0][0])
    row = next(r for r in rows if r[0] == path)
    try:
        old = _kept(row[1], row[2]) if row[1] else None
    except CantRestore:
        old = None
    extra |= {"spare": [], **_tell((ch["app"], ch["item_id"], ch["file_id"]), extra.get("spare") or [], rows)}
    _describe(ch["id"], rows, {**extra, "preview": history.preview(old, _read(path) if row[3] else None, path, ch["lang"])})
    db.x("UPDATE changes SET status='active', path=? WHERE id=?", (path, ch["id"]))
    return [] if empty else [p for p, _, _, after in rows if after]


def waiting_orders():
    """Changes that wait for a file from Bazarr."""
    return [ch for ch in db.q("SELECT * FROM changes WHERE status='pending'") if (db.jload(ch["extra"], {}) or {}).get("order")]


def rename(old, new):
    guard(say("renaming a subtitle file"))
    in_library(old)
    in_library(new)
    os.rename(old, new)


def remove_embedded(app, item_id, file_id, video, sub_n):
    """Remux the video without one subtitle track, or a list of them. Original kept in the backup folder."""
    guard(say("changing a video file"))
    if not features.REMOVE_TRACKS:
        raise RuntimeError(say("removing tracks from videos is switched off"))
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
        bak = _set_video_aside(video)
        os.replace(tmp, video)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, backup_path, extra) VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), app, item_id, file_id, "remove_embedded", video, bak,
                 json.dumps({"moved": [[video, bak]], "track": sub_n})))


# ------------------------------------------------------------------ closed captions in the picture

ROOM = 2 * 1000 ** 3        # must stay free on the library's disk, on top of the copy


def _same_file(st):
    return [st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def _is(path, mark):
    """Is this the file written by Napisync? mark: [size, time]"""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return False
    return bool(mark) and [st.st_size, int(st.st_mtime)] == list(mark)


def _there(path):
    """os.path.isfile, except that a disk that doesn't answer is an error and not a "no"."""
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _put_back(video, bak):
    """The original from the backup folder in its old place, whatever was done so far."""
    if not bak or not _there(bak):
        return
    if _there(video) and os.path.samefile(video, bak):
        os.remove(bak)
    else:
        os.replace(bak, video)
    _drop_folder(os.path.dirname(bak))


def _drop_folder(folder):
    try:
        if os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)
    except OSError:
        pass
    _note(folder)


def _good_copy(bak, size):
    """Is this kept film whole? size: what it was when it was put aside; None: not known."""
    if size is not None and os.path.getsize(bak) != size:
        return False
    info = media.probe(bak)
    return bool(info and info["duration"] > 0)


def _settle_cut(ch, extra):
    """A cut that was interrupted: either the new film is in place, or everything goes back."""
    video, bak = ch["path"], extra.get("original")
    if not os.path.isdir(os.path.dirname(video)):
        return      # later
    _gone(_tmp(ch["id"], video))
    if bak and _there(bak) and _there(video) and not os.path.samefile(video, bak):
        _note(os.path.dirname(bak))
        db.x("UPDATE changes SET status='active' WHERE id=?", (ch["id"],))
        log.info("change %s was cut short: it's complete", ch["id"])
        return
    _put_back(video, bak)
    db.x("DELETE FROM changes WHERE id=? AND status='pending'", (ch["id"],))
    log.info("change %s was cut short: taken back", ch["id"])


def _copy_without(video, tmp, step):
    """Write the copy. (markers renamed, its checksum, the original's stat)"""
    done, found, sums = 0, 0, hashlib.sha256()
    with open(video, "rb") as src, _fresh(tmp) as out:
        st = os.fstat(src.fileno())
        for data, n in cc.without(src, st.st_size):
            out.write(data)
            sums.update(data)
            found += n
            done += len(data)
            step(done / st.st_size * 0.6)
        out.flush()
        os.fsync(out.fileno())
        if hasattr(os, "posix_fadvise"):      # so that the check reads the disk, not the memory
            os.posix_fadvise(out.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    if done != st.st_size:
        raise CantCut(say("The copy has a different length than the original."))
    return found, sums.hexdigest(), st


def _check_copy(video, tmp, wanted, size, step):
    """Everything that has to be true before the copy may take the film's place."""
    sums, done = hashlib.sha256(), 0
    with open(tmp, "rb") as f:
        while data := f.read(cc.CHUNK):
            sums.update(data)
            done += len(data)
            step(0.6 + done / size * 0.3)
    if sums.hexdigest() != wanted:
        raise CantCut(say("The copy on the disk differs from what should be in it."))
    before, after = media.probe(video), media.probe(tmp)
    if not before or before != after:
        raise CantCut(say("The copy has different tracks or a different running time."))
    if cc.find(tmp, before["duration"], every=True, step=lambda: step(0.93)) is not False:
        raise CantCut(say("The copy still has CC, or it can't be checked."))
    for t in cc.places(before["duration"]):
        step(0.97)
        was = cc.pictures(video, t)
        if not was or was != cc.pictures(tmp, t):
            raise CantCut(say("After seeking, the copy looks different from the original."))


def strip_cc(app, item_id, file_id, video, step=lambda part: None, batch=None):
    """Take the closed captions out of the picture. Because you clicked, never by itself. The film is there at every moment;
    anything that goes wrong leaves the original where it was. step(part done) may raise to stop. Returns the change id."""
    guard(say("cutting CC out of the video"))
    if os.path.islink(video):
        raise CantCut(say("The video file is a symbolic link."))
    in_library(video)
    backups_of(os.path.dirname(video))
    st = os.stat(video)
    if st.st_nlink > 1:
        raise CantCut(say("The video file has a second link (hardlink), probably in the download folder. The change would take up the space twice."))
    if why := cc.why_not(video):
        raise CantCut(why)
    folder = os.path.dirname(video)
    free, need = shutil.disk_usage(folder).free, st.st_size + ROOM
    if free < need:
        raise CantCut(say("Not enough free space: {need} GB needed, {free} GB available.", need=f"{need / 1000000000.0:.1f}", free=f"{free / 1000000000.0:.1f}"))
    with peer.file_lock(app, file_id):
        cid = _open_change(app, item_id, file_id, "strip_cc", video, batch=batch)
        # a name that no other backup has, also after an older copy of the database was put back
        tmp, bak = _tmp(cid, video), os.path.join(folder, BACKUP_DIR, f"{cid}-{secrets.token_hex(4)}.{_short(os.path.basename(video))}")
        try:
            found, wanted, was = _copy_without(video, tmp, step)
            if not found:
                raise CantCut(say("The file has no CC marker that Napisync can cut out."))
            _check_copy(video, tmp, wanted, st.st_size, step)
            os.chmod(tmp, stat.S_IMODE(was.st_mode))
            new = os.stat(tmp)
            db.x("UPDATE changes SET extra=? WHERE id=?", (json.dumps(
                {"original": bak, "size": was.st_size, "new": [new.st_size, int(new.st_mtime)], "frames": found,
                 "detail": say("Frames with CC: {found}. Picture, sound and subtitles unchanged.", found=found)}), cid))
            guard(say("cutting CC out of the video"))       # switched on a moment ago?
            if _same_file(os.stat(video)) != _same_file(was):
                raise Changed(video)
            os.makedirs(backups_of(folder), exist_ok=True)
            try:
                os.link(video, bak)
            except OSError:           # no hardlinks on this disk
                os.replace(video, bak)
            os.replace(tmp, video)
            _sync_folder(folder)
            db.x("UPDATE changes SET status='active' WHERE id=?", (cid,))
        except BaseException:
            try:
                _put_back(video, bak)
                _gone(tmp)
                if os.path.isdir(folder):
                    db.x("DELETE FROM changes WHERE id=? AND status='pending'", (cid,))
            except (OSError, RuntimeError) as e:       # the library went away: recover() sees to it when it's back
                log.warning("change %s stays unfinished: %s", cid, e)
            raise
        _note(os.path.dirname(bak))
    return cid


def _own_place(bak):
    """A kept film has to lie in a real backup folder of the library, not behind a link."""
    try:
        in_library(bak)
        backups_of(os.path.dirname(os.path.dirname(bak)))
    except RuntimeError as e:
        raise CantRestore(str(e)) from None


def _restore_cut(ch, extra):
    video, bak = ch["path"], extra.get("original") or ""
    if not os.path.exists(video):         # renamed since, by Radarr or Sonarr?
        now_at = [p for p in _films_now(ch) if os.path.exists(p)]
        video, bak = next((p for p in now_at if _is(p, extra.get("new"))), now_at[0] if now_at else video), _where(bak, now_at)
    if not os.path.isdir(os.path.dirname(video)):
        raise CantRestore(say("The folder of the movie is gone."))
    if not os.path.isfile(bak):
        raise CantRestore(say("The backup of the original is gone."))
    _own_place(bak)
    if os.path.exists(video) and not _is(video, extra.get("new")):
        raise CantRestore(say("The video has since been replaced outside Napisync, so nothing was changed. The original is still in the {x} folder next to the video.", x=BACKUP_DIR))
    if os.path.exists(video) and not _good_copy(bak, extra.get("size")):
        raise CantRestore(say("The backup of the original is damaged or cut short, so nothing was changed. It's still in the {x} folder next to the video.", x=BACKUP_DIR))
    os.replace(bak, video)
    _drop_folder(os.path.dirname(bak))
    db.x("UPDATE changes SET status='restored' WHERE id=?", (ch["id"],))
    return ch


def _films_now(ch):
    """Where Sonarr or Radarr has the film (or that very episode) of this change now: it may have been renamed or upgraded."""
    def episode(path):
        return re.findall(r"s\d+e\d+", os.path.basename(path or "").lower())
    rows = db.q("SELECT file_id, path FROM files WHERE app=? AND item_id=?", (ch["app"], ch["item_id"]))
    return [settings.map_path(r["path"]) for r in rows
            if r["path"] and (ch["app"] == "radarr" or r["file_id"] == ch["file_id"] or (episode(r["path"]) and episode(r["path"]) == episode(ch["path"])))]


def _stem(path):
    return os.path.splitext(path)[0]


def _renamed_since(rows, film, now_at):
    """Has the film got another name since this change? film: its path then; versions before 1.0 didn't note it."""
    if film:
        return bool(now_at) and _stem(film) not in map(_stem, now_at)
    return bool(now_at) and not any(p.startswith(_stem(x)) for p, *_ in rows for x in now_at)


def _names_now(path, film, now_at):
    """What Sonarr or Radarr may have renamed this subtitle file to, together with the film."""
    if film:
        ends = [path[len(_stem(film)):]] if path.startswith(_stem(film)) else []
    else:        # which part of the name was the film's? Whoever asks tells by the checksum
        name = os.path.basename(path)
        ends = [name[i:] for i, c in enumerate(name) if c == "." and i][-8:]
    return [_stem(x) + end for x in now_at for end in ends]


def _rows_now(ch, extra, rows):
    """The rows of a change to undo, with the paths its files have now. Raises when they went away with an older release."""
    film, now_at, out = extra.get("film"), _films_now(ch), []
    if not _renamed_since(rows, film, now_at):
        return rows
    for p, bak, was, after in rows:
        if after is None:         # it was taken away: where would it be now?
            to = next((q for q in _names_now(p, film, now_at) if os.path.isdir(os.path.dirname(q))), p) if film else p
        else:
            to = next((q for q in (p, *_names_now(p, film, now_at)) if _now(q) == after), None)
        if not to:
            raise CantRestore(say("The film has been renamed or replaced since, and these subtitles aren't with it any more, so nothing was changed. The backup of the original stays: {copy}", copy=bak or "–"))
        out.append([to, bak, was, after])
    return out


def _gone_for_good(folder, ch, now_at):
    """That folder isn't there, although its library is, and the film is elsewhere by now or was deleted from Sonarr or Radarr.
    A film that should be there but isn't may be on a disk that's away."""
    app = ch["app"]
    if os.path.isdir(folder) or (db.q1("SELECT 1 FROM items WHERE app=? AND item_id=?", (app, ch["item_id"])) and not any(map(os.path.isfile, now_at))):
        return False
    roots = {library.root_of(i["path"]) for i in db.q("SELECT DISTINCT path FROM items WHERE app=?", (app,))} - {""}
    return any(folder.startswith(root + "/") and library.online(root) for root in roots)


def _still_needed(film, bak, mark=None, now_at=()):
    """Why the original of a film has to stay: there's no good film in its place. None: it may go. mark: see _is.
    now_at: where the film may be by now."""
    if not os.path.isfile(film):
        film = next((p for p in now_at if os.path.isfile(p)), film)
    if not os.path.isfile(film) or not os.path.getsize(film):
        return say("The video isn't in its place, so the original stays.")
    if not _is(film, mark):         # another release by now? It has to be a film at least
        now, was = media.probe(film), media.probe(bak)
        if not now or not now["duration"] or (was and now["duration"] < .8 * was["duration"]):
            return say("The video in its place isn't the one Napisync saved, and it can't be read or is much shorter, so the original stays.")
    return None


def _where(kept, now_at):
    """The copy of a film: where it was put, or next to the film if its folder was renamed since."""
    moved = (os.path.join(os.path.dirname(p), BACKUP_DIR, os.path.basename(kept)) for p in now_at)
    return kept if os.path.isfile(kept) else next((p for p in moved if os.path.isfile(p)), kept)


def _delete_copies(ch):
    """{copy: its size, 0 if it was gone already, None if it stays} of the originals this change has kept."""
    extra = db.jload(ch["extra"], {}) or {}
    films = dict([bak, film] for film, bak in extra.get("moved") or [] if bak) if ch["kind"] == "remove_embedded" else {}
    if extra.get("original"):
        films[extra["original"]] = ch["path"]
    out, now_at = {}, _films_now(ch) if films else []
    for kept in _copies_of(ch):
        bak = _where(kept, now_at) if kept in films else kept
        if not os.path.isfile(bak) and kept in films and _gone_for_good(os.path.dirname(os.path.dirname(kept)), ch, now_at):
            out[kept] = 0
            continue
        why = _still_needed(films[kept], bak, extra.get("new"), now_at) if kept in films and os.path.isfile(bak) else None
        if why:
            log.warning("%s stays: %s", bak, why)
        out[bak] = None if why else _delete(bak)
    return out


def drop_original(change_id):
    """You watched the film without captions and it's fine: delete the original. This can't be undone. Returns its size."""
    guard(say("deleting the original of a movie"))
    ch = db.q1("SELECT * FROM changes WHERE id=? AND kind='strip_cc' AND status='active'", (change_id,))
    extra = (db.jload(ch["extra"], {}) or {}) if ch else {}
    bak = extra.get("original")
    if not bak:
        raise CantRestore(say("This original is already gone."))
    bak = _where(bak, _films_now(ch))
    if why := _still_needed(ch["path"], bak, extra.get("new"), _films_now(ch)):
        raise CantRestore(why)
    size = os.path.getsize(bak) if os.path.isfile(bak) else 0
    if size:
        _own_place(bak)
        os.remove(bak)
    _drop_folder(os.path.dirname(bak))
    db.x("UPDATE changes SET status='expired' WHERE id=?", (change_id,))
    return size


def _set_video_aside(path):
    """Move a video into the backup folder next to it (a rename: nothing is copied). Returns where it is."""
    guard(say("moving a file to the backup"))
    in_library(path)
    folder = backups_of(os.path.dirname(path))
    os.makedirs(folder, exist_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}.{os.path.basename(path)}"
    dest, n = os.path.join(folder, name), 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(folder, f"{n}.{name}")
    os.replace(path, dest)
    _note(folder)
    return dest


def restore(change_id, force=False, batch=None):
    """Undo a change, byte for byte. That's a change too, so it can be undone itself.

    force: also when somebody else changed the file since (their version is kept as this change's original)."""
    guard(say("bringing back the original"))
    ch = db.q1("SELECT * FROM changes WHERE id=?", (change_id,))
    if not ch or ch["status"] != "active":
        raise CantRestore(say("This change can't be undone: it already is, or its backup was deleted."))
    extra = db.jload(ch["extra"], {}) or {}
    if ch["kind"] == "strip_cc":
        return _restore_cut(ch, extra)
    rows = extra.get("files")
    if rows is None:
        return _restore_moved(ch, extra)
    where = [p for p, *_ in rows]
    rows = _rows_now(ch, extra, rows)
    where = dict(zip(where, (p for p, *_ in rows)))
    for p, *_ in rows:
        if not os.path.isdir(os.path.dirname(p)):
            raise CantRestore(say("The folder of the movie is gone. The backup of the original stays."))
    now = {p: sha(_read(p)) for p, *_ in rows}
    if any(now[p] != after for p, _, _, after in rows):
        paths = {p for p, *_ in rows}
        for r in db.q("SELECT extra FROM changes WHERE status='active' AND id>?", (change_id,)):
            if any(p in paths and now[p] == after for p, _, _, after in (db.jload(r["extra"], {}) or {}).get("files") or []):
                raise CantRestore(say("This file has a newer change: undo that one first."))
        if not force:
            extra["conflict"] = True
            db.x("UPDATE changes SET extra=? WHERE id=?", (json.dumps(extra), change_id))
            raise ChangedSince(say("The file has since been changed outside Napisync, so nothing was changed. You can bring back the original anyway: the current version goes to the backup."))
    files = {p: _kept(bak, was) if was else None for p, bak, was, _ in rows}
    lang = ch["lang"] or extra.get("lang")
    cid = _apply(ch["app"], ch["item_id"], ch["file_id"], "undo", where.get(ch["path"], ch["path"]), files,
                 {"lang": lang, "of": ch["kind"]}, expect=now, lang=lang, batch=batch, undo_of=change_id)
    extra.pop("conflict", None)
    db.x("UPDATE changes SET status='restored', extra=? WHERE id=?", (json.dumps(extra), change_id))
    if ch["undo_of"]:     # undoing an undo: the first change is in force again, and that's the one to undo next
        db.x("UPDATE changes SET status='active' WHERE id=? AND status='restored'", (ch["undo_of"],))
        db.x("UPDATE changes SET status='done' WHERE id=?", (cid,))
    return ch


def _restore_moved(ch, extra):
    """A change recorded the old way: its originals were moved to a folder next to the video."""
    moved = extra.get("moved") or []
    if [bak for _, bak in moved if not os.path.isfile(bak)]:
        raise CantRestore(say("The backup of the original is gone."))
    if ch["kind"] != "remove_embedded" and ch["path"] and os.path.isfile(ch["path"]):
        if ch["path"] not in [o for o, _ in moved]:
            in_library(ch["path"])
            os.remove(ch["path"])
    for orig, bak in moved:
        in_library(orig)
        os.replace(bak, orig)
        _note(os.path.dirname(bak))
    db.x("UPDATE changes SET status='restored' WHERE id=?", (ch["id"],))
    return ch


# ------------------------------------------------------------------ the kept originals

def cleanup(video_days):
    """Delete original videos older than their keeping time. Subtitle originals are kept until you delete them."""
    if settings.get("dry_run"):
        return 0
    n = 0
    for ch in db.q("SELECT * FROM changes WHERE status='active' AND kind='remove_embedded' AND ts<?",
                   (time.time() - video_days * 86400,)):
        gone = _delete_copies(ch)
        n += sum(bool(x) for x in gone.values())
        for folder in {os.path.dirname(bak) for bak, x in gone.items() if x is not None}:
            _drop_folder(folder)
        if None not in gone.values():          # a disk that's away: another night
            db.x("UPDATE changes SET status='expired' WHERE id=?", (ch["id"],))
    return n


VIDEO_EXT = media.VIDEO_EXTS


def _own_copies():
    """[(path, size)] of the originals in the app's own folder."""
    return _files_in(originals())


def _files_in(folder):
    out = []
    for d, _, names in os.walk(folder):
        for name in names:
            p = os.path.join(d, name)
            out.append((p, os.path.getsize(p)))
    return out


def backup_usage():
    """{videos: {n, bytes}, subtitles: {n, bytes}, folders}, without touching the library: a page never wakes its disks."""
    rows = list((settings.get("_backup_sizes") or {}).values())
    total = [sum(r[i] for r in rows) for i in range(4)]
    mine = _own_copies()
    return {"videos": {"n": total[0], "bytes": total[1]},
            "subtitles": {"n": total[2] + len(mine), "bytes": total[3] + sum(size for _, size in mine)},
            "folders": len(rows) + len({os.path.dirname(p) for p, _ in mine})}


def _copies_of(ch):
    """The originals this change has kept."""
    extra = db.jload(ch["extra"], {}) or {}
    return [bak for _, bak in extra.get("moved") or [] if bak] + ([extra["original"]] if extra.get("original") else [])


def _delete(path):
    """Its size, 0 if it wasn't there, None if it can't be deleted or the disk isn't there to ask."""
    folder = os.path.dirname(path)
    if os.path.basename(folder) == BACKUP_DIR and (os.path.islink(folder) or not os.path.isdir(os.path.dirname(folder))):
        return None
    try:
        size = os.lstat(path).st_size
        os.remove(path)
        return size
    except FileNotFoundError:
        return 0
    except OSError as e:
        log.warning("couldn't delete %s: %s", path, e)
        return None


def clear_backups(videos_only=False):
    """Delete the kept originals now (the "Clear backups" button). Restore no longer works for what's deleted, and still does
    for what couldn't be. Only what Napisync put there goes. Returns (files, bytes, changes whose originals are still there)."""
    guard(say("deleting a backup"))
    n = size = left = 0
    folders = set()
    kinds = " AND kind IN ('remove_embedded', 'strip_cc')" if videos_only else ""
    # 'expired' too: up to 0.9.0 a change could be written off with its original still there
    for ch in db.q(f"SELECT * FROM changes WHERE status IN ('active', 'expired'){kinds}"):
        gone = _delete_copies(ch)
        n += sum(bool(x) for x in gone.values())
        size += sum(x or 0 for x in gone.values())
        folders |= {os.path.dirname(bak) for bak, x in gone.items() if x is not None}
        if None in gone.values():
            left += 1
        elif ch["status"] == "active":
            db.x("UPDATE changes SET status='expired' WHERE id=?", (ch["id"],))
    if not videos_only:          # of changes that were undone, too
        unfinished = {str(r["id"]) for r in db.q("SELECT id FROM changes WHERE status='pending'")}
        for p, _ in _own_copies():
            if os.path.basename(os.path.dirname(p)) not in unfinished:
                was = _delete(p)
                n, size = n + bool(was), size + (was or 0)
                folders.add(os.path.dirname(p))
        for p, _ in _files_in(rejected()):
            _delete(p)
            folders.add(os.path.dirname(p))
    for d in folders:
        if os.path.basename(d) == BACKUP_DIR:
            _drop_folder(d)
        else:
            _rmdir(d)
    return n, size, left
