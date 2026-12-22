"""Keys, tokens and passwords never reach a log, whoever writes the line."""
import logging
import re

from . import settings

HIDDEN = "[ukryte]"
_PARAM = re.compile(r"(?i)\b(api_?key|x-[a-z-]*(?:key|token)|token|password)(\"?'?\s*[=:]\s*\"?'?)[^&\s\"',;}]+")


def redact(text):
    text = str(text)
    for value in settings.secret_values():
        text = text.replace(value, HIDDEN)
    return _PARAM.sub(lambda m: m.group(1) + m.group(2) + HIDDEN, text)


class Filter(logging.Filter):
    def filter(self, record):
        if record.name == "uvicorn.access" and isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)   # its formatter needs the parts
            return True
        record.msg, record.args = redact(record.getMessage()), None
        if record.exc_info and not record.exc_text:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True


def install():
    """On every log output there is: the app's own and uvicorn's."""
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            if not any(isinstance(f, Filter) for f in handler.filters):
                handler.addFilter(Filter())
