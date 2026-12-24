"""How much is read from strangers and from other programs; what ffmpeg and Whisper are given; keys and passwords.

Run:  python -m tests.test_services
"""
import gzip
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["SONARR_API_KEY"] = "made-up-key-from-env"
from fastapi.testclient import TestClient  # noqa: E402

from tests import helpers as T  # noqa: E402
from tests.helpers import CFG, MEDIA, check, db, settings  # noqa: E402

from app import arr, history, i18n, kept, logs, media, models, net, peer, redact  # noqa: E402
from app.main import app  # noqa: E402

c = TestClient(app, follow_redirects=False, raise_server_exceptions=False)


# ------------------------------------------------------------------ requests that are too big
def pieces(n):
    for _ in range(n):
        yield b"x" * 10_000


form = {"content-type": "application/x-www-form-urlencoded"}
for path in ("/login", "/setup"):
    check(c.post(path, data={"username": "a" * 900_000}).status_code == 413, f"{path}: a form of 900 KB is refused")
    check(c.post(path, content=pieces(90), headers=form).status_code == 413, "...also when its size isn't said")
check(c.post("/login", content=b"x", headers={**form, "content-length": "-5"}).status_code == 413, "nor is a size that makes no sense believed")
H = T.login(c)
check("subarr_session" in c.cookies, "an ordinary login works")
check(c.post("/api/files/check", headers=H, json={"app": "radarr", "ids": list(range(100_000, 120_000))}).status_code == 200, "20 000 numbers fit")
check(c.post("/api/files/check", headers={**H, "content-type": "application/json"}, content=pieces(300)).status_code == 413, "3 MB don't")
check(c.post("/api/webhook/radarr", content=b"x" * 2_100_000, headers={"X-Webhook-Token": settings.get("webhook_token") or ""}).status_code in (401, 413), "a webhook neither")
T.engine.cancel()


# ------------------------------------------------------------------ answers of other programs
class Service(BaseHTTPRequestHandler):
    wait, got = 0, []

    def do_GET(self):
        self.got.append((self.path, dict(self.headers)))
        time.sleep(self.wait)
        self.send_response(200)
        if "zip" in self.path:
            data = gzip.compress(b'{"version": "' + b"9" * 5_000_000 + b'"}')
            self.send_header("Content-Encoding", "gzip")
        else:
            data = b'{"version": "4.0 \xc5\xbc", "data": {}}'
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
threading.Thread(target=server.serve_forever, daemon=True).start()
AT = f"127.0.0.1:{server.server_port}"
r = net.request("GET", f"http://{AT}/x", params={"a": "b"}, timeout=5)
check(r.json()["version"] == "4.0 ż" and r.status_code == 200 and Service.got[-1][0] == "/x?a=b", "an ordinary answer")
r = net.request("GET", f"http://{AT}/zip", timeout=5)
check(len(r.json()["version"]) == 5_000_000, "a packed one")
try:
    net.request("GET", f"http://{AT}/zip", timeout=5, limit=1_000_000)
    check(False, "packed small and unpacked huge: stopped")
except net.TooMuch:
    check(True, "packed small and unpacked huge: stopped")
real, net.request = net.request, lambda *a, **kw: real(*a, **{**kw, "limit": 5})
try:
    arr.client("sonarr", f"http://{AT}", "k").items()
    said = ""
except arr.ArrError as e:
    said = str(e)
net.request = real
check("TooMuch" in said, f"...as an ordinary failure of that program -> {said}")
real_longest, net.LONGEST = net.LONGEST, -1
try:
    net.request("GET", f"http://{AT}/x", timeout=5)
    check(False, "an answer that never ends has an end")
except net.TooMuch:
    check(True, "an answer that never ends has an end")
net.LONGEST = real_longest

Service.wait = 2
for name in ("radarr", "bazarr"):
    with TestClient(app) as one:           # one event loop for both requests, as in the real server
        one.cookies.update(dict(c.cookies))
        done = []
        t = threading.Thread(target=lambda name=name: done.append(one.post(f"/api/settings/test/{name}", headers=H, json={"url": f"http://{AT}", "api_key": "k"})))
        t.start()
        time.sleep(.5)
        before = time.monotonic()
        one.get("/api/health")
        took = time.monotonic() - before
        t.join()
    check(took < 1 and done[0].status_code == 200, f"while a slow {name} is tested, the pages answer -> {took:.1f} s, {done[0].text[:80]}")
