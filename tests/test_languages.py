"""Polish and English at once: a result for each, Polish compared with English, files where subtitles don't matter.

Run:  python -m tests.test_languages
"""
import json
import os
import random
from html import unescape

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import history, languages, results, sync
from app.main import app
from fastapi.testclient import TestClient

settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
LEKTOR, ORIG = ("pol", 1, "Lektor"), ("eng", 0, "")
EN = T.talk(3000)
OTHER = T.talk(3000, 77)
PROBE = T.engine_mod.media.probe
n = 0


def translated(cues, seed=5):
    """A Polish version: some lines joined, some left out, starts a little different."""
    rnd, out, i = random.Random(seed), [], 0
    while i < len(cues):
        a, b, _ = cues[i]
        if rnd.random() < 0.3 and i + 1 < len(cues) and cues[i + 1][0] - b < 1.5:
            i += 1
            b = cues[i][1]
        i += 1
        if rnd.random() > 0.05:
            out.append((a + rnd.gauss(0, 0.1), b, f"Polska kwestia numer {i}, żółć"))
    return out


PL = translated(EN)


def run(pl=None, en=None, tracks=(ORIG,), speech=(EN,), original="English", quiet=False, job="check"):
    """Check one film. quiet: the rhythm of speech tells nothing (music all the way), as in one comedy."""
    global n
    n += 1
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", tracks)
    for code, cues in (("pl", pl), ("en", en)):
        if cues:
            T.write(f"{MEDIA}/{n}/F.{code}.srt", cues)
    movie(n, video, original=original)
    s = T.Speech(*speech).install()
    if quiet:
        T.engine_mod.asr.backend.vad = lambda samples: [(0.0, samples.size / T.SR)]
    T.engine_mod.media.probe = lambda p: {**PROBE(p), "duration": 3000}
    engine.enqueue(job, "radarr", n)
    T.drain()
    r = results.rows("radarr", n)
    run.speech = s
    return r["pol"], r["eng"], state(n)


def kinds(*rs):
    return " / ".join(f"{r['status']}: {(r['detail'] or '')[:150]}" for r in rs)


# ------------------------------------------------------------------ one result each
pl, en, f = run(PL, EN)
check((pl["status"], en["status"], f["status"]) == ("in_sync", "in_sync", "in_sync"), f"both fine -> {kinds(pl, en)}")
check("Zgadza się z napisami: angielski" in T.shown(pl["detail"]), "the Polish result was confirmed by the English one")
pl, en, f = run(T.shifted(PL, 2.0), EN)
check(pl["status"] == "out_of_sync" and en["status"] == "in_sync", f"only the Polish one is late -> {kinds(pl, en)}")
check(f["status"] == "out_of_sync", "the library shows the worse of the two")
pl, en, f = run(None, EN)
check(pl["status"] == "missing" and en["status"] == "in_sync" and f["status"] == "missing", f"no Polish subtitle -> {kinds(pl, en)}")

# ------------------------------------------------------------------ Polish against English (a film with music all the way)
pl, en, f = run(PL, T.shifted(EN, -0.46), quiet=True)
check(en["status"] == "in_sync" and pl["status"] == "in_sync", f"the audio can't decide, the English subtitle can -> {kinds(pl)}")
v = json.loads(pl["verdict"])
check(v["mode"] == "lines" and v["ref"] == "eng" and v["audio_windows"], "...and the result says so")
pl, en, f = run(PL, EN, quiet=True)
check(pl["status"] == "in_sync", f"English exactly on time -> {kinds(pl)}")
pl, en, f = run(T.shifted(PL, 1.5), EN, quiet=True)
check(pl["status"] == "out_of_sync" and abs(json.loads(pl["verdict"])["offset"] - 1.5) < 0.15, f"late against English -> {kinds(pl)}")
check(not sync.auto_ok(json.loads(pl["verdict"])), "such a fix always waits for a click")
pl, en, f = run(T.shifted(PL, 0, 24 / 23.976), EN, quiet=True)
check(json.loads(pl["verdict"])["fps"] == "24 → 23.976 fps", f"a framerate mix-up shows too -> {kinds(pl)}")
for name, cues in (("another film", translated(OTHER)), ("another film, moved", T.shifted(translated(OTHER), 7))):
    for q in (True, False):
        pl, en, f = run(cues, EN, quiet=q)
        check(pl["status"] == "review", f"{name}, {'no usable audio' if q else 'normal audio'}: never in sync -> {kinds(pl)}")
