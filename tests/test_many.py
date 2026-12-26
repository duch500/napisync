"""Many languages, two files in one language, clips and your own verdict, logs and what grows over time (stage 5).

Run:  python -m tests.test_many
"""
import json
import logging
import os
import time

from tests import helpers as T
from tests.helpers import CFG, MEDIA, check, db, engine, fixtures, movie, settings, state

from app import clips, content, languages, logs, redact, results, subs, sync

SAID = T.talk(600)
SPEECH = T.Speech(SAID).install(600)
settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
settings.set("dry_run", False)


def film(n, files, seconds=2):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=seconds))
    for end, cues in files.items():
        T.write(f"{MEDIA}/{n}/F.{end}.srt", cues)


def run(job, *args):
    SPEECH.used.clear()
    if job == "check_now":
        results.forget("radarr", file_ids=args[:1])         # as the button does: measured whatever is known
    engine.enqueue(job, "radarr", *args)
    T.drain()


def status(n):
    return {code: r["status"] for code, r in results.rows("radarr", n).items()}


# ------------------------------------------------------------------ any number of languages
MANY = "ger fre spa ita cze slo hun ukr swe dan".split()
film(1, {languages.file_code(c): SAID for c in ("pol", "eng", *MANY)})
run("check_now", 1)
two = len(SPEECH.used)
settings.set("more_languages", MANY)
check(languages.wanted() == ["pol", "eng", *MANY], "twelve languages can be checked")
run("check_now", 1)
check(set(status(1).values()) == {"in_sync"} and len(status(1)) == 12, f"...each with its own result -> {status(1)}")
check(len(SPEECH.used) == two, f"...and no more listening than for two -> {two} and {len(SPEECH.used)}")
longest = max(len(r["detail"]) for r in results.rows("radarr", 1).values())
check(longest < 200, f"...and short descriptions -> {longest}")
T.write(f"{MEDIA}/1/F.de.srt", T.shifted(SAID, 2))
T.write(f"{MEDIA}/1/F.fr.srt", T.talk(600, seed=77))
run("check_now", 1)
s = status(1)
check(s["ger"] == "out_of_sync" and s["fre"] not in ("in_sync", "out_of_sync") and len(SPEECH.used) > two, f"a doubtful one is listened to -> {s}")
check(state(1)["status"] in (s["ger"], s["fre"]), "the file itself shows the worst")
settings.set("more_languages", [])
check(all(languages.polish(c) != languages.name(c) or c in ("tel", "hin") for c in languages.LANGS), "every language has a Polish name")

# ------------------------------------------------------------------ two files in one language
film(2, {"pl": SAID, "polski": T.shifted(SAID, 5), "en": SAID})
run("check_now", 2)
o = results.others("radarr", 2)
check(status(2)["pol"] == "in_sync" and [x["status"] for x in o.get("pol", [])] == ["out_of_sync"] and "eng" not in o,
      f"the second file has its own result -> {[(x['status'], x['detail']) for x in o.get('pol', [])]}")
before = T.sums()
settings.set("dry_run", True)
run("set_aside", 2, "pol", o["pol"][0]["id"])
check(T.sums() == before, "dry run: nothing is put aside")
settings.set("dry_run", False)
run("set_aside", 2, "pol", 999)
check(T.sums() == before, "...nor by a wrong number")
run("set_aside", 2, "pol", o["pol"][0]["id"])
check(sorted(os.listdir(f"{MEDIA}/2")) == ["F.en.srt", "F.mkv", "F.pl.srt"] and not results.others("radarr", 2), "it can be put aside")
run("set_aside", 2, "pol", None)
check(os.path.exists(f"{MEDIA}/2/F.pl.srt"), "...but never the only one")
engine.enqueue("restore", db.q1("SELECT MAX(id) i FROM changes")["i"])
T.drain()
check(T.sums() == before and len(results.others("radarr", 2)["pol"]) == 1, "undone: byte for byte, and checked again")
film(3, {"pl": T.shifted(SAID, 5), "polski": SAID, "en": SAID})
run("check_now", 3)
check(status(3)["pol"] == "out_of_sync" and results.others("radarr", 3)["pol"][0]["status"] == "in_sync", "the better one is pointed out")
run("set_aside", 3, "pol", None)
check(status(3)["pol"] == "in_sync" and not os.path.exists(f"{MEDIA}/3/F.pl.srt"), "...and takes over when the bad one is put aside")

# ------------------------------------------------------------------ progress
seen = []
spot = engine.on_spot
engine.on_spot = lambda n, of: (spot(n, of), seen.append((engine.progress["lang"], n, of)))
run("check_now", 2)
del engine.on_spot
check(("eng", 1, 5) in seen and ("pol", 5, 5) in seen and engine.progress is None, f"progress by language and spot -> {seen[:3]}")

# ------------------------------------------------------------------ clips and your own verdict
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

