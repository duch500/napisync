"""Dry run (B6, B19), inherited functions switched off (B4, B5), nothing automatic by default (B13).

Run:  python -m tests.test_dryrun
"""
import os
import re
import time

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import bazarr, features, generate, history, peer, subs, writer

cues = T.talk(600)

# ------------------------------------------------------------------ defaults
off = ("subs_only_mine", "clean_codes", "auto_generate_bad", "auto_generate_missing", "auto_fix", "autopilot", "bazarr_replace",
       "remove_bad_embedded")
check(not any(settings.DEFAULTS[k] for k in off), "nothing that changes files on its own is on by default")
check(settings.DEFAULTS["dry_run"] is True and settings.get("dry_run") is True, "dry run is on by default")
check(not (features.GENERATE or features.REMOVE_TRACKS or features.DUBBARR), "inherited functions are switched off")

# ------------------------------------------------------------------ only writer.py changes library files
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
risky = re.compile(r"os\.(remove|unlink|rename|renames|replace|rmdir|removedirs|link|symlink|truncate|utime|chmod|chown)\(|"
                   r"shutil\.(move|copy\w*|rmtree)|(?<!\w)open\([^)\n]*,\s*[\"'][rwxab+]*[wxa+]|\.write_(text|bytes)\(|\.unlink\(")
# not library files: old database copies and the rights of the data folder, cached posters (kept.py forgets those of a renumbered title), the Whisper process's own socket, clips made for judging
# (clips.py, kept.py, guarded.py and heard.py work only in their own folders under /config: see below)
allowed = {"db.py": 5, "asr.py": 2, "main.py": 2, "clips.py": 6, "kept.py": 4, "guarded.py": 3, "heard.py": 6}
stray = {}
for name in sorted(os.listdir(os.path.join(here, "app"))):
    if not name.endswith(".py") or name == "writer.py":
        continue
    with open(os.path.join(here, "app", name), encoding="utf-8") as fh:
        hits = [ln.strip() for ln in fh if risky.search(ln) and "writer." not in ln]
    if len(hits) != allowed.get(name, 0):
        stray[name] = hits
check(not stray, f"only writer.py changes library files -> {stray}")
check(T.engine_mod.heard.root().startswith(T.CFG), "what was heard is kept in the app's own folder")
from app import clips, guarded, kept  # noqa: E402
check(guarded.root().startswith(T.CFG + os.sep) and guarded._place("a" * 64).startswith(guarded.root() + os.sep), "copies of guarded subtitles are kept under the config folder")
check(kept.root().startswith(T.CFG + os.sep), "the texts of embedded subtitles are kept under the config folder")
check(clips.folder("sonarr", 5).startswith(clips.root() + os.sep) and clips.root().startswith(T.CFG),
      f"clips are written only under the config folder -> {clips.folder('sonarr', 5)}")

# ------------------------------------------------------------------ a library, and jobs left in the queue
calls = []


class FakeBazarr(bazarr.Bazarr):
    def __init__(self):
        super().__init__("http://bazarr.test", "key")


class Answer:
    status_code, content = 200, b"{}"

    @staticmethod
    def json():
        return {"data": []}


def request(method, url, **_kw):
    calls.append((method, url))
    return Answer()


bazarr.net.request = request
bazarr.POLL = .01
peer_calls = []
settings.set("bazarr_url", "http://bazarr.test")
settings.set("bazarr_api_key", "key")
settings.set("subtitle_language", "pol")

v = [T.mkv(f"{MEDIA}/f{i}/F.mkv", [("eng", 1, "")], seconds=12) for i in range(1, 6)]
T.write(f"{MEDIA}/f2/F.pl.srt", T.shifted(cues, 3))
T.write(f"{MEDIA}/f3/F.pl.srt", T.shifted(cues, 3))
T.write(f"{MEDIA}/f3/F.de.srt", cues)
T.write(f"{MEDIA}/f4/F.pl.srt", [(a, b, t + "@h") for a, b, t in cues])
T.Speech(cues).install(600)
movie(1, v[0], status="gen_queued")
movie(2, v[1], status="bazarr_queued")
movie(3, v[2])
movie(4, v[3])

# originals kept by earlier (live) work, past their keeping time
settings.set("dry_run", False)
old = writer.save("radarr", 5, 5, "generate", T.write(f"{MEDIA}/f5/F.pl.srt", cues), "new text\n")
db.x("UPDATE changes SET ts=? WHERE id=?", (time.time() - 90 * 86400, old))
settings.set("dry_run", True)
before = T.sums()

generated = generate.generate
generate.generate = lambda *a, **k: (subs.parse(T.fixtures.srt(cues)), {"lines": 9, "task": "transcribe", "model": "x"})
for job in (("generate", "radarr", 1), ("bazarr", "radarr", 2, True), ("fix_now", "radarr", 3), ("tidy_now", "radarr", 3),
            ("check", "radarr", 4)):
    engine.enqueue(*job)
