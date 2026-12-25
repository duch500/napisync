"""The door: connections that never say what they want, odd requests, keys and their addresses, who may decide who gets in.

Run:  python -m tests.test_door
"""
import base64
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from tests import helpers as T
from tests.helpers import CFG, check, db, settings

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, net  # noqa: E402
from app.main import app  # noqa: E402

auth.create_user("me", "password123")


def device(ip, headers=None, host="192.168.1.10:6465"):
    """A browser at this address that nobody has logged in."""
    c = TestClient(app, base_url=f"http://{host}", client=(ip, 5000), follow_redirects=False, raise_server_exceptions=False)
    c.headers.update({"X-CSRF-Token": "t", "Cookie": "subarr_csrf=t", **(headers or {})})
    return c


# ------------------------------------------------------------------ connections that wait
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
out = os.path.join(CFG, "door.log")
code = ("import resource, uvicorn\nresource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))\n"
        "from app import main, net, serve\nserve.HEAD, net.BODY = 3, 6\n"
        f"uvicorn.run(main.app, host='127.0.0.1', port={port}, http='app.serve:Patient', backlog=100, timeout_graceful_shutdown=1, access_log=False)\n")
with open(out, "w") as fh:
    server = subprocess.Popen([sys.executable, "-c", code], stdout=fh, stderr=fh)


def health(timeout=5):
    t = time.monotonic()
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout).status == 200 and time.monotonic() - t
    except OSError:
        return None


open_ones = []
try:
    for _ in range(80):
        if health(1) is not None:
            break
        time.sleep(.25)

    def many():
        for _ in range(400):
            s = socket.create_connection(("127.0.0.1", port), 5)
            open_ones.append(s)
            try:
                s.sendall(b"GET / HTTP/1.1\r\n")
            except OSError:
                pass
    crowd = [threading.Thread(target=many) for _ in range(3)]
    [t.start() for t in crowd]
    [t.join() for t in crowd]
    held = len(os.listdir(f"/proc/{server.pid}/fd"))
    check(len(open_ones) == 1200 and held < 600, f"1200 connections that never finish their request: the server keeps files for its work ({held} open)")
    time.sleep(3.5)
    took = health()
    check(took is not None and took < 2, f"...and answers again soon, although nobody hung up -> {took}")
    check(os.path.getsize(out) < 100_000, f"...without filling the log -> {os.path.getsize(out)} bytes")
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.settimeout(8)
    s.sendall(b"POST /login HTTP/1.1\r\nHost: x\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: 100\r\n\r\ncsrf=")
    t, said = time.monotonic(), b""
    while piece := s.recv(4096):
        said += piece
    check(time.monotonic() - t < 7.9, f"a form that never ends is let go -> {said[:30]}")
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.settimeout(3)
    s.sendall(b"POST /login HTTP/1.1\r\nHost: x\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: 100\r\n\r\n")
    t = time.monotonic()
    try:
        while time.monotonic() - t < 12:           # a letter every second: never silent, never done
            s.sendall(b"a")
            time.sleep(1)
    except OSError:
        pass
    check(time.monotonic() - t < 10, f"...nor one that comes a letter at a time -> {time.monotonic() - t:.0f} s")
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.settimeout(10)
    for i in range(3):          # one connection, several requests, as browsers do
        s.sendall(b"GET /api/health HTTP/1.1\r\nHost: x\r\n\r\n")
        said = b""
        while b'"ok"' not in said and (piece := s.recv(4096)):
            said += piece
        check(b'"ok"' in said, f"an ordinary connection goes on ({i + 1})")
        time.sleep(1.5)
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.sendall(b"POST /login HTTP/1.1\r\nHost: x\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: 100\r\n\r\ncsrf=")
    time.sleep(.2)
    t = time.monotonic()
    server.terminate()
    server.wait(20)
    check(time.monotonic() - t < 4, f"stopping doesn't wait for somebody's unfinished request -> {time.monotonic() - t:.1f} s")
finally:
    server.kill()
    server.wait()
    [s.close() for s in open_ones]
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docker", "entrypoint.sh")) as f:
    check("--http app.serve:Patient --backlog 100 --timeout-graceful-shutdown 5" in f.read(), "the container listens that way, and stops before Docker loses patience")

# ------------------------------------------------------------------ odd requests get an answer, not a crash
c = device("8.8.8.8")
odd = {"a file as the name": dict(files={"username": ("a", b"x")}, data={"csrf": "t"}), "a file as the token": dict(files={"csrf": ("a", b"x")})}
for what, kw in odd.items():
    check(c.post("/login", **kw).status_code < 500, f"login with {what}")
check(c.post("/login", headers={"Cookie": "subarr_csrf=ż".encode()}, data={"csrf": "ż"}).status_code < 500, "...with letters in the token")
check(c.post("/login", data={"csrf": "t", "username": "x", "password": "\ud800".encode("utf-8", "surrogatepass")}).status_code < 500, "...with half a character")
inside = device("192.168.1.77")
settings.set("auth_required", "disabled_for_local")
for url, kw in (("/api/settings/changes/99999999999999999999/restore", {}), ("/api/settings", dict(content=b'{"clip_seconds": 1e999}')), ("/api/settings", dict(content=b"[" * 100_000)),
                ("/api/settings/test/sonarr", dict(json={"url": "http://[::1", "api_key": "x"})), ("/api/settings/test/sonarr", dict(json={"url": "http://127.0.0.1:9", "api_key": "ż"}))):
    code = inside.post(url, **kw).status_code
    check(code < 500, f"{url} with {str(kw)[:40]} -> {code}")