long_cues = [(a, b, f"Line {i} zażółć") for i, (a, b, _) in enumerate(SAID)]
film(4, {"pl": T.shifted(long_cues, .8), "en": SAID}, seconds=600)
with TestClient(app) as c:
    H = T.login(c)
    results.put("radarr", 4, "pol", status="review", detail="?")
    before = T.sums()
    base = {"app": "radarr", "file_id": 4, "lang": "pol"}
    check(c.post("/api/rate/shift", json={**base, "start": -1, "end": -1}, headers=H).status_code == 400, "no clips, no shift")
    check(c.post("/api/clips", json=base, headers=H).json().get("ok"), "clips are made when you ask")
    T.drain()
    m = clips.meta("radarr", 4)
    check(m and len(m["times"]) == 5 and m["times"][0] < 100 and m["times"][-1] > 500 and T.sums() == before, f"five of them, spread out -> {m and m['times']}")
    r = c.get("/clip/radarr/4/2", headers={"Range": "bytes=0-99"})
    check(r.status_code == 206 and len(r.content) == 100 and r.headers["content-type"] == "video/mp4", "played by the browser, seeking too")
    info = T.engine_mod.media.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,height:format=duration", "-of", "json", clips.path("radarr", 4, 2)])
    info = json.loads(info.stdout)
    check([s["codec_name"] for s in info["streams"]] == ["h264", "aac"] and abs(float(info["format"]["duration"]) - 10) < 1.1, f"H.264 with sound, 10 s -> {info}")
    check(all(c.get(p, follow_redirects=False).status_code == 404 for p in ("/clip/radarr/4/7", "/clip/radarr/99/0", "/clip/x/4/0")), "nothing else can be read")
    check(c.get("/clip/radarr/..%2f..%2fsubarr.db/0").status_code in (404, 422), "...no paths either")
    plain = TestClient(app)
    check(plain.get("/clip/radarr/4/0", follow_redirects=False).status_code in (303, 401), "...and only after logging in")
    check(set(m["subs"]) == {"pol", "eng"} and any("zażółć" in x[2] for x in m["subs"]["pol"]["cues"][0]), "with the lines of both languages")
    for bad in ({"start": 500, "end": 500}, {"start": "x", "end": 1}, {"start": 0, "end": 0}, {"start": float("inf"), "end": 0}):
        try:
            code = c.post("/api/rate/shift", content=json.dumps({**base, **bad}), headers={**H, "Content-Type": "application/json"}).status_code
        except ValueError:
            code = 400
        check(code == 400, f"a shift of {bad} is refused")
    settings.set("dry_run", True)
    r = c.post("/api/rate/shift", json={**base, "start": -.8, "end": -.8}, headers=H).json()
    T.drain()
    p = db.q("SELECT * FROM planned")
    check(r.get("planned") and T.sums() == before and len(p) == 1 and p[0]["args"], "dry run: your shift only goes on the list")
    settings.set("dry_run", False)
    check(T.sums() == before, "...and turning it off writes nothing by itself")
    c.post("/api/planned/apply", json={"ids": [p[0]["id"]]}, headers=H)
    T.drain()
    got = subs.load(f"{MEDIA}/4/F.pl.srt").cues
    check(status(4)["pol"] == "fixed" and max(abs(x.start - y[0]) for x, y in zip(got, long_cues)) < .01 and len(got) == len(long_cues), "applied from the list: every line moved")
    ch = db.q1("SELECT * FROM changes ORDER BY id DESC")
    check(ch["kind"] == "manual" and ch["lang"] == "pol" and not ch["seen"], "it's in the history")
    c.post("/api/clips", json={"app": "radarr", "file_id": 4, "change": ch["id"]}, headers=H)
    T.drain()
    m2 = clips.meta("radarr", 4)
    old, new = m2["changes"][str(ch["id"])]
    check(m2["made"] == m["made"] and [round(x[0] - dict((t, s) for s, _, t in new[2])[x[2]], 2) for x in old[2][2:-2]] == [.8] * (len(old[2]) - 4), "before and after on the same clips")
    c.post("/api/rate/shift", json={**base, "start": 0, "end": 2}, headers=H)
    T.drain()
    got = subs.load(f"{MEDIA}/4/F.pl.srt").cues
    t0, t1 = m["times"][0], m["times"][-1]
    want = [a + 2 * (a - t0) / (t1 - t0) for a, _, _ in long_cues]
    check(max(abs(x.start - y) for x, y in zip(got, want) if y > 0) < .02, "a different shift at the end: evenly in between")
    now_ = T.sums()
    c.post("/api/rate/shift", json={**base, "start": 1, "end": 1}, headers=H)
    T.drain()
    check(T.sums() == now_ and status(4)["pol"] == "unchecked", "clips of an older version of the file change nothing")
    for _ in range(2):
        i = db.q1("SELECT id FROM changes WHERE kind='manual' AND status='active' ORDER BY id DESC")["id"]
        engine.enqueue("restore", i)
        T.drain()
    check(T.sums() == before, "both undone: byte for byte the original")
    c.post("/api/changes/seen", json={"ids": [ch["id"]]}, headers=H)
    check(db.q1("SELECT seen FROM changes WHERE id=?", (ch["id"],))["seen"] == 1, "a fix can be marked as looked at")
    results.put("radarr", 4, "pol", status="review", detail="?")
    c.post("/api/rate/good", json=base, headers=H)
    check(status(4)["pol"] == "in_sync" and T.sums() == before, "your word that it fits is enough")
    check(c.post("/api/rate/good", json={**base, "lang": "ger"}, headers=H).status_code == 400, "...about a language that is checked")

    # languages in the settings: one list
    check(c.post("/api/settings", json={"languages": ["pol", "eng", "ger", "xx", "ger"]}, headers=H).status_code == 200
          and languages.wanted() == ["pol", "eng", "ger"], "one list of languages in the settings")
    check(c.post("/api/settings", json={"languages": []}, headers=H).status_code == 400 and len(languages.wanted()) == 3, "...never empty")
    sc = db.q1("SELECT MAX(id) i FROM setting_changes")["i"]
    c.post(f"/api/settings/changes/{sc}/restore", json={}, headers=H)
    check(languages.wanted() == ["pol", "eng"], "...and it can be undone")