pl, en, f = run(PL, T.shifted(EN, 3), quiet=True)
check(en["status"] == "out_of_sync" and pl["status"] == "in_sync" and json.loads(pl["verdict"])["ref"] == "eng",
      f"English is off, but its words tell by how much: Polish is compared with where the lines should be -> {kinds(pl, en)}")
pl, en, f = run(PL, None, quiet=True)
check(pl["status"] == "review" and en["status"] == "missing", f"no English one: review -> {kinds(pl)}")

# ------------------------------------------------------------------ two measurements that contradict each other
real = sync.check


def fooled(clip_fn, sub, lang, audio, *a, **kw):
    v = real(clip_fn, sub, lang, audio, *a, **kw)
    return {**v, "kind": "in_sync", "offset": 0.0, "detail": "fine by the audio"} if lang == "pol" else v


sync.check = fooled
pl, en, f = run(T.shifted(PL, 2.0), EN)
sync.check = real
check(pl["status"] == "review" and "sprzeczne" in T.shown(pl["detail"]), f"the audio and the English subtitle disagree -> {kinds(pl)}")

# ------------------------------------------------------------------ B40: English is measured first, so when only Polish was clear, nobody
# compared the two (film C)


def lost(clip_fn, sub, lang, audio, *a, **kw):
    v = real(clip_fn, sub, lang, audio, *a, **kw)
    return {**v, "kind": "review", "detail": "In sync at most spots (-0.01s), but +0.55s at one of them."} if lang == "eng" else v


sync.check = lost
db.x("DELETE FROM activity")
pl, en, f = run(PL, EN)
check(pl["status"] == en["status"] == "in_sync" and json.loads(en["verdict"])["ref"] == "pol", f"Polish is certain, English fits it -> {kinds(pl, en)}")
check(not db.q("SELECT * FROM activity WHERE kind='review'"), "...so nobody is asked to judge it")
pl, en, f = run(PL, T.shifted(EN, 2.0))
check(en["status"] == "out_of_sync" and pl["status"] == "in_sync", f"English 2 s late: found through Polish -> {kinds(pl, en)}")
pl, en, f = run(PL, translated(OTHER))
check(en["status"] == "review" and pl["status"] == "in_sync", f"English of another film still waits for you -> {kinds(en)}")
check(len(db.q("SELECT * FROM activity WHERE kind='review'")) == 1, "...and that is said once")
sync.check = real

# ------------------------------------------------------------------ B41: a fix proposed from the sound is compared too (film C)
CUT = {"kind": "cut", "offset": None, "segments": [{"until": 1500, "offset": -0.035}, {"until": None, "offset": 0.33}],
       "detail": "Subtitles were timed for a different cut: 2 parts (-0.0s, +0.3s)."}


def small_cut(clip_fn, sub, lang, audio, *a, **kw):
    v = real(clip_fn, sub, lang, audio, *a, **kw)
    return {**v, **CUT, "firm": False} if lang == "eng" else v


sync.check = small_cut
db.x("DELETE FROM activity")
pl, en, f = run(PL, EN)
check(pl["status"] == "in_sync" and en["status"] == "review" and "sprzeczne" in T.shown(en["detail"]),
      f"B41: the sound says two parts, Polish says it fits: you decide -> {kinds(pl, en)}")
check(len(db.q("SELECT * FROM activity WHERE kind='review'")) == 1, "...and that is said once")
sync.check = real
pl, en, f = run(PL, T.shifted(EN, 2.0))
check(pl["status"] == "in_sync" and en["status"] == "out_of_sync" and json.loads(en["verdict"])["kind"] == "offset",
      f"English really 2 s late: the proposal stays -> {kinds(pl, en)}")

