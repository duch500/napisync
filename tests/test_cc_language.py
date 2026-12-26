"""Captions in the picture: in which language they are, and leaving them alone.

Run:  python -m tests.test_cc_language
"""
import os
import re
import subprocess

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import cc, media, report
from app.main import app
from fastapi.testclient import TestClient

RATE, LONG = 24, 80
TEXT = {
    "eng": "I don't know what you are talking about. We have to get out of here before they come back. Is that your car? No, it was my father's, and he is not going to like this.",
    "spa": "No sé de qué estás hablando. Tenemos que salir de aquí antes de que vuelvan. ¿Es ese el coche de tu padre? Sí, y no le va a gustar nada lo que me has dicho.",
    "fre": "Je ne sais pas de quoi vous parlez. Nous devons partir avant que les autres ne reviennent. C'est la voiture de mon père, et il ne va pas aimer ça, mais oui.",
    "por": "Eu não sei do que você está falando. Temos que sair daqui antes que eles voltem. É o carro do meu pai, e ele não vai gostar de nada disso, mas sim.",
    "ger": "Ich weiß nicht, was du meinst. Wir sind zu spät und die anderen kommen mit dem Auto. Das ist nicht mein Problem, ich hab es dir auf dem Weg gesagt, und du hast ja gelacht.",
    "ita": "Io non so di che cosa parli. Tu e lui siete in ritardo, e la macchina è di mio padre. Non ti piace? Ma sì, mi ha detto che ci sono gli altri con una borsa.",
}


# ------------------------------------------------------------------ telling the language
for code, text in TEXT.items():
    check(cc.language(text * 3) == code and cc.language(text.upper() * 3) == code, f"{code}: told by its words, also in capitals -> {cc.language(text * 3)}")
check(cc.language("Yes. No. Come on!") is None and cc.language("") is None, "too few words: not known, no guess")
check(cc.language("Bzyk brzdęk trzask łubudu " * 20) is None, "no everyday words: not known")
check(cc.language(" ".join(a + " " + b for a, b in zip(TEXT["eng"].split(), TEXT["spa"].split())) * 3) in (None, "eng", "spa"), "a mixture doesn't bring it down")


# ------------------------------------------------------------------ a film with captions as television sends them
HIGH = {v: k for k, v in cc._ACCENTED.items() if v not in " '"}


def coded(text, second=False):
    """The pairs of bytes that show a text, line by line, on the first or the second channel of a field."""
    ch, out = 8 if second else 0, []

    def order(a, b):
        out.extend([(a | ch, b)] * 2)          # always sent twice
    words, lines = text.split(), []
    for w in words:
        if lines and len(lines[-1]) + len(w) < 30:
            lines[-1] += " " + w
        else:
            lines.append(w)
    for line in lines:
        order(0x14, 0x20)
        order(0x14, 0x70)
        pair = []

        def flush():
            if pair:
                out.append((pair[0], pair[1] if len(pair) > 1 else 0))
                pair.clear()
        for x in line:
            if ord(x) < 0x7f and x not in "'*\\^_`{|}~":
                pair.append(ord(x))
            elif x in HIGH:
                pair.append(HIGH[x])
            elif x in cc._SPECIAL:
                flush()
                order(0x11, 0x30 + cc._SPECIAL.index(x))
            else:
                n, at = next(((n, s.index(x)) for n, s in enumerate(cc._MORE) if x in s), (0, 6))
                pair.append(ord("a"))        # a plain letter for old sets, then the right one in its place
                flush()
                order(0x12 + n, 0x20 + at)
            if len(pair) == 2:
                flush()
        flush()
        order(0x14, 0x2f)
    return out


def odd(b):
    return b | (0 if bin(b).count("1") % 2 else 0x80)