# ------------------------------------------------------------------ what must not grow for ever
for n in range(3):
    os.makedirs(clips.folder("radarr", 50 + n), exist_ok=True)
    movie(50 + n, f"{MEDIA}/x{n}/F.mkv")
    with open(clips.path("radarr", 50 + n, 0), "wb") as f:
        f.write(b"x" * 30_000_000)
    os.utime(clips.folder("radarr", 50 + n), (time.time() - 1000 + n,) * 2)
settings.set("clip_max_mb", 60)
clips.prune()
check(not os.path.isdir(clips.folder("radarr", 50)) and os.path.isdir(clips.folder("radarr", 52)), "clips: the oldest go when there are too many")
os.utime(clips.folder("radarr", 52), (time.time() - 20 * 86400,) * 2)
db.x("DELETE FROM files WHERE file_id=51")
clips.prune()
check(not os.path.isdir(clips.folder("radarr", 52)) and not os.path.isdir(clips.folder("radarr", 51)), "...the old ones and those of films that are gone, too")
for ts, fid in ((time.time(), 777), (0, 777), (0, 1)):
    db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (?,'radarr',?,'k','w')", (ts, fid))
os.makedirs(f"{CFG}/backups", exist_ok=True)
for n in range(5):
    p = f"{CFG}/backups/przed-migracja-v{n}-x.db"
    open(p, "w").close()
    os.utime(p, (n, n))
db.prune()
left = sorted(n for n in os.listdir(f"{CFG}/backups") if n.startswith("przed"))
check(len(db.q("SELECT 1 FROM bazarr_tried")) == 2 and left == [f"przed-migracja-v{n}-x.db" for n in (2, 3, 4)], f"old attempts and copies are cleared -> {left}")

# ------------------------------------------------------------------ logs
settings.set("sonarr_api_key", "very-secret-key-123")
logs.install()
redact.install()
log = logging.getLogger("subarr.test")
log.warning("file %s", "a\n2026-01-01 ERROR fake\u202e \udcb1<script>")
log.warning("GET http://x/?apikey=very-secret-key-123")
rows = logs.listed()
check(rows[1]["text"].startswith("file a 2026") and "\u202e" not in rows[1]["text"] and rows[1]["text"].encode(), f"one entry is one line -> {rows[1]['text']!r}")
check("very-secret" not in str(rows), "no key ever gets in")
for i in range(2500):
    log.warning("x")
check(len(logs.memory.lines) == logs.KEEP and len(logs.listed("WARNING", 100)) == 100, "and there's a limit")

# ------------------------------------------------------------------ odd text is only pointed out
C = subs.Cue
notes = content.notes([C(1, 2, "ZaÅ¼Ã³Å‚Ä‡")] + [C(i * 3, i * 3 + 1, "What are you doing with the car?") for i in range(1, 5)] + [C(900, 901, "Nie wiem, co to jest.")], "pol")
FR = "Je ne sais pas ce que tu veux dire"
for code, own, left in (("fre", FR, 3), ("ger", "Ich war nicht da, was ist das", 3), ("dut", "Hij was van plan om te gaan", 3),
                        ("rus", "Я не знаю, what is the problem with you", 3), ("eng", "What is the problem with you", 0), ("hin", "यह क्या है", 3)):
    mixed = [C(i, i + 1, own if i < 40 else "You know that this is not the way") for i in range(43)]
    n = content.notes(mixed, code)
    check(len(n) == (left > 0) and (not left or "3" in n[0]), f"untranslated lines in {code} subtitles -> {n}")
check(len(notes) == 3, f"broken letters, untranslated lines, a long gap -> {notes}")
check(not content.notes([C(i * 3, i * 3 + 1, "Zażółć gęślą jaźń, to jest The Office.") for i in range(300)], "pol"), "...and nothing about good ones")

T.done()