# ------------------------------------------------------------------ Polish audio
pl, en, f = run(PL, EN, tracks=[LEKTOR], speech=[EN])
check((pl["status"], en["status"], f["status"]) == ("na", "na", "na") and not run.speech.used, f"dubbing only: neither matters -> {kinds(pl)}")
pl, en, f = run(None, EN, tracks=[LEKTOR, ORIG], speech=[OTHER, EN])
check(pl["status"] == "na" and en["status"] == "in_sync" and f["status"] == "in_sync", f"voice-over, no Polish subtitle: not missing -> {kinds(pl, en)}")
pl, en, f = run(PL, EN, tracks=[LEKTOR, ORIG], speech=[OTHER, EN])
check(pl["status"] == en["status"] == "in_sync" and set(run.speech.used) == {1}, "voice-over and subtitles: checked with the original track")
pl, en, f = run(PL, None, tracks=[("pol", 1, "")], original="Polish")
check(pl["status"] == en["status"] == "na", f"a Polish production -> {kinds(pl, en)}")

# ------------------------------------------------------------------ fixing one language
settings.set("dry_run", False)
pl, en, f = run(T.shifted(PL, 1.5), T.shifted(EN, 2.0), quiet=False)
m = n
before = T.sums(f"{MEDIA}/{m}")
engine.enqueue("fix_now", "radarr", m, "eng")
T.drain()
r, after = results.rows("radarr", m), T.sums(f"{MEDIA}/{m}")
check(r["eng"]["status"] == "fixed" and r["pol"]["status"] == "out_of_sync", f"Fix on English leaves Polish alone -> {kinds(r['pol'], r['eng'])}")
check(after["F.pl.srt"] == before["F.pl.srt"] and after["F.en.srt"] != before["F.en.srt"], "only the English file was written")
check(r["pol"]["sig"] == r["eng"]["sig"] == T.engine_mod.local_sig(f"{MEDIA}/{m}/F.mkv"), "and Polish needn't be measured again for that")
engine.enqueue("restore", db.q1("SELECT MAX(id) i FROM changes")["i"])
T.drain()
r = results.rows("radarr", m)
check(r["eng"]["status"] == "ignored" and r["pol"]["status"] == "out_of_sync" and T.sums(f"{MEDIA}/{m}")["F.en.srt"] == before["F.en.srt"],
      f"Restore undoes that language only -> {r['pol']['status']}, {r['eng']['status']}")

pl, en, f = run(T.shifted(PL, 1.5), EN, quiet=True)
engine.enqueue("fix_now", "radarr", n, "pol")
T.drain()
r = results.rows("radarr", n)
check(r["pol"]["status"] == "fixed", f"a fix found by comparing is confirmed the same way -> {kinds(r['pol'])}")
settings.set("dry_run", True)

# ------------------------------------------------------------------ the data script
from app import timings  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402

T.Speech(EN).install()
timings.media.audio = lambda path, track, start, length: T.engine_mod.engine.clip_fn(path, track)(start, length)
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
    timings.main("Film 1")
d = json.loads(out.getvalue())[0]
check(len(d["speech"]) > 500 and len(d["subtitles"]["pol"]["cues"]) > 300 and d["subtitles"]["eng"]["windows"] and d["reference"] == "eng",
      f"timings of one film: {len(d['speech'])} stretches of speech")
check("kwestia" not in out.getvalue() and "lines matched" not in out.getvalue() and "F.mkv" not in out.getvalue() and
      not any(t.split()[0] in out.getvalue() for _, _, t in EN[:20]), "no words, no file names")

