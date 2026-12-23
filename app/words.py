"""say(): a sentence that is kept in the database. A module of its own, because everything uses it, the settings included."""
import re


def fill(text, kw):
    """The {gaps} of a text, filled in. Anything else in braces stays."""
    return re.sub(r"\{(\w+)\}", lambda m: str(kw[m[1]]) if m[1] in kw else m[0], text) if kw else text


def say(key, **kw):
    """Always in English, so that it can be shown in either language later: app/i18n.py turns it into the page's language."""
    return fill(key, kw)
