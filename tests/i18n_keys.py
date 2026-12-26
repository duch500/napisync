"""Every text the app can show, found in its code: used by test_i18n."""
import ast
import glob
import os
import re

from app import pl

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
JINJA = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.S)
CALL = re.compile(r"(?<!\w)_\('((?:[^'\\]|\\.)*)'")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def templates():
    out = {}
    for path in sorted(glob.glob(APP + "/templates/*.html")):
        for block in JINJA.findall(read(path)):
            for m in CALL.finditer(block):
                out.setdefault(ast.literal_eval("'" + m[1] + "'"), os.path.basename(path))
    return out


def code():
    """({t() key: file}, {say() key: file}, [calls whose key can't be read from the code])"""
    shown, kept, odd = {}, {}, []
    for path in sorted(glob.glob(APP + "/*.py")):
        name = os.path.basename(path)
        if name in ("i18n.py", "words.py", "pl.py"):
            tree = ast.parse(read(path)) if name == "i18n.py" else None
        else:
            tree = ast.parse(read(path))
        for n in ast.walk(tree) if tree else ():
            if not isinstance(n, ast.Call) or not n.args:
                continue
            fn = ast.unparse(n.func)
            into = shown if fn in ("i18n.t", "t") else kept if fn == "say" else None
            if into is None:
                continue
            keys = [a.value for a in ast.walk(n.args[0]) if isinstance(a, ast.Constant) and isinstance(a.value, str)] \
                if isinstance(n.args[0], (ast.Constant, ast.IfExp)) else []
            if isinstance(n.args[0], ast.Constant):
                into.setdefault(n.args[0].value, name)
            elif not keys and name != "i18n.py":
                odd.append(f"{name}:{n.lineno} {ast.unparse(n)[:90]}")
    return shown, kept, odd


def plurals():
    text = "".join(read(p) for p in glob.glob(APP + "/*.py") + glob.glob(APP + "/templates/*.html"))
    return set(re.findall(r"\bplural\([^\"'\n]*?[\"']([a-z ]+)[\"']\)", text)) | {"day"}


def constants():
    """Words kept in tables and translated where they're shown."""
    from app import i18n, main, notify
    return [*(v[0] for v in i18n.STATUS.values()), *i18n.DOING.values(), *i18n.SETTINGS.values(), *i18n.EVENTS.values(), *i18n.DAYS,
            *i18n._SHOWN.values(), *notify.EVENTS.values(), *(v[0] for v in main.TABS.values()), *main.FILTERS.values(), *main.SORTS.values(),
            *main.SHOWS.values(), *main.STEPS.values(), *(r[0] for r in main.REPORT), *main.KINDS.values(), *main.CHANGE_STATUS.values(),
            *(x for v in main.LANE_INFO.values() for x in v), *(m[1] for m in main.REGEN_MODELS), main.PAUSE]


SHORTER = tuple(k for k in pl.MESSAGES if k.startswith(("Bazarr doesn't have this ", "this {what} has no", "Bazarr hit an error")))     # the Polish leaves "show"/"movie" out


def files():
    """Where no Polish may be: all of the app but the dictionary, the manual (it has both languages), the languages' names and what recognises Polish text."""
    skip = ("pl.py", "help.py", "languages.py", "subs.py", "content.py", "main.py")
    return [p for kind in ("*.py", "templates/*.html", "static/*.js") for p in sorted(glob.glob(f"{APP}/{kind}")) if os.path.basename(p) not in skip]