# ------------------------------------------------------------------ pages and buttons
with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)
    html = unescape(c.get(f"/item/radarr/{m}").text)
    check('"lang":"pol"' in html and '"lang":"eng"' in html and "Sprawdzane: polski, angielski" in html, "the page has a row for each language")
    check("zbyt wczesne najwyżej o 0,70 s, spóźnione najwyżej o 0,30 s" in html, "...and shows the limits that were used")
    q = c.get("/queue?tab=out_of_sync").text
    check(q.count(f'/item/radarr/{m}"') == 1 and ">PL<" in q, "the list names the language")
    check("Nie dotyczy" not in q + c.get("/queue?tab=missing").text, "files that don't matter are in no list")
    c.post("/api/files/ignore", headers=H, json={"app": "radarr", "ids": [1], "lang": "pol"})
    r = results.rows("radarr", 1)
    check(r["pol"]["status"] == "ignored" and r["eng"]["status"] == "in_sync", "Ignore is about one language")
    c.post("/api/files/check", headers=H, json={"app": "radarr", "ids": [1], "lang": "../x"})
    T.Speech(EN).install()
    T.drain()
    check(results.rows("radarr", 1)["pol"]["status"] == "in_sync", "Check brings it back")
    check(c.post("/api/settings", headers=H, json={"second_language": "xx"}).status_code == 400, "an unknown language is refused")
    c.post("/api/settings", headers=H, json={"second_language": ""})
    check(state(3)["status"] == "missing" and languages.wanted() == ["pol"], "one language: its result is the file's")
    c.post("/api/settings", headers=H, json={"subtitle_language": "eng"})
    check(state(3)["status"] == "in_sync", "another one: its own result shows")
    c.post("/api/settings", headers=H, json={"subtitle_language": "pol", "second_language": "eng"})
    check(state(3)["status"] == "missing", "both: the worse one again")
    page = c.get("/settings").text
    check(page.count('name="languages"') == 2 and 'name="accept_early"' in page, "the settings are on the page")
    # B26: a result that writes nothing to Activity (in sync) still has to reach an open page
    was = c.get("/api/status").json()
    c.post("/api/files/check", headers=H, json={"app": "radarr", "ids": [1]})        # the button: an unchanged file is measured, too
    T.Speech(EN).install()
    T.drain()
    now = c.get("/api/status").json()
    check(was["activity"] == now["activity"] and was.get("results") != now.get("results"), "B26: open pages hear about every new result")
    js = c.get("/static/app.js").text
    check("st.results" in js and "details[open] details[open]" not in js, "B26: open sections don't hold the refresh back")

# ================================================================== your own verdict "it fits": it stays, and it helps the
# other language of the same film, which is still measured by itself
c = TestClient(app).__enter__()
H = T.login(c)
settings.set("dry_run", True)


def film(pl, en, quiet=True):
    """A film whose sound says nothing for certain; both subtitles are left for you."""
    run(pl, en, quiet=quiet)
    n = db.q1("SELECT MAX(file_id) n FROM files WHERE app='radarr'")["n"]
    hard = {"kind": "review", "windows": [], "detail": "Only 0 usable spot(s) out of 20 tried (17 had no clear dialogue). Not enough to judge, so nothing was changed."}
    for code in ("pol", "eng"):
        results.put("radarr", n, code, status="review", detail=hard["detail"], verdict=json.dumps(hard))
    return n


def good(n, lang, action="good"):
    r = c.post(f"/api/rate/{action}", json={"app": "radarr", "file_id": n, "lang": lang}, headers=H)
    T.drain()
    r2 = results.rows("radarr", n)
    return r.status_code, r2["pol"], r2["eng"]