check(inside.get("/movies/99999999999999999999").status_code < 500, "a page of a title with an impossible number")
settings.set("webhook_token", __import__("hashlib").sha256(b"hook").hexdigest())
for content in (b"[]", b'{"movie": []}', b'{"movie": {"id": 1e999}}', b'{"movie": {"id": 99999999999999999999999}, "eventType": "Download"}', b"[" * 100_000):
    code = c.post("/api/webhook/radarr", headers={"X-Webhook-Token": "hook"}, content=content).status_code
    check(code < 500, f"a webhook saying {content[:40]} -> {code}")
for url in ("/login", "/movies", "/api/status"):
    r = c.get(url)
    check(r.headers.get("X-Frame-Options") == "DENY" and "default-src" in r.headers.get("Content-Security-Policy", ""), f"the answer to somebody outside is guarded, too: {url} {r.status_code}")

# ------------------------------------------------------------------ no login on the local network: who decides who gets in
check(inside.get("/movies").status_code == 200, "a device at home gets in without a login")
for name in ("CF-Connecting-IP", "True-Client-IP", "X-Client-IP", "X-Forwarded-Server", "X-Forwarded-Port"):
    check(device("172.18.0.1", {name: "8.8.8.8"}).get("/movies").status_code == 303, f"...but not what comes through a proxy that says so with {name}")
key = settings.get("api_key")
for new in ({"auth_method": "external"}, {"auth_required": "enabled"}, {"local_names": "evil.example"}):
    k = next(iter(new))
    was = settings.get(k)
    check(inside.post("/api/settings", json=new).status_code == 403 and settings.get(k) == was, f"without the password it can't change {k}")
check(inside.post("/api/settings/regenerate-key", json={}).status_code == 403 and settings.get("api_key") == key, "...nor make an API key")
check(inside.post("/api/settings", json={"min_clips": 3, "auth_method": "forms", "auth_required": "disabled_for_local"}).status_code == 200, "everything else is saved as before")
check(inside.post("/api/settings", json={"local_names": "nas.example", "current": "password123"}).status_code == 200 and settings.get("local_names") == "nas.example", "with the password it can")
r = inside.post("/api/settings", json={"local_names": "x.example", "current": "wrong-one"})
check(r.status_code == 403 and "nieprawidłowe" in r.text, "a wrong password is called wrong")
check("potrzebne jest hasło" in inside.get("/history").text, "History doesn't offer to undo it without the password")
check(inside.post("/api/settings", json={"check_hours": "10 - 18"}).status_code == 200 and settings.get("check_hours") == "10-18", "hours with spaces")
settings.set("check_hours", "")
r = inside.post("/api/settings", json={"check_days": []})
check(r.status_code == 400 and "dzień" in r.text, "no day chosen: said in words")
check(inside.post("/api/settings/regenerate-key", json={"current": "password123"}).status_code == 200, "...also make a key")
for _ in range(5):
    inside.post("/api/settings", json={"auth_method": "external", "current": "guess"})
check(inside.post("/api/settings", json={"auth_method": "external", "current": "password123"}).status_code == 429, "guessing it is limited")
settings.set("auth_required", "enabled")

# ------------------------------------------------------------------ Basic: the owner isn't shut out by others at the same address
settings.set("auth_method", "basic")


def basic(pw):
    return {"Authorization": "Basic " + base64.b64encode(f"me:{pw}".encode()).decode()}


c = device("10.0.0.2")
check(c.get("/movies", headers=basic("password123")).status_code == 200, "Basic: the right password")
for _ in range(6):
    c.get("/movies", headers=basic("wrong"))
check(c.get("/movies", headers=basic("password123")).status_code == 200, "...still gets in after somebody's wrong ones at the same address")
check(c.get("/movies", headers=basic("wrong")).status_code == 401, "...the wrong ones don't")
auth.create_user("me", "another-password")
check(c.get("/movies", headers=basic("password123")).status_code == 401, "...nor the old one once it was changed")
auth._failures.clear()
settings.set("auth_method", "forms")

# ------------------------------------------------------------------ a key from .env stays with its address
os.environ["SONARR_API_KEY"] = "ENVKEY-123456"
settings.set("sonarr_url", "http://sonarr:8989")
H = {"X-Api-Key": settings.get("api_key")}
for url in ("http://other:8989", ""):
    r = c.post("/api/settings", headers=H, json={"sonarr_url": url})
    check(r.status_code == 400 and settings.get("sonarr_url") == "http://sonarr:8989" and ".env" in r.text, f"the address of a key from .env can't be changed on the page to {url!r}")
check(c.post("/api/settings", headers=H, json={"sonarr_url": "http://sonarr:8989/", "min_clips": 3}).status_code == 200, "...saving the page with the same one works")
del os.environ["SONARR_API_KEY"]

# ------------------------------------------------------------------ a silent Sonarr doesn't hold up the pages
real = net.request


def silent(*_a, **_k):
    time.sleep(1)
    raise net.TooMuch("silence")


net.request = silent
settings.set("sonarr_api_key", "x" * 20)
with TestClient(app, base_url="http://localhost") as c:
    asks = [threading.Thread(target=lambda i=i: c.get(f"/poster/sonarr/{i}", headers=H)) for i in range(45)]
    [t.start() for t in asks]
    time.sleep(.5)
    t = time.monotonic()
    c.get("/api/health")
    took = time.monotonic() - t
    check(took < 1, f"45 covers from a Sonarr that says nothing: the other pages answer -> {took:.2f} s")
    [t.join() for t in asks]
net.request = real
T.done()