Service.wait = 0

# ------------------------------------------------------------------ Dubbarr isn't set up
key = {"X-Api-Key": settings.get("api_key")}
for method, path in (("GET", "/api/peer/hello"), ("GET", "/api/peer/files?app=radarr&item_id=1"), ("POST", "/api/peer/lock")):
    check(c.request(method, path, headers=key, json={"key": "radarr:1", "owner": "x"} if method == "POST" else None).status_code == 404, f"nothing answers at {path[:16]}")
check(peer.take(peer.key("radarr", 1), "subarr"), "...and no film is locked")
peer.release(peer.key("radarr", 1), "subarr")

# ------------------------------------------------------------------ a password in an address
said = redact.redact("can't reach http://me:secret-word@nas.lan:8989/api")
check("secret-word" not in said and "nas.lan:8989/api" in said, f"not in the log -> {said}")
check(redact.redact("mail me@example.com, see http://nas.lan/a@b") == "mail me@example.com, see http://nas.lan/a@b", "...other addresses stay as they are")
settings.set("sonarr_url", "http://me:secret-word@nas.lan")
history.note_settings({"sonarr_url": "http://me:old-secret@nas.lan"})
page = c.get("/history").text
check("secret-word" not in page and "old-secret" not in page and "nas.lan" in page, "nor in History")
check(all(logging.getLogger(n).getEffectiveLevel() >= logging.WARNING for n in ("httpx", "httpx2")), "addresses that were asked aren't in the log at all")
check("kto dosięgnie jego portu" in c.get("/settings").text, "Settings say what the external login means")

# ------------------------------------------------------------------ ffmpeg
film = T.mkv(f"{MEDIA}/f/F.mkv", [("eng", 1, "")], seconds=3)
tool = os.path.join(tempfile.mkdtemp(prefix="napisync-tool-"), "ffprobe")
with open(tool, "w", encoding="utf-8") as f:
    f.write('#!/bin/sh\ncase "$MODE$*" in *env*) env;; *much*) yes x;; *loud*) yes x | head -c 30000000 >&2; echo done;; *long*) exec sleep 60;; esac\n')
os.chmod(tool, 0o755)
os.environ["RADARR_API_KEY"] = "made-up"
out = media.run([tool, "env"]).stdout.decode()
check("PATH=" in out and "API_KEY" not in out and "SUBARR_CONFIG" not in out, f"the app's environment isn't passed on -> {sorted(x.split('=')[0] for x in out.split())}")
kept_, media.MOST_SAID = media.MOST_SAID, 1_000_000
check(media.run([tool, "much"]).stdout == b"", "an endless answer is cut off")
media.MOST_SAID = kept_
r = media.run([tool, "loud"])
check(r.stdout == b"done\n" and r.returncode == 0 and len(r.stderr) <= 65536, "30 MB of complaints don't fill the memory, nor block")
t = time.monotonic()
try:
    media.run([tool, "long"], timeout=1)
    check(False, "a time limit")
except subprocess.TimeoutExpired:
    check(time.monotonic() - t < 5, "a time limit")
said = os.path.join(os.path.dirname(tool), "echo")
with open(said, "w", encoding="utf-8") as f:
    f.write('#!/bin/sh\necho "$@"\n')