T.drain()
check(T.sums() == before, "dry run: jobs already in the queue change no file")
check(all(m == "GET" for m, _ in calls), f"dry run: Bazarr is only read -> {calls}")
check(state(1)["status"] == "missing" and state(2)["status"] == "missing", "queued files go back to what they were, "
      f"nothing stays 'queued' -> {state(1)['status']}, {state(2)['status']}")
check(state(3)["status"] == "out_of_sync" or state(3)["status"] == "unchecked", "Fix in dry run changes nothing")
check(writer.cleanup(30) == 0 and T.sums() == before, "dry run: old backups aren't cleaned up either")

settings.set("dry_run", False)
swap = writer.Swap("radarr", 2, 2, "bazarr", [f"{MEDIA}/f2/F.pl.srt"])     # begun before dry run was switched on
settings.set("dry_run", True)
for name, call in {
    "Swap": lambda: writer.Swap("radarr", 2, 2, "bazarr", [f"{MEDIA}/f2/F.pl.srt"]),
    "Swap.drop": lambda: swap.drop(f"{MEDIA}/f2/F.mkv"),
    "Swap.finish": lambda: swap.finish(f"{MEDIA}/f2/F.pl.srt", "x"),
    "rename": lambda: writer.rename(f"{MEDIA}/f2/F.pl.srt", f"{MEDIA}/f2/X.srt"),
    "save": lambda: writer.save("radarr", 2, 2, "generate", f"{MEDIA}/f2/F.pl.srt", "x"),
    "remove_sidecar": lambda: writer.remove_sidecar("radarr", 2, 2, f"{MEDIA}/f2/F.pl.srt"),
    "remove_embedded": lambda: writer.remove_embedded("radarr", 2, 2, v[1], 0),
    "strip_cc": lambda: writer.strip_cc("radarr", 2, 2, v[1]),
    "drop_original": lambda: writer.drop_original(old),
    "clear_backups": lambda: writer.clear_backups(),
    "restore": lambda: writer.restore(old),
    "Bazarr download": lambda: FakeBazarr()._req("POST", "/providers/movies"),
}.items():
    try:
        call()
        stopped = False
    except settings.DryRun:
        stopped = True
    if not stopped or T.sums() != before:
        check(False, f"dry run: {name} got through")
check(all(m == "GET" for m, _ in calls) and T.sums() == before, "dry run: every function of the write module refuses")
swap.cancel([f"{MEDIA}/f2/F.pl.srt"])
check(T.sums() == before and not db.q("SELECT 1 FROM changes WHERE status='pending'"), "cancelling leaves nothing behind")

# ------------------------------------------------------------------ Fix in dry run: only a list of what would be done
check(history.planned() and history.planned()[0]["file_id"] == 3 and "Do zastosowania" in T.shown(state(3)["detail"]),
      f"Fix in dry run puts the confirmed correction on a list -> {state(3)['detail']}")
view = db.jload(history.planned()[0]["preview"])
check(view and all(abs((a[0] - b[0]) - 3) < 0.2 and a[2] == b[2] for a, b in view), "...with the lines before and after")

engine.job_restore(old)
with open(f"{MEDIA}/f5/F.pl.srt", encoding="utf-8") as fh:
    check(fh.read() == T.fixtures.srt(cues), "a Restore you clicked works in dry run")

# ------------------------------------------------------------------ dry run off: still nothing by itself
settings.set("dry_run", False)
before = T.sums()
T.drain()
check(T.sums() == before and len(history.planned()) == 1, "switching dry run off applies nothing by itself")
movie(3, v[2])
movie(4, v[3])
calls.clear()
for n in (3, 4):
    engine.enqueue("check", "radarr", n)
T.drain()
check(T.sums() == before and all(m == "GET" for m, _ in calls),
      f"live, default settings: an automatic check changes nothing -> {state(3)['status']}, {state(4)['status']}")
check(os.path.isfile(f"{MEDIA}/f3/F.de.srt"), "subtitles in other languages stay")
settings.set("subs_only_mine", True)
settings.set("remove_bad_embedded", True)
settings.set("auto_generate_bad", True)
engine.enqueue("tidy", "radarr", 3)
db.x("UPDATE files SET status='gen_queued' WHERE file_id=1")
engine.enqueue("generate", "radarr", 1)
T.drain()
check(T.sums() == before and state(1)["status"] == "missing",
      "removing other languages and generating stay off even when the old settings are on")
try:
    writer.remove_embedded("radarr", 2, 2, v[1], 0)
    check(False, "a video was rewritten")
