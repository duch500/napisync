"""No fix may lose a word, and no odd subtitle file may stop the app or pass for another language (B29-B36).

Run:  python -m tests.test_text_safety
"""
import os
import time

from tests import helpers as T
from tests.helpers import MEDIA, check, engine, fixtures, movie, settings, state

from app import engine as E
from app import languages, media, subs, sync, writer

settings.set("subtitle_language", "pol")
settings.set("assume_untagged_sidecar", True)
settings.set("dry_run", False)
SAID = T.talk(600)
LATE = T.shifted(SAID, 2.0)
T.Speech(SAID).install(600)


def film(n, files):
    """files: {ending: bytes or text}. Returns the folder."""
    folder = f"{MEDIA}/{n}"
    movie(n, T.mkv(f"{folder}/F.mkv", [("eng", 1, "")]))
    for end, data in files.items():
        with open(f"{folder}/F{end}".encode("utf-8", "surrogateescape") if os.name == "posix" else f"{folder}/F{end}", "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
    return folder


def fix(n):
    engine.enqueue("fix_now", "radarr", n)
    T.drain()
    return state(n)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def quick(fn, limit=1.0):
    """(seconds, what it returned or raised)"""
    t = time.monotonic()
    try:
        out = fn()
    except Exception as e:  # noqa: BLE001
        out = e
    return time.monotonic() - t, out


def blocks(cues=LATE):
    return fixtures.srt(cues).strip().split("\n\n")


A, B = "00:00:10,000 --> 00:00:12,000", "00:00:13,000 --> 00:00:15,000"

# ------------------------------------------------------------------ B29: a blank line inside a line of dialogue
sub = subs.parse(f"1\n{A}\nOne\n\nTwo\n \nThree\n\n2\n{B}\nFour\n")
check([c.plain.split() for c in sub.cues] == [["One", "Two", "Three"], ["Four"]], f"B29 text after a blank line stays -> {sub.cues}")
check([c.plain for c in subs.parse(f"1\n{A}\nIt was\n\n1984\n\n2\n{B}\nFour").cues][0].endswith("1984"), "...a line that is only a number too")
b = blocks()
b[5] += "\n\nTEGO NIE WOLNO ZGUBIC"
folder = film(1, {".pl.srt": "\n\n".join(b)})
s = fix(1)
text = read(f"{folder}/F.pl.srt")
check(s["status"] == "fixed" and "TEGO NIE WOLNO ZGUBIC" in text, f"...and after Fix -> {s['status']}")
check(abs(subs.parse(text).cues[5].start - SAID[5][0]) < .35, "...with the right time")

# ------------------------------------------------------------------ B30: no blank line between two lines of dialogue
for name, glue in (("with", "2\n"), ("without", "")):
    sub = subs.parse(f"1\n{A}\nOne\n{glue}{B}\nTwo\n\n3\n00:00:20,000 --> 00:00:21,000\nThree\n")
    check([(c.start, c.text) for c in sub.cues] == [(10, "One"), (13, "Two"), (20, "Three")], f"B30 glued lines, {name} a number -> {sub.cues}")
check([c.text for c in subs.parse(f"1\n{A}\nOne\n\n2\n\n{B}\nTwo\n").cues] == ["One", "Two"], "...a number on its own isn't dialogue")
check([c.text for c in subs.parse(f"{A}\nOne\n\n{B}\nTwo\n").cues] == ["One", "Two"], "...and a file without numbers still reads")
vtt = subs.parse(f"WEBVTT\n\nNOTE hi\n\n{A.replace(',', '.')} line:0\nOne\n\nmore\n\n{B.replace(',', '.')}\nTwo\n", "vtt")
check([c.plain.split() for c in vtt.cues] == [["One", "more"], ["Two"]] and "NOTE hi" in vtt.dumps() and "line:0" in vtt.dumps(),
      f"the same for WebVTT -> {vtt.cues}")
b = blocks()
b[7:9] = [b[7] + "\n" + b[8]]
folder = film(2, {".pl.srt": "\n\n".join(b)})
s = fix(2)
after = subs.parse(read(f"{folder}/F.pl.srt")).cues
check(s["status"] == "fixed" and len(after) == len(SAID) and abs(after[8].start - SAID[8][0]) < .35, "...and both move after Fix")

# ------------------------------------------------------------------ B31: old and new are compared before writing
folder = film(3, {".pl.srt": fixtures.srt(LATE)})
real = sync.apply_fix


def loses_a_line(sub, v):
    new = real(sub, v)
    del new.cues[20]
    return new


before = T.sums()
for dry in (False, True):
    settings.set("dry_run", dry)
    E.sync.apply_fix = loses_a_line
    s = fix(3)
    E.sync.apply_fix = real
    check(s["status"] == "review" and "tekst" in T.shown(s["detail"]) and T.sums() == before, f"B31 a fix that lost a line is refused, dry run {dry} -> {s['status']}: {s['detail'][-120:]}")
settings.set("dry_run", False)
lost = getattr(writer, "TextLost", None)
for old, new, same in ((f"1\n{A}\n<i>One</i> \\Ntwo\n", f"1\n{B}\n<i>One</i>\ntwo\n", True), (f"1\n{A}\nOne two\n", f"1\n{A}\nOne\n", False),
                       (f"1\n{A}\nOne\n\n2\n{B}\nOne\n", f"1\n{A}\nOne\nOne\n", False)):
    _, got = quick(lambda: writer.same_text(old, new, "x.srt"))
    check((got is None) == same and (same or isinstance(got, lost or ())), f"...same words, same number of lines: {same} -> {got!r}")
early = [(0.2, 1.0, "Credits")] + LATE
folder = film(4, {".pl.srt": fixtures.srt(early)})
s = fix(4)
check(s["status"] == "fixed" and "Credits" in read(f"{folder}/F.pl.srt"), f"...a line pushed before the film starts stays in the file -> {s['status']}: {s['detail'][-120:]}")
ass = ("[Script Info]\nTitle: x\n\n[V4+ Styles]\nFormat: Name\nStyle: Default\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
       + "\n".join(f"Dialogue: 0,{subs.ts_ass(a)},{subs.ts_ass(b)},Default,,0,0,0,,{{\\i1}}{t}, yes\\Nand no{{\\i0}}" for a, b, t in LATE) + "\n")
folder = film(5, {".pl.ass": ass})
s = fix(5)
check(s["status"] == "fixed" and read(f"{folder}/F.pl.ass").count("yes\\Nand no") == len(LATE), f"...ASS files still get fixed -> {s['status']}: {s['detail'][-120:]}")
folder = film(6, {".pl.vtt": "WEBVTT\n\nSTYLE\n::cue { color: red }\n\n" + "\n\n".join(
    f"c{i}\n{subs.ts_srt(a, '.')} --> {subs.ts_srt(b, '.')} line:0\n{t}" for i, (a, b, t) in enumerate(LATE))})
s = fix(6)
check(s["status"] == "fixed" and "color: red" in read(f"{folder}/F.pl.vtt"), f"...and WebVTT -> {s['status']}: {s['detail'][-120:]}")

# ------------------------------------------------------------------ B32: a language the app doesn't know isn't "no language"
for end in (".bg.srt", ".sr.srt", ".bul.srt", ".sr.forced.srt", ".sr-Latn.srt"):
    got = media.sidecars(film(10, {end: "x"}) + "/F.mkv")[0]["lang"]
    check(got not in ("", "pol"), f"B32 F{end} -> language {got!r}")
    os.remove(f"{MEDIA}/10/F{end}")
for end in (".srt", ".Extended.srt", ".v2.srt", ".sdh.srt"):
    got = media.sidecars(film(10, {end: "x"}) + "/F.mkv")[0]["lang"]
    check(got == "", f"...but F{end} still has none -> {got!r}")
    os.remove(f"{MEDIA}/10/F{end}")
film(11, {".bg.srt": fixtures.srt(LATE)})
before = T.sums()
s = fix(11)
check(s["status"] == "missing" and T.sums() == before, f"...so a Bulgarian file isn't fixed as Polish -> {s['status']}")

# ------------------------------------------------------------------ B33: two files in one language
folder = film(12, {".pl.srt": fixtures.srt(SAID), ".polski.srt": fixtures.srt(LATE), ".pl.sdh.srt": fixtures.srt(LATE)})
listing, picks = os.listdir, set()
for order in (sorted, lambda x: sorted(x, reverse=True)):
    media.os.listdir = lambda p, order=order: order(listing(p))
    with E.languages.using("pol"):
        picks.add(engine.choose(f"{folder}/F.mkv", original="eng")[0]["source"]["path"])
media.os.listdir = listing
check(picks == {os.path.join(folder, "F.pl.srt")}, f"B33 the choice doesn't depend on the order on disk -> {picks}")

# ------------------------------------------------------------------ B34: a name that isn't UTF-8
if os.name == "posix":
    film(13, {".pl.srt": fixtures.srt(SAID), ".pl.\udcb1le.srt": fixtures.srt(SAID)})
    engine.enqueue("check_now", "radarr", 13)
    T.drain()
    check(state(13)["status"] == "in_sync", f"B34 a neighbour with a broken name doesn't stop the check -> {state(13)['status']}")
    film(14, {".pl.\udcb1le.srt": fixtures.srt(LATE)})
    before = T.sums()
    s = fix(14)
    check(s["status"] == "review" and "nazw" in T.shown(s["detail"]).lower() and T.sums() == before, f"...and as the only file it's explained -> {s['status']}: {s['detail']}")

# ------------------------------------------------------------------ B35: size and slow patterns
N = 60_000
for ch in "<{[(":
    for what, fn in (("reading", lambda: subs.parse(f"1\n{A}\n{ch * N}\n").speech_cues()), ("cleaning", lambda: subs.clean_text(ch * N)),
                     ("comparing", lambda: subs.normalize(ch * N))):
        took, _ = quick(fn)
        check(took < .5, f"B35 {N} x {ch!r}, {what} -> {took:.2f} s")
for junk in ("1" * N, "\n" * N, " " * N, f"{'1' * N} --> 2", "0:" * N + "-->"):
    took, _ = quick(lambda: subs.parse(junk))
    check(took < .5, f"...{junk[:3]!r}... -> {took:.2f} s")
folder = film(15, {".pl.srt": b""})
with open(f"{folder}/F.pl.srt", "wb") as f:
    f.truncate(300 * 1024 * 1024)
took, s = quick(lambda: fix(15))
check(s["status"] == "review" and "MB" in s["detail"], f"...a huge file isn't read -> {s['status']}: {s['detail']}")
os.remove(f"{folder}/F.pl.srt")

# ------------------------------------------------------------------ B36: times that make no sense
head = "[Events]\nFormat: Layer, {}End, Style, Text\n"
odd = {".srt": f"1\n{'9' * 400}:00:00,000 --> {'9' * 400}:00:01,000\nHi\n",
       ".ass": head.format("Start, ") + "Dialogue: 0,0:00:nan,0:00:inf,Default,Hi\n"}
for n, (end, data) in enumerate({**odd, ".ssa": head.format("") + "Dialogue: 0,0:00:01.00,Default,Hi\n"}.items(), 20):
    film(n, {".pl" + end: data})
    before = T.sums()
    s = fix(n)
    check(s["status"] == "review" and "czas" in T.shown(s["detail"]) and T.sums() == before, f"B36 {end} -> {s['status']}: {s['detail'][:120]}")
b = blocks()
b[9] = b[9].replace("-->", "--> x")
folder = film(24, {".pl.srt": "\n\n".join(b)})
before = T.sums()
s = fix(24)
check(s["status"] == "review" and "czas" in T.shown(s["detail"]) and T.sums() == before, f"...one unreadable time: measured, but not rewritten -> {s['status']}: {s['detail'][-140:]}")

# ------------------------------------------------------------------ hostile text stays text
bad = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "'; DROP TABLE files; --", "{{7*7}}", "\u202eabc", "a\x07b"]
folder = film(30, {".pl.srt": fixtures.srt([(a, b, f"{t} {bad[i % len(bad)]}") for i, (a, b, t) in enumerate(LATE)])})
s = fix(30)
text = read(f"{folder}/F.pl.srt")
check(s["status"] == "fixed" and all(x in text for x in bad), f"hostile text is kept word for word -> {s['status']}")

# ------------------------------------------------------------------ no language in the name
settings.set("assume_untagged_sidecar", True)
settings.set("second_language", "eng")
d = f"{MEDIA}/untagged"
video = T.mkv(f"{d}/F.mkv", [("eng", 1, "")])
T.write(f"{d}/F.srt", T.talk(600))
seen = []
for code in ("pol", "eng"):
    with languages.using(code):
        ch, err = engine.choose(video, {}, "eng")
        seen.append(bool(ch["source"]))
check(seen == [True, False], f"a file with no language in its name counts for the first language on the list, not for every one -> {seen}")
settings.set("second_language", "")

T.done()
