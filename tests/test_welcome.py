"""From a fresh install to the first checked file: account, first steps, one title. Also the time zone.

Run:  python -m tests.test_welcome
"""
import os
import shutil
import tempfile

os.environ["SUBARR_CONFIG"] = tempfile.mkdtemp(prefix="napisync-new-")
from fastapi.testclient import TestClient

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, settings

from app import arr, auth, main, results

# helpers set the languages and the hours for the other tests: here it's all as a new user finds it
db.x("DELETE FROM settings WHERE key NOT IN ('secret_key', 'api_key')")
settings.ensure_bootstrap()
check(settings.get("ui_language") == "en" and settings.get("dry_run") and settings.get("subtitle_language") == "eng" and not settings.get("home_language"),
      "a new install: English pages, dry run on, no language of the house")

settings.ensure_bootstrap()
check([settings.get(k) for k in ("ui_language", "subtitle_language", "second_language", "home_language")] == ["en", "eng", "", ""],
      "a restart before anything is set doesn't take it for an old, Polish installation")

SAID = T.talk(600)
T.Speech(SAID).install(600)
VIDEO = T.mkv(f"{MEDIA}/movies/First (2020)/First.mkv", [("eng", 1, "")])
T.write(f"{MEDIA}/movies/First (2020)/First.en.srt", SAID)
os.makedirs(f"{MEDIA}/empty")
ROOTS = ["/films"]
DAY = 86400


def radarr(self, method, path, **kw):
    if self.api_key != "right-key-123":
        raise arr.ArrError(f"{self.app.title()} {method} {path} returned HTTP 401")
    folder = "/films/First (2020)"
    return {"/system/status": {"version": "5.1"}, "/tag": [], "/rootfolder": [{"path": r} for r in ROOTS],
            "/movie": [{"id": 1, "title": "First", "year": 2020, "path": folder, "hasFile": True, "originalLanguage": {"name": "English"},
                        "statistics": {"movieFileCount": 1}}],
            "/moviefile": [{"id": 1, "path": folder + "/First.mkv", "size": 1}]}[path]


arr.ArrClient._req = radarr
with TestClient(main.app, base_url="http://localhost") as c:
    check(c.get("/", follow_redirects=False).headers["location"] == "/setup", "first an account")
    c.get("/setup")
    token = c.cookies.get(auth.CSRF_COOKIE)
    H = {"X-CSRF-Token": token}
    r = c.post("/setup", data={"csrf": token, "username": "me", "password": "password123", "password2": "password123"}, follow_redirects=False)
    check(r.headers["location"] == "/welcome" and "Where your library is" in c.get("/welcome").text, "then the first steps")
    check("/welcome" in c.get("/movies").text, "an empty library leads there too")
    check(c.post("/api/welcome/folders", headers=H, json={}).status_code == 400, "folders need Sonarr or Radarr")

    r = c.post("/api/settings/test/radarr", headers=H, json={"url": "http://radarr:7878", "api_key": "wrong"})
    check(r.status_code == 400 and "API key" in r.json()["error"], "a wrong key is refused")
    check(c.post("/api/settings/test/radarr", headers=H, json={"url": "http://radarr:7878", "api_key": "right-key-123"}).status_code == 200, "the right one passes")
    check(c.post("/api/settings", headers=H, json={"sonarr_url": "", "sonarr_api_key": "", "radarr_url": "http://radarr:7878", "radarr_api_key": "right-key-123"}).status_code == 200, "and is saved")
    check("right-key-123" not in c.get("/welcome").text, "the key doesn't come back to the browser")

    look = lambda maps="": c.post("/api/welcome/folders", headers=H, json={"path_mappings": maps}).json()["folders"]
    f = look()[0]
    check(not f["ok"] and "Not found" in f["text"], f"a folder that isn't there -> {f}")
    check("/films=" not in f["text"], "nothing of that name anywhere: no guess")
    os.environ["SUBARR_SEARCH_ROOTS"] = MEDIA
    os.makedirs(f"{MEDIA}/video/films/First (2020)")
    f = look()[0]
    check(not f["ok"] and f"/films={MEDIA}/video/films" in f["text"], f"a folder of the same name elsewhere is suggested -> {f}")
    os.makedirs(f"{MEDIA}/old/films/Other")
    check("/films=" not in look()[0]["text"], "two of them: no guess")
    shutil.rmtree(f"{MEDIA}/video")
    shutil.rmtree(f"{MEDIA}/old")
    f = look(f"/films={MEDIA}/movies")[0]
    check(f["ok"] and "permission to write" in f["text"] and f["local"] == f"{MEDIA}/movies", f"found under another path -> {f}")
    f = look(f"/films={MEDIA}/empty")[0]
    check(not f["ok"] and "empty" in f["text"], "an empty folder: probably nothing is mounted there")
    check(not settings.get("path_mappings"), "looking saves nothing")

    for step, data in (("folders", {"path_mappings": f"/films={MEDIA}/movies"}),
                       ("languages", {"subtitle_language": "eng", "second_language": "ger", "home_language": "ger"}),
                       ("hours", {"check_hours": "10-19", "time_zone": "Asia/Tokyo"})):
        page = c.get(f"/welcome?step={step}").text
        check(all(f'name="{k}"' in page for k in data) and c.post("/api/settings", headers=H, json=data).status_code == 200, f"step: {step}")
    check("Choose a movie" in c.get("/welcome?step=done").text and "First steps" in c.get("/welcome?step=nonsense").text, "the last step; an unknown one is the first")

    engine.run_job(("list_library",))
    check("First" in c.get("/movies").text, "the title is on the list, whatever the hour")
    engine.run_job(("list_item", "radarr", 1))
    c.post("/api/files/check", headers=H, json={"app": "radarr", "ids": [1]})
    T.drain()
    s = results.rows("radarr", 1)
    check(s["eng"]["status"] == "in_sync" and s["ger"]["status"] == "missing", f"the first checked file -> {[(k, r['status'], r['detail']) for k, r in s.items()]}")

    # -------------------------------------------------------------- the time zone
    zone = lambda z: c.post("/api/settings", headers=H, json={"time_zone": z}).status_code
    a, tokyo = settings.local_now().utcoffset(), main.i18n.when(DAY)
    check(a.total_seconds() == 9 * 3600 and tokyo.endswith("09:00"), f"the schedule and the pages go by the chosen zone -> {a}, {tokyo}")
    check(zone("Mars/Base") == 400 and settings.get("time_zone") == "Asia/Tokyo", "an unknown one is refused")
    check(zone("") == 200 and main.i18n.when(DAY).endswith(("01:00", "00:00")) and "Time zone" in c.get("/history").text, "empty: the server's again; History has it")
T.done()
