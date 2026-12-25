"""What a scan of a whole series (279 episodes) showed: noise read as a drift or another cut, a translation vouching for the
subtitles it was made from, a fix for everybody at once.

Run:  python -m tests.test_measure
"""
import json
import random

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import content, languages, results, subs, sync
from app.main import app

FPS = {"24": 24 / 23.976, "23": 23.976 / 24}


# ------------------------------------------------------------------ many lines, rough times
def spots(n, rnd, ratio=1.0, by=0.0, jump=0.0, film=1240):
    """What Whisper gives on real episodes: 5-13 lines a spot, a few tenths off each, now and then a whole second."""
    out = []
    for i in range(n):
        t0, lean = 120 + (film - 270) * (i + .5) / n + rnd.uniform(-30, 30), rnd.gauss(0, .1)
        ts = sorted(rnd.uniform(t0, t0 + 30) for _ in range(rnd.randint(5, 13)))
        pairs = [[t, by + lean + (ratio - 1) * (t - film / 2) + (jump if t0 > film * .55 else 0) +
                  (rnd.uniform(-1, 1) if rnd.random() < .12 else rnd.gauss(0, .22))] for t in ts]
        out.append({"status": "ok", "mode": "text", "t": sorted(ts)[len(ts) // 2], "at": t0, "len": 30, "pairs": pairs,
                    "offset": sorted(o for _, o in pairs)[len(pairs) // 2]})
    return out


class Paper(sync.Checker):
    """A check whose spots are already known."""

    def __init__(self, windows, film=1240):
        super().__init__(lambda *_: None, subs.Subtitle("srt", [subs.Cue(t, t + 2, "a line of talk here") for t in range(20, film - 20, 5)]),
                         "eng", "eng", film, sync.Config(), transcribe=1, vad=1)
        self.windows = windows

    def measure(self, t0):
        return {"status": "unclear", "t": t0, "at": t0, "len": 30}


def verdicts(**kw):
    out = []
    for seed in range(60):
        p = Paper(sorted(spots(10, random.Random(seed), **kw), key=lambda w: w["t"]))
        v = p.classify_lines(p.windows, p.tol)
        out.append(v["kind"].replace("unclear", "review") + (" " + v["fps"] if v["fps"] else ""))
    return {k: out.count(k) for k in set(out)}


for kw, want, what in (({}, "in_sync", "in sync"), ({"by": 1.0}, "offset", "1 s late"), ({"ratio": FPS["24"], "by": .1}, "drift 24 → 23.976 fps", "a slow drift"),
                       ({"ratio": FPS["23"], "by": .1}, "drift 23.976 → 24 fps", "the other way"), ({"jump": 1.2}, "cut", "another cut")):
    got = verdicts(**kw)
    check(got.get(want, 0) >= 48 and not set(got) - {want, "review"}, f"60 films, {what}: right or left to you, never something else -> {got}")
for where, film_ in ((.85, 5400), (.85, 1500), (.08, 5400)):       # the jump is seen at one or two spots only
    wrong = 0
    for seed in range(60):
        w = spots(10, random.Random(seed), film=film_)
        for x in w:
            if (x["t"] > film_ * where) == (where > .5):
                x["offset"], x["pairs"] = x["offset"] + 5, [[t, o + 5] for t, o in x["pairs"]]
                x["spread"] = .2
        v = Paper(w, film_).classify_lines(w, .35)
        wrong += v["kind"] not in ("cut", "unclear") and any(abs(x["offset"]) > 3 for x in w)
    check(wrong == 0, f"a part 5 s off is never thrown out as noise ({where:.0%} of {film_ // 60} min) -> {wrong} of 60")
got = {}
for seed in range(60):
    w = spots(10, random.Random(seed), by=.5, film=600)
    v = Paper(w, 600).classify_lines(w, .35)
    got[v["fps"] or v["kind"]] = got.get(v["fps"] or v["kind"], 0) + 1
check(not set(got) - {"offset", "unclear", "review", "in_sync"}, f"10 minutes: a drift smaller than the noise isn't claimed -> {got}")
more = {}
for seed in range(60):          # still not clear at ten spots: fifteen
    v = Paper([], 1240).classify_lines(sorted(spots(15, random.Random(seed), ratio=FPS["24"], by=.1), key=lambda w: w["t"]), .35)
    more[v["fps"] or v["kind"]] = more.get(v["fps"] or v["kind"], 0) + 1
check(more.get("24 → 23.976 fps", 0) >= 54 and not set(more) - {"24 → 23.976 fps", "unclear", "review"}, f"five more spots settle most of the unclear ones -> {more}")
v = Paper([]).classify_lines(sorted(spots(10, random.Random(3), ratio=1.0005 + .01), key=lambda w: w["t"]), .35)
check(v["kind"] == "drift" and not v["fps"] and not sync.sure(v), f"a ratio nobody knows is found, but never corrected wholesale -> {v['detail']}")


def by_rhythm(*pairs, film=1240, length=120):
    p = Paper([{"status": "ok", "mode": "timing", "t": t, "at": t - 60, "len": length, "offset": o} for t, o in pairs], film)
    p.text_ok = False
    return p.enough(p.classify(p.windows, p.tol))


wrong = 0
for seed in range(60):
    rnd = random.Random(seed)
    w = sorted(spots(15, rnd), key=lambda x: x["t"])
    for x in w:
        by = rnd.uniform(-3.5, 3.5)
        x["offset"], x["pairs"], x["spread"] = x["offset"] + by, [[t, o + by] for t, o in x["pairs"]], .2
    wrong += Paper(w).classify_lines(w, .35)["kind"] != "unclear"
check(wrong <= 1, f"times all over the place aren't any kind of cut or drift -> {wrong} of 60")
v = by_rhythm((500, 1.36), (580, .75), (654, .19))
check(v["kind"] == "review", f"S12E05: a drift seen in two and a half minutes only -> {v['kind']}: {v['detail']}")
v = by_rhythm((200, .09), (420, .12), (640, .74), (860, .3), (1080, .35))
check(v["kind"] != "cut", f"S09E07: one step between rough numbers isn't another cut -> {v['kind']}: {v['detail']}")
v = by_rhythm((200, -.65), (420, -.33), (640, 0), (860, .3), (1080, .62))
check(v["kind"] in ("review",) or v["fps"], f"a small drift of no known kind, by rhythm: yours to judge -> {v['kind']}: {v['detail']}")
v = by_rhythm((200, .28), (420, .27), (640, .28), (860, .16), (1080, .32))
check("+0.32s at 18:00. The limit is +0.30s" in v["detail"], f"S10E21: the spot beyond the limit is named, with the limit -> {v['detail']}")
check("w 18:00 różnica to +0,32 s, a granica +0,30 s" in T.shown(v["detail"]), f"...in Polish too -> {T.shown(v['detail'])}")

# ------------------------------------------------------------------ a translation says nothing about the original
settings.set("second_language", "eng")
settings.set("dry_run", True)
EN = T.talk(1500)
PL = [(a, b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(EN)]
SIGNED = [(0.0, 3.0, "# Subtitles translated with gemini-2.5-flash #"), *PL]
T.Speech(EN).install(1500)
n = 0


def film(pl, en, audio=(("eng", 1, ""),), check_it=True, **other):
    global n
    n += 1
    folder = f"{MEDIA}/m{n}"
    movie(n, T.mkv(f"{folder}/F.mkv", audio, seconds=12))
    for name, cues in {"pl": pl, "en": en, **{k.replace("_", "."): c for k, c in other.items()}}.items():
        if cues:
            T.write(f"{folder}/F.{name}.srt", cues)
    if check_it:
        engine.enqueue("check_now", "radarr", n)
        T.drain()
    r = results.rows("radarr", n)
    return [(r[c]["status"], json.loads(r[c]["verdict"]) if r[c]["verdict"] else {}, T.shown(r[c]["detail"] or "")) for c in ("pol", "eng")]


late = 24 / 23.976
pl, en = film(T.shifted(PL, -.7, late), T.shifted(EN, -.7, late))
check(en[0] == "out_of_sync" and en[1]["fps"] == "24 → 23.976 fps" and en[1]["firm"], f"season 7: English drifts, and the words prove it -> {en[2]}")
check(pl[0] == "out_of_sync" and pl[1]["fps"] == "24 → 23.976 fps" and pl[1]["ref"] == "eng" and sync.sure(pl[1]),
      f"...so does the Polish made from it, although the rhythm alone is too rough to tell -> {pl[2]}")
check(sync.sure(en[1]), "both may be corrected together with others")
pl, en = film(T.shifted(PL, -1.05, late), T.shifted(EN, -1.05, late))
check(en[1]["kind"] == pl[1]["kind"] and en[1]["fps"] == pl[1]["fps"] and pl[1]["mode"] == "same" and pl[0] == en[0], f"S07E01: the same times always get the same result, also just inside the limit -> {en[2]} / {pl[2]}")
check("Te same czasy co w napisach: angielski" in pl[2], "...and it says why")


def parts(cues):
    return [(a + d, e + d, t) for a, e, t in cues for d in [.8 if a < 330 else -.4 if a < 900 else .7]]


pl, en = film(parts(PL), parts(EN))
check(en[1]["kind"] == pl[1]["kind"] and en[1]["segments"] == pl[1]["segments"] and en[0] == pl[0], f"S12E24: another cut in English is the same other cut in Polish -> {en[2]} / {pl[2]}")
cut_film, cut_kind = n, en[1]["kind"]
pl, en = film([(a + .5, e + .5, t) for a, e, t in PL[:len(PL) // 2]] + PL[len(PL) // 2:], EN)
check(pl[1].get("mode") != "same", f"half of the lines moved: measured on their own -> {pl[2]}")
pl, en = film(PL[:len(PL) // 2] + [(a, e, "What are you doing with the car?") for a, e, _ in PL[len(PL) // 2:]], EN)
check(content.untranslated(pl[1]["content"]) >= 20 and pl[0] == "in_sync", f"S03E17: half of it left in English -> {pl[1]['content']}")
half = n
pl, en = film(T.shifted(PL, 1.0), EN)
check(en[0] == "in_sync" and pl[0] == "out_of_sync" and abs(pl[1]["offset"] - 1) < .1, f"only the Polish is late, by exactly 1 s -> {pl[2]}")
pl, en = film(PL, T.shifted(EN, 2.0))
check(pl[0] == "in_sync" and en[0] == "out_of_sync", f"only the English is late -> {pl[2]} / {en[2]}")
pl, en = film(T.shifted(PL, 1.0), None)
check(pl[0] == "out_of_sync" and not sync.sure(pl[1]), "by the rhythm of speech alone: Fix works, but not for many at once")

for by in (1.0, .4, -2.5, 0.0):
    w = sync.compare(subs.parse(T.fixtures.srt(EN), "srt"), 0.0, subs.parse(T.fixtures.srt(T.shifted(PL, by)), "srt"), "pol", 1500, sync.Config())
    check(abs((w["offset"] or 0) - by) < .01 and all(x["offset"] == x["offset"] for x in w["windows"] if x["status"] == "ok"),
          f"line for line the same, {by:+.1f} s: measured exactly -> {w['kind']} {w['offset']}")

pl, en = film(None, [(a + (5 if a > 1190 else 0), e + (5 if a > 1190 else 0), t) for a, e, t in EN])
check(en[0] in ("out_of_sync", "review") and en[1]["kind"] in ("cut", "unclear"), f"the last fifth is 5 s late: that's not in sync -> {en[2]}")

# ------------------------------------------------------------------ an audio track without a language
pl, en = film(PL, EN, audio=(("und", 1, ""),))
check(en[0] == "in_sync" and pl[0] == "in_sync", f"the words show that the track is the original, so Polish is measured with it -> {pl[2]}")
pl, en = film(PL, None, audio=(("und", 1, ""),))
check(pl[0] == "review", f"without English nobody knows that: it may be a voice-over -> {pl[2]}")

# ------------------------------------------------------------------ the good file is the second one
pl, en = film(T.shifted(PL, 1.0), T.shifted(EN, 6.0), en_hi=EN)
check(pl[0] == "out_of_sync" and pl[1].get("ref") == "eng" and abs(pl[1]["offset"] - 1) < .1, f"it still serves for comparing -> {pl[2]}")

# ------------------------------------------------------------------ who translated it
check(content.machine(subs.parse(T.fixtures.srt(SIGNED), "srt").cues) == "gemini-2.5-flash", "Bazarr's signature is recognised")
check(not content.machine([subs.Cue(1, 2, "He translated with great care, Google it"), subs.Cue(3, 4, "Translated by Jan Kowalski")]), "...a person's isn't one")
for text, want in (("# Subtitles translated with x-ai/grok-4 # ", "x-ai/grok-4"), ("Translated by Claude Bernard", ""), ("Translated by Bingham & Sons", ""),
                   ("It was translated by Claude himself.", ""), ("Translated with love by Ai Kobayashi", ""), ("Translated by Google Translate", "Google Translate"),
                   ("Translated by GPT-4o", "GPT-4o")):
    check(content.machine([subs.Cue(1, 2, text)]) == want, f"signature: {text} -> {want or 'a person'}")
b = FakeBazarr(delay=.1).install()
for k, v in {"bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False}.items():
    settings.set(k, v)
b.history = []
pl, en = film(PL, EN)
check(not pl[1]["machine"], "the same times alone prove nothing: people translate from ready subtitles, too")
b.history = [{"action": 6, "subtitles_path": f"/data/m{n + 1}/F.pl.srt"}, {"action": 1, "provider": "x", "subs_id": "1", "subtitles_path": "/F.pl.srt"}]
pl, en = film(PL, EN)
check(pl[1]["machine"] == "Bazarr" and not en[1]["machine"], "Bazarr's history says it translated this file")
b.history.reverse()
pl, en = film(PL, EN)
check(not pl[1]["machine"], "...but downloaded another one since")
b.history = []
pl, en = film(SIGNED, EN)
check(pl[1]["machine"] == "gemini-2.5-flash", "the signature needs no history")
HUMAN = [(a + .08, e, f"Ludzki przekład {i}") for i, (a, e, _) in enumerate(EN)]

with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)

    def post(url, **body):
        r = c.post(url, headers=H, json=body)
        T.drain()
        return r
    page = c.get(f"/item/radarr/{half}").text
    check("Część tych napisów nie jest przetłumaczona" in page and "Nieprzetłumaczone w części" in page, "half of it in English: said where nobody misses it")
    if cut_kind == "cut":
        post("/api/files/fix", app="radarr", ids=[cut_film], lang="pol")
        got = results.rows("radarr", cut_film)["pol"]
        check(got["status"] == "out_of_sync" and db.q1("SELECT 1 FROM planned WHERE file_id=? AND lang='pol'", (cut_film,)), f"the fix of that other cut is worked out and confirmed -> {T.shown(got['detail'])}")
        db.x("DELETE FROM planned")
    results.change("radarr", half, detail="Cancelled by you on the Tasks page.")
    seen, real = [], T.engine_mod.Engine.check_language
    T.engine_mod.Engine.check_language = lambda *a: seen.append(results.rows("radarr", half)["pol"]["detail"])
    post("/api/files/check", app="radarr", ids=[half])
    T.engine_mod.Engine.check_language = real
    check(seen[0] == "", "“Cancelled by you” goes away as soon as the next check starts")
    page = c.get(f"/item/radarr/{n}").text
    check("Tłumaczenie maszynowe (gemini-2.5-flash)" in page and "Szukaj ludzkiego tłumaczenia" in page, "the page says so and offers to look for people's work")
    check(post("/api/files/human", app="radarr", ids=[n]).status_code == 400, "dry run: nobody is asked")
    settings.set("dry_run", False)
    path = f"{MEDIA}/m{n}/F.pl.srt"
    was = open(path, "rb").read()
    b.offers = [offer("a")]
    b.write = lambda what: T.write(path, SIGNED[:-1])
    post("/api/files/human", app="radarr", ids=[n], lang="pol")
    r = results.rows("radarr", n)["pol"]
    why = results.why_failed("radarr", n, "pol")
    check(open(path, "rb").read() == was and r["status"] == "in_sync" and "Obecne napisy zostają" in T.shown(why["why"]), f"only another machine translation: all stays -> {T.shown(why['why'])}")
    b.offers = [offer("b")]
    b.write = lambda what: T.write(path, T.shifted(HUMAN, 1.5))
    post("/api/files/human", app="radarr", ids=[n], lang="pol")
    r = results.rows("radarr", n)["pol"]
    text = open(path, encoding="utf-8").read()
    check(r["status"] == "replaced" and "Ludzki przekład 7" in text and not (json.loads(r["verdict"]) or {}).get("machine"), f"a person's, 1.5 s late: taken and corrected -> {T.shown(r['detail'])}")
    check(abs(subs.parse(text, "srt").cues[0].start - EN[0][0]) < .25, "...to the right times")
    engine.enqueue("restore", db.q1("SELECT MAX(id) i FROM changes WHERE status='active'")["i"])
    T.drain()
    check(open(path, "rb").read() == was, "undone: the translation is back, byte for byte")
    settings.set("bazarr_url", "")

    # -------------------------------------------------------------- the mark stays
    settings.set("bazarr_url", "http://bazarr.test")
    b.history = [{"action": 6, "subtitles_path": f"/data/m{n + 1}/F.pl.srt"}]
    film(PL, EN)
    c.post("/api/rate/good", json={"app": "radarr", "file_id": n, "lang": "eng"}, headers=H)
    T.drain()
    check(json.loads(results.rows("radarr", n)["pol"]["verdict"])["machine"] == "Bazarr", "judging English doesn't wipe the mark off the Polish")
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    check(json.loads(results.rows("radarr", n)["pol"]["verdict"])["machine"] == "Bazarr", "...nor does measuring it again")

    # -------------------------------------------------------------- stopped just as Bazarr finishes
    settings.set("dry_run", False)
    film(SIGNED, EN)
    path = f"{MEDIA}/m{n}/F.pl.srt"
    was = open(path, "rb").read()
    b.offers, wait = [offer("z")], T.engine_mod.bazarr.Bazarr.wait
    b.write = lambda what: T.write(path, T.shifted(HUMAN, 9))

    def stopped(self, order, *a, **kw):
        wait(self, order, *a, **kw)
        raise T.engine_mod.Cancelled
    T.engine_mod.bazarr.Bazarr.wait = stopped
    engine.enqueue("human_now", "radarr", n, "pol")
    T.drain()
    T.engine_mod.bazarr.Bazarr.wait = wait
    check(open(path, "rb").read() == was, "stopped at that very moment: the subtitles you had are back")
    settings.set("bazarr_url", "")

    # -------------------------------------------------------------- many at once
    settings.set("dry_run", True)
    film(T.shifted(PL, 1.0), EN)
    sure = n
    film(T.shifted(PL, 1.0), None)
    unsure = n
    film(T.shifted(PL, 1.0), T.shifted(EN, 1.0))
    both = n
    r = post("/api/files/fix", app="radarr", ids=[sure, unsure, both]).json()
    planned = {(p["file_id"], p["lang"]) for p in db.q("SELECT file_id, lang FROM planned")}
    check(r["queued"] == 2 and r["left"] == 1 and planned == {(sure, "pol"), (both, "pol"), (both, "eng")}, f"only what's beyond doubt goes on the list -> {r}, {planned}")
    film(T.shifted(PL, 1.0), EN)
    page = c.get(f"/item/radarr/{n}").text
    check('"sure":true' in page, "the button for many says so, even when there's one file")
    v = json.loads(results.rows("radarr", n)["pol"]["verdict"])
    results.put("radarr", n, "pol", status="out_of_sync", verdict=json.dumps({**v, "strong": False}))
    check(post("/api/files/fix", app="radarr", ids=[n], sure=True).json() == {"ok": True, "queued": 0, "left": 1}, "...and the server keeps to it")
    r = post("/api/items/fix", app="radarr", ids=[unsure]).json()
    check(r["queued"] == 0 and r["left"] == 1, "...from the library, too")
    post("/api/files/fix", app="radarr", ids=[unsure], lang="pol")
    check(db.q1("SELECT 1 FROM planned WHERE file_id=?", (unsure,)), "one file, one click: that's your decision")
    old = json.loads(results.rows("radarr", sure)["pol"]["verdict"])
    results.put("radarr", sure, "pol", status="out_of_sync", verdict=json.dumps({k: x for k, x in old.items() if k not in ("firm", "strong")}))
    check(post("/api/files/fix", app="radarr", ids=[sure, both]).json()["left"] >= 1, "a result from an older version isn't trusted wholesale: check again first")

# ------------------------------------------------------------------ uncertain means yours
settings.set("bazarr_url", "http://bazarr.test")
settings.set("bazarr_replace", True)
settings.set("dry_run", False)
real, calls = sync.check, len(b.changes())
sync.check = lambda *a, **kw: {**real(*a, **kw), "kind": "unclear", "firm": False, "detail": "The gaps don't follow a pattern that can be fixed by shifting or stretching."}
pl, en = film(None, EN)
sync.check = real
check(en[0] == "review" and len(b.changes()) == calls, f"an unclear measurement doesn't send for a replacement -> {en[0]}")
# ------------------------------------------------------------------ "72 of 71 line starts"
ref = sync.np.cumsum(sync.np.random.default_rng(1).uniform(1.5, 6, 60))
mine = sync.np.sort(sync.np.concatenate([ref, ref[::6] + .2]))      # a few lines split in two: both parts start close to the same line
gap, together, of = sync.line_gap(ref, mine, 0.0, 240.0, 30.0)
check(abs(gap) < .1 and together <= of, f"never more lines together than there are -> {together} of {of}")

T.done()