def film(path, first=(), second=(), since=0, codec="libx264"):
    """A real film with B-frames. first, second: what the two fields say, over and over."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    raw = os.path.join(T.CFG, "raw.h264")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=160x90:r={RATE}:d={LONG}", "-c:v", "libx264", "-preset", "ultrafast", "-bf", "0", raw], check=True)
    with open(raw, "rb") as f:
        data = f.read()
    out, pos, n = bytearray(), 0, 0
    for m in re.finditer(rb"\x00?\x00\x00\x01[\x01\x21\x41\x61\x05\x25\x45\x65]", data):
        if not data[m.end()] & 0x80:
            continue
        a = first[n % len(first)] if first else (0, 0)
        b = second[n % len(second)] if second and n >= since * RATE else (0, 0)
        n += 1
        body = cc.MARK + bytes([0x42, 0xFF, 0xFC, odd(a[0]), odd(a[1]), 0xFD, odd(b[0]), odd(b[1]), 0xFF])
        out += data[pos:m.start()] + b"\0\0\0\1\x06\x04" + bytes([len(body)]) + body + b"\x80"
        pos = m.start()
    with open(raw, "wb") as f:
        f.write(bytes(out) + data[pos:])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", str(RATE), "-i", raw, "-f", "lavfi", "-i", f"sine=d={LONG}", "-c:v", codec, "-preset", "ultrafast",
                    *(["-x264-params", "bframes=3:keyint=48:scenecut=0"] if codec == "libx264" else ["-x265-params", "log-level=none"]), "-c:a", "aac", path], check=True)
    return path


def heard(p):
    return cc.languages_of(p, media.probe(p)["duration"])


ONE = film(f"{MEDIA}/1/F.mkv", coded(TEXT["eng"]))
check(heard(ONE) == ["eng"], f"English captions, in a film with B-frames -> {heard(ONE)}")
said = cc._spoken(ONE, 5, "h264")
check(list(said) == [1] and "talking about" in said[1] and "going to like this" in " ".join(said[1].split()), f"every letter in its place -> {' '.join(said[1].split())[:80]}")
TWO = film(f"{MEDIA}/2/F.mkv", coded(TEXT["eng"]), coded(TEXT["spa"]))
check(heard(TWO) == ["eng", "spa"], f"two languages, one in each field -> {heard(TWO)}")
said = " ".join(cc._spoken(TWO, 5, "h264")[3].split())
check("qué estás hablando" in said and "¿Es ese" in said, f"letters with accents -> {said[:80]}")
SHARED = film(f"{MEDIA}/3/F.mkv", coded(TEXT["eng"]) + coded(TEXT["fre"], second=True))
check(heard(SHARED) == ["eng", "fre"], f"two languages in one field -> {heard(SHARED)}")
QUIET = film(f"{MEDIA}/4/F.mkv")
check(cc.find(QUIET, LONG) is True and heard(QUIET) == [], f"captions without any text -> {heard(QUIET)}")
ABOUT = film(f"{MEDIA}/5/F.mkv", coded(TEXT["eng"]), [(0x01, 0x03), *[(ord(a), ord(b)) for a, b in zip("no you are the ", "o you are the n")], (0x0f, 0x20)])
check(heard(ABOUT) == ["eng"], f"what's said about the programme isn't a caption -> {heard(ABOUT)}")
MP4 = film(f"{MEDIA}/6/F.mp4", coded(TEXT["ger"]))
check(heard(MP4) == ["ger"], f"an MP4, whose captions can't be cut out, too -> {heard(MP4)}")
with open(f"{T.CFG}/cut.mkv", "wb") as fh, open(ONE, "rb") as src:
    fh.write(src.read()[:60000])
check(isinstance(cc.languages_of(f"{T.CFG}/cut.mkv", LONG), list) and list(cc._blocks(b"\x1a\x45")) == [] and list(cc._blocks(os.urandom(5000))) is not None, "a damaged file does no harm")

# ------------------------------------------------------------------ a check notes it down, also for captions found by 1.0
settings.set("dry_run", False)
settings.set("second_language", "eng")
engine.sync_files = lambda *a, **k: None
for k, p in enumerate((ONE, TWO, SHARED, QUIET, ABOUT, MP4), 1):
    movie(k, p)
sums = T.sums()


def look(*ids):
    for k in ids:
        engine.enqueue("cc_item", "radarr", k)
    T.drain()


look(1, 2, 4, 6)
check([db.jload(state(k)["cc_langs"], None) for k in (1, 2, 4, 6)] == [["eng"], ["eng", "spa"], [], ["ger"]], f"noted down -> {[state(k)['cc_langs'] for k in (1, 2, 4, 6)]}")
asked, real = [], cc.languages_of
cc.languages_of = lambda *a, **k: asked.append(a[0]) or real(*a, **k)
look(1, 2, 4, 6)
check(not asked, f"an unchanged film isn't read again -> {asked}")
db.x("UPDATE files SET cc_langs=NULL WHERE file_id=1")        # as after the update from 1.0
f = db.q1("SELECT * FROM files WHERE file_id=1")
check(not engine.nothing_new("radarr", f, db.q1("SELECT * FROM items WHERE item_id=1")), "captions whose language nobody has looked at aren't left out of “Check everything”")
look(1)
check(len(asked) == 1 and state(1)["cc_langs"] == '["eng"]', "...and are looked at once")
cc.languages_of = real

with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)

    def post(path, *ids):
        return c.post(path, headers=H, json={"app": "radarr", "ids": list(ids)})

    def page(k):
        return c.get(f"/item/radarr/{k}").text
    check("Język: angielski." in page(1) and "Język: angielski, hiszpański." in page(2) and "Język: nieznany." in page(4), "the page of the film says it")
    movie(7, ONE)
    db.x("UPDATE files SET cc=1, cc_sig='x' WHERE file_id=7")
    check("jeszcze nieodczytany" in page(7), "...or that nobody has looked yet")

    # -------------------------------------------------------------- leaving them alone
    def shown():
        html = c.get("/movies?state=cc").text
        return [k for k in range(1, 8) if f'/item/radarr/{k}"' in html]
    check(shown() == [1, 2, 4, 6, 7] and "- pliki z CC w obrazie: 5" in report.text(), f"all are pointed out -> {shown()}")
    check(post("/api/files/cc-ignore", 1, 6).status_code == 200 and shown() == [2, 4, 7] and "- pliki z CC w obrazie: 3" in report.text(), f"ignored: gone from the filter and the report -> {shown()}")
    check("CC w obrazie, ignorowane" in page(1) and "Przestań ignorować" in page(1) and "Wytnij CC" not in page(1).split('id="texts"')[0], "the page still says that they are there, quietly")
    check(post("/api/items/cut-cc", 1, 6).json()["queued"] == 0, "cutting many leaves them out")
    engine.enqueue("cut_cc", "radarr", 1)
    T.drain()
    check(T.sums() == sums and not db.q("SELECT 1 FROM changes"), "...also one that was waiting to be cut")
    look(1)
    check(shown() == [2, 4, 7], "another check changes nothing about it")
    check(post("/api/files/cc-ignore", 3).status_code == 200 and state(3)["cc_ignored"] is None, "where no captions are known there's nothing to ignore")
    db.x("UPDATE files SET cc_sig=NULL WHERE file_id=2")
    check(2 in shown() and "ignorowane" not in page(2).split('id="texts"')[0], "nobody clicked: not ignored, whatever else isn't known")
    post("/api/files/cc-heed", 6)
    check(6 in shown(), "“Stop ignoring” brings them back")
    os.replace(TWO, ONE)
    look(1)
    check(1 in shown() and "Język: angielski, hiszpański." in page(1), "another film in its place is looked at anew")
T.done()