os.chmod(said, 0o755)
check(media.run([said, "-v", "error", "-i", "F.mkv", "-y", "o"]).stdout == b"-v error -protocol_whitelist file -i F.mkv -y o\n", "ffmpeg may open files only, for what it reads")
check(media.run([said, "-of", "json", "F.mkv"]).stdout == b"-protocol_whitelist file -of json F.mkv\n", "...ffprobe as well")
listing = f"{MEDIA}/f/list.mkv"
hits = len(Service.got)
with open(listing, "w", encoding="utf-8") as f:
    f.write(f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nhttp://{AT}/a.ts\n#EXT-X-ENDLIST\n")
info = media.probe(listing)
media.audio(listing, 0, 0, 1)
check(len(Service.got) == hits and not (info or {}).get("audio"), "a playlist that calls itself a film doesn't make ffmpeg go anywhere")
info = media.probe(film)
check(info["duration"] > 2 and media.audio(film, 0, 0, 1).size > 10_000, "an ordinary film is read as before")

# ------------------------------------------------------------------ Whisper
env = settings.without_keys({"PATH": "x", "SONARR_API_KEY": "k", "RADARR_API_KEY_FILE": "f", "WHISPER_DEVICE": "cpu", "OMP_NUM_THREADS": "2"})
check(env == {"PATH": "x", "WHISPER_DEVICE": "cpu", "OMP_NUM_THREADS": "2"}, f"its process doesn't get the keys -> {sorted(env)}")
started = {}


def popen(cmd, **kw):
    started.update(kw["env"])
    raise OSError("not now")


from app import asr  # noqa: E402

real, subprocess.Popen = subprocess.Popen, popen
try:
    asr.backend._start()
except RuntimeError:
    pass
subprocess.Popen = real
check("WHISPER_MODEL_DIR" in started and not any("API_KEY" in k for k in started), "...when it is really started")
import faster_whisper.utils as fw  # noqa: E402

asked, have = [], set()


def pretend(name, local_files_only=False, cache_dir=None, revision=None, **kw):
    asked.append((name, local_files_only, os.path.basename(cache_dir), revision))
    if local_files_only and cache_dir not in have:
        raise FileNotFoundError("not here")
    d = os.path.join(cache_dir, name)
    os.makedirs(d, exist_ok=True)
    if not local_files_only:
        for n in ("model.bin", "config.json", "tokenizer.json"):
            open(os.path.join(d, n), "w").close()
        have.add(cache_dir)
    return d


fw.download_model = pretend
baked, extra = f"{CFG}/baked", f"{CFG}/extra"
check(models.folder("small", baked, extra) == f"{extra}/small" and [a[1:3] for a in asked] == [(True, "baked"), (True, "extra"), (False, "extra")], "a model that isn't there is fetched")
check(all(len(a[3]) == 40 for a in asked), "...in one exact version")
asked.clear()
check(models.folder("small", baked, extra) == f"{extra}/small" and not any(not a[1] for a in asked), "one that is there isn't asked for again")
os.remove(f"{extra}/small/model.bin")
models.folder("small", baked, extra)
check(any(not a[1] for a in asked), "...unless fetching it was cut short")

def offline(name, local_files_only=False, cache_dir=None, revision=None, **kw):
    if not local_files_only:
        raise ConnectionError("no internet")
    if revision:
        raise FileNotFoundError("not this one")
    return f"{extra}/small"


fw.download_model = offline
check(models.folder("small", baked, extra) == f"{extra}/small", "no internet: a model fetched by an older version will do")
os.remove(f"{extra}/small/config.json")
try:
    models.folder("small", baked, extra)
    check(False, "...a broken one won't")
except ConnectionError:
    check(True, "...a broken one won't")

# ------------------------------------------------------------------ the disk with the app's own data is nearly full
kept.FREE = 10 ** 18
kept.put(film, 0, "srt", b"text")
check(kept.get(film, 0, "srt") is None, "nothing is kept for convenience then")
from app import clips, subs  # noqa: E402

try:
    clips.cut(film, 0, 0, f"{CFG}/x.mp4")
    check(False, "nor are clips made")
except RuntimeError as e:
    check("free space" in str(e), "nor are clips made")
kept.FREE = 1
kept.put(film, 0, "srt", b"text")
check(kept.get(film, 0, "srt") == b"text", "...otherwise it is")
real, media.run = media.run, lambda cmd, **kw: open(cmd[-1], "wb").write(b"x" * 5000) and subprocess.CompletedProcess(cmd, 0, b"", b"")
most, subs.MAX_BYTES = subs.MAX_BYTES, 1000
got = media._read_subs(film, [(0, "srt")])
media.run, subs.MAX_BYTES = real, most
check([len(x) for x in got.values()] == [1001], "subtitles from a film are read up to the limit, not whole")
from app import main  # noqa: E402

limits, real = [], net.request
net.request = lambda *a, **kw: limits.append(kw.get("limit")) or real("GET", f"http://{AT}/x")
settings.set("radarr_url", f"http://{AT}")
main._cover("radarr", 1, "poster-500.jpg", "poster")
net.request = real
check(limits == [15_000_000], f"a cover has a limit of its own -> {limits}")
T.done()
