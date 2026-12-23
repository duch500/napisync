"""Subtitle files that aren't UTF-8 (B1, B2): Polish letters survive a fix; when unsure, nothing is written.

Run:  python -m tests.test_encoding
"""
import collections
import os

from tests import helpers as T
from tests.helpers import MEDIA, check, engine, movie, settings, state

from app import subs

PL = "Zażółć gęślą jaźń. ZAŻÓŁĆ GĘŚLĄ JAŹŃ."
LETTERS = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"


def read(data, lang="pol"):
    try:
        return subs.decode(data, lang)
    except subs.UnsureEncoding:
        return None


# ------------------------------------------------------------------ the decoder
for enc in ("utf-8", "utf-8-sig", "utf-16", "cp1250", "iso8859_2"):
    check(read(PL.encode(enc)) == PL, f"Polish text in {enc} is read right")
wrong = [(ch, enc) for enc in ("cp1250", "iso8859_2") for ch in LETTERS
         if read(f"To jest {ch} tutaj".encode(enc)) != f"To jest {ch} tutaj"]
check(not wrong, f"one Polish letter in the whole file is enough -> {wrong}")
quoted = "„Cześć” – powiedział… François"
check(read(quoted.encode("cp1250")) == quoted, "Polish quotes, dashes and a foreign name in Windows-1250")
check(read("Příliš žluťoučký kůň".encode("cp1250"), "cze") == "Příliš žluťoučký kůň", "Czech in Windows-1250")
check(read("It’s a café – naïve façade".encode("cp1252"), "eng") == "It’s a café – naïve façade", "English in Windows-1252")
check(read("¿Qué? El Niño".encode("cp1252"), "spa") == "¿Qué? El Niño", "Spanish in Windows-1252")
for data, lang, what in (
        (PL.encode("cp1250"), "eng", "Polish text in a file marked as English"),
        ("Привет, как дела".encode("cp1251"), "pol", "Russian text in a file marked as Polish"),
        ("Привет, как дела".encode("cp1251"), "rus", "a language with no known page"),
        (("Zażółć gęślą jaźń, łódź. " * 20).encode("utf-8") + b"\xc5", "pol", "UTF-8 with a broken byte"),
        (PL.encode("utf-16-le"), "pol", "UTF-16 without a mark"),
        ((PL + PL).encode("cp1250")[:40] + PL.encode("iso8859_2"), "pol", "two encodings in one file")):
    check(read(data, lang) is None, f"unsure: {what}")

# ------------------------------------------------------------------ through the app: fix, clean, refuse
cues = T.talk(600)
polish = [(a, b, f"{t} {PL}") for a, b, t in cues]
T.Speech(cues).install(600)
settings.set("subtitle_language", "pol")
settings.set("dry_run", False)
count = collections.Counter(ch for _, _, t in polish for ch in t if ch in LETTERS)

for n, enc in enumerate(("cp1250", "iso8859_2"), 1):
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")])
    path = T.write(f"{MEDIA}/{n}/F.pl.srt", T.shifted(polish, 3), enc)
    movie(n, video)
    engine.enqueue("fix_now", "radarr", n)
    T.drain()
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    check(state(n)["status"] == "fixed", f"{enc}: re-timed -> {state(n)['status']}: {state(n)['detail'][:80]}")
    check(collections.Counter(ch for ch in text if ch in LETTERS) == count, f"{enc}: every Polish letter is still there")
    cue = subs.load(path).cues[5]
    check(abs(cue.start - cues[5][0]) < 0.35 and cue.text == polish[5][2], f"{enc}: and it's in sync with its words unchanged")

video = T.mkv(f"{MEDIA}/3/F.mkv", [("eng", 1, "")])
path = T.write(f"{MEDIA}/3/F.pl.srt", [(a, b, t + "@h.") for a, b, t in polish], "cp1250")
movie(3, video, source={"kind": "sidecar", "path": path, "lang": "pol"})
settings.set("clean_codes", True)
check(engine.clean_codes("radarr", 3), "cleaning codes out of a Windows-1250 file")
with open(path, encoding="utf-8") as fh:
    text = fh.read()
check("\\h" not in text and collections.Counter(ch for ch in text if ch in LETTERS) == count,
      "...keeps every Polish letter")

video = T.mkv(f"{MEDIA}/4/F.mkv", [("eng", 1, "")])
path = f"{MEDIA}/4/F.pl.srt"
with open(path, "wb") as fh:
    fh.write(T.fixtures.srt([(a, b, "Привет@h") for a, b, _ in T.shifted(cues, 3)]).replace("@h", "\\h").encode("cp1251"))
movie(4, video, source={"kind": "sidecar", "path": path, "lang": "pol"})
before = T.sums()
engine.enqueue("fix_now", "radarr", 4)
T.drain()
engine.clean_codes("radarr", 4)
check(state(4)["status"] == "review" and "kodowania" in T.shown(state(4)["detail"]), f"unsure encoding goes to review -> {state(4)['detail']}")
check(T.sums() == before and not os.path.exists(f"{MEDIA}/4/.subarr-backup"), "...and the file isn't touched")

T.done()
