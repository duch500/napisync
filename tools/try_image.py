"""Tries out a built image as a new user would: docker-compose.yml, .env, an account, Radarr, folders, the first film.

Usage: python3 tools/try_image.py      (Linux with docker compose, ffmpeg, espeak-ng and numpy; the image must be there)

Radarr is pretended; the container with its limits, ffmpeg and Whisper are real. The film is made up: computer speech with
one subtitle file that fits and one that is 2 seconds late.
"""
import http.cookiejar
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tests import fixtures  # noqa: E402

PORT, KEY = 16465, "made-up-radarr-key"
URL = f"http://127.0.0.1:{PORT}"
work = tempfile.mkdtemp(prefix="napisync-try-")
bad = 0


def check(cond, msg):
    global bad
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    bad += not cond


def compose(*args, **kw):
    return subprocess.run(["docker", "compose", "-p", "napisync-try", *args], cwd=work, check=True, text=True, **kw)


class Radarr(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path.removeprefix("/api/v3")
        folder = "/data/movies/Made Up (2020)"
        answer = {"/system/status": {"version": "5.0"}, "/tag": [], "/rootfolder": [{"path": "/data/movies"}],
                  "/movie": [{"id": 1, "title": "Made Up", "sortTitle": "made up", "year": 2020, "path": folder, "hasFile": True,
                              "originalLanguage": {"name": "English"}, "statistics": {"movieFileCount": 1}}],
                  "/moviefile": [{"id": 1, "movieId": 1, "path": f"{folder}/Made Up.mkv", "size": 1}]}.get(path)
        code = 401 if self.headers.get("X-Api-Key") != KEY else 200 if answer is not None else 404
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode() if code == 200 else b"{}")

    def log_message(self, *args):
        pass


jar = http.cookiejar.CookieJar()
web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def ask(path, data=None, form=False):
    """(status, text). Nothing is written about the reasons here: check() shows them."""
    token = next((c.value for c in jar if c.name == "subarr_csrf"), "")
    body = None if data is None else urllib.parse.urlencode({**data, "csrf": token}).encode() if form else json.dumps(data).encode()
    head = {"X-CSRF-Token": token} | ({} if form or data is None else {"Content-Type": "application/json"})
    try:
        with web.open(urllib.request.Request(URL + path, body, head), timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except OSError as e:
        return 0, str(e)


def wait(what, ready, seconds):
    end = time.time() + seconds
    while time.time() < end:
        got = ready()
        if got:
            return got
        time.sleep(2)
    check(False, f"{what}: not within {seconds} s")
    return None


def results():
    con = sqlite3.connect(f"file:{work}/data/subarr.db?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT lang, status, detail FROM results WHERE file_id=1").fetchall()
    finally:
        con.close()
    return {lang: (status, detail) for lang, status, detail in rows if status != "unchecked"}


try:
    for name in ("docker-compose.yml", ".env.example"):
        shutil.copy(os.path.join(ROOT, name), work)
    folder = f"{work}/media/movies/Made Up (2020)"
    os.makedirs(folder)
    os.makedirs(f"{work}/data")
    script, _ = fixtures.build(folder, minutes=9, music=(5000, 5001))
    os.rename(f"{folder}/episode.mkv", f"{folder}/Made Up.mkv")
    for code, late in (("en", 0), ("de", 2)):      # "German": the same words, so that Whisper can compare them
        with open(f"{folder}/Made Up.{code}.srt", "w", encoding="utf-8") as f:
            f.write(fixtures.srt([(a + late, b + late, t) for a, b, t in script]))

    text = open(f"{work}/.env.example", encoding="utf-8").read()
    mine = {"NAPISYNC_DATA": f"{work}/data", "NAPISYNC_MEDIA": f"{work}/media", "NAPISYNC_PORT": PORT,
            "NAPISYNC_UID": os.getuid(), "NAPISYNC_GID": os.getgid()}
    for k, v in mine.items():
        text = re.sub(rf"^{k}=.*$", f"{k}={v}", text, flags=re.M)
    with open(f"{work}/.env", "w", encoding="utf-8") as f:
        f.write(text)

    server = ThreadingHTTPServer(("0.0.0.0", 0), Radarr)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    compose("up", "-d", "--no-build", "--pull", "never")
    wait("start", lambda: ask("/api/health")[0] == 200, 60)
    check(ask("/")[0] == 200 and "Create an account first" in ask("/setup")[1], "the first page asks for an account, in English")
    ask("/setup", {"username": "me", "password": "made-up-password", "password2": "made-up-password"}, form=True)
    check("Where your library is" in ask("/welcome")[1], "then come the first steps")

    host = compose("exec", "-T", "napisync", "python", "-c",
                   "print('.'.join(str(b) for b in bytes.fromhex(next(l.split()[2] for l in open('/proc/net/route') if l.split()[1]=='00000000'))[::-1]))",
                   capture_output=True).stdout.strip()
    radarr = {"radarr_url": f"http://{host}:{server.server_port}", "radarr_api_key": KEY}
    code, said = ask("/api/settings/test/radarr", {"url": radarr["radarr_url"], "api_key": KEY})
    check(code == 200, f"Radarr answers -> {code} {said[:200]}")
    check(ask("/api/settings", radarr)[0] == 200, "and is saved")
    code, said = ask("/api/welcome/folders", {"path_mappings": ""})
    check(code == 200 and all(f["ok"] for f in json.loads(said)["folders"]) and "read-only" in said, f"the library is there, read-only -> {said[:200]}")
    check(ask("/api/settings", {"subtitle_language": "eng", "second_language": "ger"})[0] == 200, "languages")
    wait("the list of films", lambda: "Made Up" in ask("/movies")[1], 60)
    ask("/item/radarr/1")
    wait("the list of files", lambda: '"ids":[1]' in ask("/item/radarr/1")[1].replace(" ", ""), 60)
    check(ask("/api/files/check", {"app": "radarr", "ids": [1]})[0] == 200, "Check, outside working hours too")
    t = time.time()
    got = wait("the first film", lambda: (r := results()) and len(r) == 2 and r, 600) or {}
    print(f"measured in {time.time() - t:.0f} s: {got}")
    check(got.get("eng", ("",))[0] == "in_sync", "subtitles that fit are in sync, by a real Whisper")
    check(got.get("ger", ("",))[0] in ("out_of_sync", "bad", "review"), "those 2 s late aren't")

    inside = compose("exec", "-T", "napisync", "sh", "-c", "id -u; touch /app/x 2>&1; touch /data/x 2>&1; grep CapEff /proc/1/status", capture_output=True).stdout
    check(inside.split()[0] == str(os.getuid()) and inside.count("Read-only file system") == 2 and "0000000000000000" in inside,
          f"an ordinary user, nothing writable, no capabilities -> {inside!r}")
    check(sorted(os.listdir(folder)) == ["Made Up.de.srt", "Made Up.en.srt", "Made Up.mkv"], "the library is as it was")
    wait("healthy", lambda: "healthy" == subprocess.run(["docker", "inspect", "-f", "{{.State.Health.Status}}", "napisync"],
                                                       capture_output=True, text=True).stdout.strip(), 90)
    logs = compose("logs", "--no-color", capture_output=True).stdout
    check("Traceback" not in logs and KEY not in logs, "no errors and no keys in the log")
    if bad:
        print(logs[-6000:])
finally:
    subprocess.run(["docker", "compose", "-p", "napisync-try", "down", "-v"], cwd=work, check=False)
    shutil.rmtree(work, ignore_errors=True)
print("ALL PASSED" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