except RuntimeError:
    check(True, "the write module refuses to touch a video")
generate.generate = generated

# ------------------------------------------------------------------ a stopped Bazarr try puts the subtitle back
movie(2, v[1], status="bazarr_queued", source={"kind": "sidecar", "path": f"{MEDIA}/f2/F.pl.srt"})
mine = T.sums(f"{MEDIA}/f2")["F.pl.srt"]
real = bazarr.Bazarr.candidates


def switched_on(self, app, media_id):
    settings.set("dry_run", True)
    return [{"provider": "p", "url": "u", "language": "pl", "forced": "False", "subtitle": "s", "score": 90,
             "hearing_impaired": "False"}]


bazarr.Bazarr.candidates = switched_on
settings.set("bazarr_set_profile", False)
engine.enqueue("bazarr_now", "radarr", 2, False)
T.drain()
check(T.sums(f"{MEDIA}/f2").get("F.pl.srt") == mine and all(m == "GET" for m, _ in calls),
      "dry run switched on in the middle of a Bazarr try: the subtitle is back in place, nothing downloaded")
bazarr.Bazarr.candidates = real

# ------------------------------------------------------------------ Bazarr's blacklist: only when you click
settings.set("dry_run", False)
settings.set("bazarr_replace", True)
listed = []
bazarr.Bazarr.downloaded_by_bazarr = lambda self, app, media_id, path: {"provider": "p", "subs_id": "1", "subtitles_path": path}


def blacklist(self, app, item_id, media_id, hist):
    listed.append(hist["subs_id"])
    os.remove(hist["subtitles_path"])   # Bazarr deletes the file itself


bazarr.Bazarr.blacklist = blacklist
for job, want in ((("bazarr", "radarr", 2, False), []), (("bazarr_now", "radarr", 2, False), ["1"])):
    movie(2, v[1], status="bazarr_queued", source={"kind": "sidecar", "path": f"{MEDIA}/f2/F.pl.srt"})
    engine.enqueue(*job)
    T.drain()
    check(listed == want and T.sums(f"{MEDIA}/f2").get("F.pl.srt") == mine,
          f"{'Try Bazarr clicked: blacklisted' if want else 'automatic: not blacklisted'}, and with nothing better the "
          f"subtitle comes back -> {listed}")

# ------------------------------------------------------------------ the web side
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

settings.set("dry_run", False)
with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)
    for url, body in (("/api/files/generate", {"app": "radarr", "ids": [1]}), ("/api/files/cleanup", {"app": "radarr", "ids": [3]}),
                      ("/api/files/regenerate", {"app": "radarr", "ids": [1], "model": "small"}),
                      ("/api/items/generate", {"app": "radarr", "ids": [1]})):
        r = c.post(url, headers=H, json=body)
        check(r.status_code == 400 and engine.queue_size() == 0, f"{url} is refused -> {r.json().get('error')}")
    pages = c.get("/movies").text + c.get("/item/radarr/1").text + c.get("/item/radarr/3").text + c.get("/settings").text
    left = [w for w in ("Generuj", "Usuń inne napisy", "usuń inne napisy", "subs_only_mine", "remove_bad_embedded",
                        "auto_generate", "dubbarr_url") if w in pages]
    check(not left, f"the pages don't offer the switched-off functions -> {left}")
    check("czarną listę" in c.get("/item/radarr/2").text, "Try Bazarr says it blacklists")
    settings.set("dry_run", True)
    check(c.post("/api/backups/clear", headers=H, json={"what": "all"}).status_code == 400, "dry run: backups stay")
    before = T.sums()
    r = c.post("/api/files/fix", headers=H, json={"app": "radarr", "ids": [3]})
    T.drain()
    check(r.status_code == 200 and T.sums() == before and len(history.planned()) == 1, "Fix may be pressed in dry run: the list again")
    page = c.get("/history").text
    check("Do zastosowania: 1" in page and "Przed i po" in page, "the list is on the History page")
    r = c.post("/api/planned/apply", headers=H, json={"all": True})
    check(r.status_code == 400 and not engine.queue_size(), f"it can't be applied in dry run -> {r.json().get('error')}")
    settings.set("dry_run", False)
    check(c.post("/api/planned/apply", headers=H, json={"ids": [999]}).status_code == 400, "an unknown one: nothing happens")
    c.post("/api/planned/apply", headers=H, json={"ids": [history.planned()[0]["id"]]})
    T.drain()
    changed = {p for p, h in T.sums().items() if before.get(p) != h}
    check(state(3)["status"] == "fixed" and changed == {os.path.join("f3", "F.pl.srt")} and not history.planned(),
          f"applied: that one file, and off the list -> {state(3)['status']}, {changed}")
check(not peer.configured(), "Dubbarr is never contacted")

T.done()
