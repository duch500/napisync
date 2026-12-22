"""Is the library there? A NAS that's switched off or not mounted means "wait", never "the files are gone"."""
import os
import threading

from . import settings

TIMEOUT = 10        # seconds: a hung network share answers nothing at all, not even an error
_probes = {}        # root -> the thread still waiting for it


class LibraryOffline(BaseException):
    """A BaseException, so that no "never fail on this" handler records it as a problem with the file."""

    def __init__(self, root):
        super().__init__(root)
        self.root = root


def root_of(item_path):
    """The folder that holds this show's or movie's folder, as seen here."""
    path = settings.map_path((item_path or "").rstrip("/"))
    return os.path.dirname(path) if path else ""


def online(root, timeout=None):
    """The folder exists, has something in it, and answers in time. An unmounted share is an empty folder."""
    if not root:
        return True
    old = _probes.get(root)
    if old and old.is_alive():
        return False   # still hanging on the last try: don't pile up more threads
    found = []

    def look():
        try:
            with os.scandir(root) as entries:
                found.append(next(entries, None) is not None)
        except OSError:
            found.append(False)

    t = threading.Thread(target=look, daemon=True, name="napisync-library-probe")
    _probes[root] = t
    t.start()
    t.join(TIMEOUT if timeout is None else timeout)
    return bool(found and found[0])


def hangs(root):
    """The folder doesn't answer at all (a missing one answers: "not there")."""
    return not online(root) and _probes[root].is_alive()


def require(item):
    root = root_of((item or {}).get("path"))
    if not online(root):
        raise LibraryOffline(root)
