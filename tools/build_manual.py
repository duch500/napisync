"""Writes docs/MANUAL.md and docs/INSTRUKCJA.md from app/help.py, the same texts as on the page /help.

Usage: python3 tools/build_manual.py            (needs the packages from requirements.txt)
       python3 tools/build_manual.py --check    (writes nothing; fails when they are out of date)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import help as manual  # noqa: E402

FILES = {"en": "docs/MANUAL.md", "pl": "docs/INSTRUKCJA.md"}


def stale():
    """The files that don't say what app/help.py does."""
    out = []
    for lang, name in FILES.items():
        try:
            with open(os.path.join(ROOT, name), encoding="utf-8", newline="") as f:
                same = f.read().replace("\r\n", "\n") == manual.markdown(lang)
        except FileNotFoundError:
            same = False
        out += [] if same else [name]
    return out


if __name__ == "__main__":
    old = stale()
    if "--check" in sys.argv:
        print("Out of date: " + ", ".join(old) if old else "Up to date")
        sys.exit(1 if old else 0)
    for lang, name in FILES.items():
        with open(os.path.join(ROOT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(manual.markdown(lang))
    print("Written: " + (", ".join(old) or "nothing had changed"))