# ------------------------------------------------------------------ one verdict helps the other language
joined = sum(1 for a in PL if any(a[0] - .5 < b[0] - 1 and b[1] <= a[1] + .5 for b in EN))
check(len(PL) < len(EN) * .85 and joined > 50, f"the Polish version joins many short English lines -> {len(PL)} lines for {len(EN)}, {joined} joined")
n = film(PL, EN)
before = T.sums(f"{MEDIA}/{n}")
_, pl, en = good(n, "eng")
check(en["status"] == "in_sync" and pl["status"] == "in_sync" and "Porównano" not in T.shown(en["detail"]), f"English judged by ear, Polish lines up with it -> {kinds(pl, en)}")
v = json.loads(pl["verdict"])
check(v["ref"] == "eng" and v["mode"] == "lines", "...and the result says what it was compared with")
results.put("radarr", n, "pol", verdict=json.dumps({**v, "audio_windows": [{"t": 700, "status": "ok", "offset": 1.2, "note": "4 lines matched"}]}))
page = unescape(c.get(f"/item/radarr/{n}").text)
check("Sam dźwięk" in page and "+1,20 s" in page, "the page also shows what the sound alone had said")
n = film(T.shifted(PL, 2.0), EN)
_, pl, en = good(n, "eng")
check(pl["status"] == "out_of_sync" and en["status"] == "in_sync" and T.sums(f"{MEDIA}/{n}").keys() == before.keys(),
      f"Polish 2 s late: found, and it waits for your click -> {kinds(pl)}")
n = film(translated(OTHER), EN)
_, pl, en = good(n, "eng")
check(pl["status"] == "review", f"Polish of another film: your verdict on English doesn't vouch for it -> {kinds(pl)}")
n = film(PL, EN)
_, pl, en = good(n, "pol")
check(pl["status"] == en["status"] == "in_sync", f"the other way round works too -> {kinds(pl, en)}")
n = film(PL, EN)
results.put("radarr", n, "pol", detail="Dwa pomiary są sprzeczne. Według dźwięku: x")
_, pl, en = good(n, "eng")
check(pl["status"] == "review", "two measurements that contradict each other still wait for you")

for planned in (False, True):
    n = film(PL, EN)
    hard = json.loads(results.rows("radarr", n)["eng"]["verdict"])
    results.put("radarr", n, "eng", status="out_of_sync", detail=CUT["detail"], verdict=json.dumps({**hard, **CUT}))
    if planned:
        history.plan("radarr", n, "eng", "F.en.srt", "x", "sha", [])
    _, pl, en = good(n, "pol")
    if planned:
        check(en["status"] == "out_of_sync" and history.planned() and en["detail"] == CUT["detail"], f"a change you already planned is left alone -> {kinds(en)}")
        db.x("DELETE FROM planned")
    else:
        check(en["status"] == "in_sync" and json.loads(en["verdict"])["ref"] == "pol", f"B41: your verdict on Polish settles an uncertain fix proposed for English -> {kinds(en)}")

# ------------------------------------------------------------------ it stays
n = film(PL, EN)
good(n, "eng")
results.put("radarr", n, "pol", status="unchecked", detail="", verdict=None)
used = []
real = engine.check_language
engine.check_language = lambda app_, fid, *a: used.append(T.engine_mod.languages.primary()) or real(app_, fid, *a)
engine.enqueue("check_now", "radarr", n)
T.drain()
r = results.rows("radarr", n)
check(used == ["pol"] and T.shown(r["eng"]["detail"]).startswith("Ocenione przez Ciebie"), f"Check measures Polish only, your verdict stays -> {used}, {kinds(r['eng'])}")
check(r["pol"]["status"] == "in_sync" and json.loads(r["pol"]["verdict"])["audio_windows"], "...Polish was measured with the sound first, by itself")
good(n, "pol")
used.clear()
engine.enqueue("check_now", "radarr", n)
T.drain()
check(used == [], "both judged: nothing to measure")
page = c.get(f"/item/radarr/{n}").text
check(page.count("/api/rate/forget") == 2 and "Cofnij ocenę" in page, "a verdict can be taken back")
code, pl, en = good(n, "eng", "forget")
check(code == 200 and en["status"] in ("in_sync", "review") and "Ocenione" not in T.shown(en["detail"]) and T.shown(pl["detail"]).startswith("Ocenione") and used == ["eng"],
      f"...then it's measured again, the other stays -> {kinds(pl, en)}")
check(good(n, "eng", "forget")[0] == 400, "there's nothing to take back twice")
good(n, "eng")
os.utime(f"{MEDIA}/{n}/F.en.srt", (1, 1))
used.clear()
engine.enqueue("check_now", "radarr", n)
T.drain()
check("eng" in used, "a file that changed since is measured again")
T.done()
