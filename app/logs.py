"""The last log lines, kept in memory for the Logs page. The whole log is in Docker: docker logs napisync."""
import collections
import logging
import re

KEEP = 2000
LONGEST = 2000
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069\ud800-\udfff]+")


class Memory(logging.Handler):
    """redact.install() puts its filter on this one too, so no key ever gets in."""

    def __init__(self):
        super().__init__()
        self.lines = collections.deque(maxlen=KEEP)

    def emit(self, record):
        text = record.getMessage()
        if record.exc_text:
            text += " | " + record.exc_text[-LONGEST // 2:]
        # one entry is one line: a file name can't pretend to be the next one
        self.lines.append({"ts": record.created, "level": record.levelname, "name": record.name.removeprefix("subarr."),
                           "text": _CONTROL.sub(" ", text)[:LONGEST]})


memory = Memory()


def install():
    root = logging.getLogger()
    if memory not in root.handlers:
        root.addHandler(memory)


def listed(level="", limit=500):
    """Newest first. level "WARNING": warnings and errors only."""
    rows = [r for r in list(memory.lines)[::-1] if not level or logging.getLevelName(r["level"]) >= logging.WARNING]
    return rows[:limit]
