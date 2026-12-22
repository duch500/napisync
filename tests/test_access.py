"""Behind a reverse proxy (B12) and keys that stay secret (B16).

Run:  python -m tests.test_access
"""
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from tests import helpers as T
from tests.helpers import CFG, check, db, engine, settings

from fastapi.testclient import TestClient  # noqa: E402
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware  # noqa: E402

from app import auth, redact  # noqa: E402
from app.main import app  # noqa: E402

auth.create_user("me", "password123")
PROXY = "10.0.0.2"


def through(trusted):
    """A browser coming through nginx at PROXY, with FORWARDED_ALLOW_IPS=trusted."""
    c = TestClient(ProxyHeadersMiddleware(app, trusted_hosts=trusted), base_url="http://napisync.example",
                   client=(PROXY, 5000), follow_redirects=False)
    return lambda method, url, ip, **kw: c.request(method, url, headers={
        "X-Forwarded-For": ip, "X-Forwarded-Proto": "https", **kw.pop("headers", {})}, **kw)


def attempt(ask, ip, password):
    return ask("POST", "/login", ip, headers={"Cookie": "subarr_csrf=t"},
               data={"csrf": "t", "username": "me", "password": password})


# ------------------------------------------------------------------ the proxy is trusted
ask = through(PROXY)
for _ in range(5):
    attempt(ask, "198.51.100.1", "wrong")
check(attempt(ask, "198.51.100.1", "password123").status_code == 429, "5 wrong passwords lock that address out")
r = attempt(ask, "198.51.100.2", "password123")
check(r.status_code == 303, "...and nobody else")
check("secure" in r.headers["set-cookie"].lower() and "httponly" in r.headers["set-cookie"].lower(), "over HTTPS the session cookie is Secure")

# ------------------------------------------------------------------ "no login for local addresses" and the proxy
settings.set("auth_required", "disabled_for_local")
for trusted in (PROXY, "127.0.0.1"):
    ask = through(trusted)
    codes = [ask("GET", "/movies", ip).status_code for ip in ("8.8.8.8", "192.168.1.5")]
    check(codes == [303, 303], f"through the proxy a login is always needed (trusted: {trusted}) -> {codes}")
direct = TestClient(app, client=("192.168.1.5", 5000), follow_redirects=False)
check(direct.get("/movies").status_code == 200, "straight from the local network it still isn't")
settings.set("auth_required", "enabled")

# ------------------------------------------------------------------ keys
key = settings.get("api_key")
plain = TestClient(app, follow_redirects=False)
check(plain.get(f"/api/status?apikey={key}").status_code == 401, "the API key in the address no longer works")
check(plain.get("/api/status", headers={"X-Api-Key": key}).status_code == 200, "...in the header it does")
hook, body = "/api/webhook/radarr", {"eventType": "Download", "movie": {"id": 5}}
check(plain.post(hook, headers={"X-Webhook-Token": ""}, json=body).status_code == 401, "no token made yet: webhooks refused")

with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)
    token = c.post("/api/settings/webhook-token", headers=H, json={}).json()["token"]
    check(plain.post(hook, headers={"X-Webhook-Token": token}, json=body).status_code == 200 and
          engine.take({"sync": True}) == ("hook_item", "radarr", 5), "a webhook with the token in its header is accepted")
    for h, url, what in (({"X-Api-Key": key}, hook, "the API key"), ({"X-Webhook-Token": "nope"}, hook, "a wrong token"),
                         ({}, f"{hook}?token={token}", "a token in the address")):
        check(plain.post(url, headers=h, json=body).status_code == 401, f"a webhook with {what} is refused")
    check(plain.get("/api/status", headers={"X-Api-Key": token}).status_code == 401, "the webhook token opens nothing else")
    settings.set("sonarr_api_key", "sonarr-secret-1")
    settings.set("notify_urls", "tgram://bot-secret-2/chat")
    page = c.get("/settings").text
    check(key not in page and token not in page and "sonarr-secret-1" not in page and "apikey=" not in page,
          "the settings page holds no key or token")
    stored = " ".join(r["value"] for r in db.q("SELECT value FROM settings"))
    check(token not in stored, "the token isn't stored, only its hash")
    new = c.post("/api/settings/webhook-token", headers=H, json={}).json()["token"]
    check(plain.post(hook, headers={"X-Webhook-Token": token}, json=body).status_code == 401 and
          plain.post(hook, headers={"X-Webhook-Token": new}, json=body).status_code == 200, "a new token replaces the old one")
    check(c.post("/api/settings/webhook-token", json={}).status_code == 403, "making a token needs the CSRF token")
    fresh = c.post("/api/settings/regenerate-key", headers=H, json={}).json()["api_key"]
    check(fresh != key and plain.get("/api/status", headers={"X-Api-Key": fresh}).status_code == 200, "a new API key is shown once")
    key = fresh

# ------------------------------------------------------------------ logs
line = redact.redact(f"GET /x?apikey=abc123&b=1 X-Api-Key: zzz {key} sonarr-secret-1 tgram://bot-secret-2/chat")
check(not any(s in line for s in ("abc123", "zzz", key, "sonarr-secret-1", "bot-secret-2")) and "b=1" in line, f"redacted -> {line}")
db.log("error", "x", "failed with sonarr-secret-1")
check("sonarr-secret-1" not in db.q1("SELECT message FROM activity ORDER BY id DESC LIMIT 1")["message"], "the activity list too")

with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
out = os.path.join(CFG, "server.log")
code = ("import logging, uvicorn\nfrom app import main\n"
        "@main.app.get('/api/health/boom')\ndef boom():\n    raise RuntimeError('broken with sonarr-secret-1')\n"
        f"uvicorn.run(main.app, host='127.0.0.1', port={port})\n")
with open(out, "w") as fh:
    server = subprocess.Popen([sys.executable, "-c", code], stdout=fh, stderr=fh)
base = f"http://127.0.0.1:{port}"
try:
    for _ in range(80):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=1)
            break
        except OSError:
            time.sleep(.25)
    for url in (f"/api/webhook/radarr?apikey={key}", f"/api/status?token={new}", "/api/health/boom"):
        try:
            urllib.request.urlopen(base + url, timeout=5)
        except urllib.error.HTTPError:
            pass
finally:
    time.sleep(.3)
    server.terminate()
    server.wait()
with open(out) as fh:
    text = fh.read()
check("/api/webhook/radarr" in text and "RuntimeError" in text and key not in text and new not in text and
      "sonarr-secret-1" not in text, "a real server's log, crashes included, holds no key or token")

T.done()
