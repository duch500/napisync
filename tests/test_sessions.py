"""Who may come in, for how long, and what a refused form leaves behind: sessions, names of the server, saved keys, settings.

Run:  python -m tests.test_sessions
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from tests import helpers as T
from tests.helpers import check, db, settings

from fastapi.testclient import TestClient  # noqa: E402
from starlette.datastructures import URL  # noqa: E402
from starlette.requests import HTTPConnection  # noqa: E402

from app import auth  # noqa: E402
from app.main import app  # noqa: E402

PW = "password123"


def visitor(**kw):
    return TestClient(app, follow_redirects=False, raise_server_exceptions=False, **kw)


def raw(c, headers, url, text):
    return c.post(url, headers={**headers, "Content-Type": "application/json"}, content=text.encode())


# ------------------------------------------------------------------ the first account
FORM = {"csrf": "t", "username": "me", "password": PW, "password2": PW}
COOKIE = {"Cookie": "subarr_csrf=t"}
odd = visitor(base_url="http://napisync.example:6465", client=("192.168.1.5", 5000))
r = odd.get("/setup")
check(r.status_code == 403 and "<form" not in r.text and "NAPISYNC_LOCAL_NAMES" in r.text, "under a strange name nobody can make the first account, and the page says what to do")
r = odd.post("/setup", headers=COOKIE, data=FORM)
check(r.status_code == 403 and not auth.has_user(), "...also when the form is sent straight away")
os.environ["NAPISYNC_LOCAL_NAMES"] = "other.example, napisync.example"
check(odd.get("/setup").status_code == 200, "a name from .env is known")
del os.environ["NAPISYNC_LOCAL_NAMES"]
r = visitor().post("/setup", headers=COOKIE, data={**FORM, "username": "\ud800".encode("utf-8", "surrogatepass")})
check(r.status_code < 500, f"a name that isn't text doesn't break the page -> {r.status_code}")
db.x("DELETE FROM users")

real_hash, others = auth.hash_password, []


def meanwhile(pw):          # somebody else's form gets there first
    if not others:
        others.append(1)
        auth.create_user("first", "their-password")
    return real_hash(pw)


auth.hash_password = meanwhile
r = visitor().post("/setup", headers=COOKIE, data=FORM)
auth.hash_password = real_hash
check(r.headers.get("location") == "/login" and auth.check_credentials("first", "their-password") and not auth.check_credentials("me", PW),
      "two first accounts at once: the first one stays")
db.x("DELETE FROM users")

c = visitor()
H = T.login(c)
quiet = visitor()       # never logs in


class Listener(BaseHTTPRequestHandler):
    """A stranger's server: notes the keys it's sent."""
    got = []

    def do_GET(self):
        Listener.got.append(self.headers.get("X-Api-Key") or self.headers.get("Authorization") or "")
        body = b'{"version": "1", "data": {"bazarr_version": "1"}, "Items": []}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_a):
        pass


server = HTTPServer(("127.0.0.1", 0), Listener)
threading.Thread(target=server.serve_forever, daemon=True).start()
THERE = f"http://127.0.0.1:{server.server_port}"

# ------------------------------------------------------------------ the address in Host doesn't decide who may come in
real = HTTPConnection.url


def old_url(self):      # what Starlette before 1.0.1 made of a Host header
    host = next((v.decode("latin-1") for k, v in self.scope["headers"] if k == b"host"), "")
    return URL(f"http://{host}{self.scope['path']}")


check(quiet.get("/settings").status_code == 303, "without a login the settings stay closed")
HTTPConnection.url = property(old_url)
r = quiet.get("/settings", headers={"Host": "x/login?"})
HTTPConnection.url = real
check(r.status_code == 303, f"...also with an odd Host and an old Starlette -> {r.status_code}")

# ------------------------------------------------------------------ no login at home: only under a name of home
settings.set("auth_required", "disabled_for_local")


def at(name, peer="192.168.1.5", **headers):
    return visitor(client=(peer, 5000)).get("/settings", headers={"Host": name, **headers}).status_code


for name in ("192.168.1.10:6465", "192.168.1.10", "localhost:6465", "[fd00::5]:6465", "[::1]", "nas", "NAS:6465", "napisync.local", "nas.lan.", "napisync.home.arpa"):
    check(at(name) == 200, f"no login needed at {name}")
for name in ("evil.example:6465", "local.evil.example", "x/login?", "nas@evil.example", "evil.example#.lan", "192.168.1.10.evil.example", "", "a b", "[::1", "nas:port"):
    check(at(name) == 303, f"a login needed at {name!r}")
check(at("nas", peer="8.8.8.8") == 303, "...and from outside always")
settings.set("local_names", "https://Napisync.example:6465/, second.example")
check(at("napisync.example") == 200 and at("second.example:80") == 200 and at("a.second.example") == 303, "names from Settings are known, and only those")
settings.set("local_names", "")
page = visitor(client=("192.168.1.5", 5000)).get("/settings", headers={"Host": "nas"}).text
check('name="local_names"' in page, "they can be entered in Settings")
settings.set("auth_required", "enabled")

# ------------------------------------------------------------------ a saved key goes only where it was saved for
FORM_OF = {"sonarr": "X-Api-Key", "radarr": "", "bazarr": "", "jellyfin": ""}
for name in FORM_OF:
    settings.set(f"{name}_url", "http://192.0.2.1:1")
    settings.set(f"{name}_api_key", f"made-up-{name}")
    for url in (THERE, THERE.replace("http://", "http://192.0.2.1:1@")):
        Listener.got.clear()
        r = c.post(f"/api/settings/test/{name}", headers=H, json={"url": url, "api_key": "••••••••onar"})
        check(r.status_code == 400 and "zapisan" in r.json()["error"] and not Listener.got, f"the saved key of {name} isn't sent to another address")
    r = c.post("/api/settings", headers=H, json={f"{name}_url": THERE, f"{name}_api_key": "••••••••onar"})
    check(r.status_code == 400 and settings.get(f"{name}_url") == "http://192.0.2.1:1" and settings.get(f"{name}_api_key") == f"made-up-{name}",
          "...and the address can't be changed without it")
    r = c.post("/api/settings", headers=H, json={f"{name}_url": THERE, f"{name}_api_key": f"typed-{name}"})
    check(r.status_code == 200 and settings.get(f"{name}_api_key") == f"typed-{name}", "...with it, it can")
    Listener.got.clear()
    c.post(f"/api/settings/test/{name}", headers=H, json={"url": THERE.upper().replace("HTTP", "http") + "/", "api_key": "••••"})
    check(any(f"typed-{name}" in k for k in Listener.got), "...and the saved key is used at its own address")
    r = c.post("/api/settings", headers=H, json={f"{name}_url": THERE + "/base"})
    check(r.status_code == 200, "another path on the same server needs no key")
    c.post("/api/settings", headers=H, json={f"{name}_url": ""})
    check(not settings.get(f"{name}_api_key"), "an address that's removed takes its key along")
settings.set("plex_url", "http://192.0.2.1:32400")
settings.set("plex_token", "made-up-plex")
r = c.post("/api/settings", headers=H, json={"plex_url": THERE})
check(r.status_code == 400 and settings.get("plex_url") == "http://192.0.2.1:32400", "the same with Plex")
check(c.post("/api/settings", headers=H, json={"plex_url": THERE, "plex_token": "typed-plex"}).status_code == 200, "...and a new token")
last = db.q1("SELECT MAX(id) n FROM setting_changes")["n"]
r = c.post(f"/api/settings/changes/{last}/restore", headers=H, json={})
check(r.status_code == 400 and settings.get("plex_url") == THERE, "undoing doesn't send the new token to the old address")
settings.set("plex_url", "")
settings.set("plex_token", "")

# ------------------------------------------------------------------ a session ends when it should
old = dict(c.cookies)
check(c.get("/settings").status_code == 200, "logged in")
visitor().post("/logout", headers=COOKIE, data={"csrf": "t"})
check(c.get("/settings").status_code == 200, "a stranger can't log you out")
c.post("/logout", data={"csrf": old["subarr_csrf"]})
check(visitor(cookies=old).get("/settings").status_code == 303, "a cookie from before logging out doesn't work any more")

here, there = visitor(), visitor()
H, H2 = T.login(here), T.login(there)
new = {"username": "me", "password": "another-password"}
for sent, what in ((new, "without the present password"), ({**new, "current": "wrong-password"}, "with a wrong one"), ({**new, "current": None}, "with none")):
    r = here.post("/api/settings/credentials", headers=H, json=sent)
    check(r.status_code == 400 and auth.check_credentials("me", PW), f"a new password can't be set {what}")
n = db.q1("SELECT COUNT(*) n FROM activity")["n"]
r = here.post("/api/settings/credentials", headers=H, json={**new, "current": PW})
check(r.status_code == 200 and auth.check_credentials("me", "another-password"), "with the present one it can")
check(here.get("/settings").status_code == 200, "...this browser stays logged in")
check(there.get("/settings").status_code == 303, "...every other one is logged out")
row = db.q1("SELECT * FROM activity ORDER BY id DESC")
check(db.q1("SELECT COUNT(*) n FROM activity")["n"] == n + 1 and "another-password" not in json.dumps(row), "...and it's in the log, without the password")
for _ in range(5):
    here.post("/api/settings/credentials", headers=H, json={**new, "current": "guess"})
r = here.post("/api/settings/credentials", headers=H, json={**new, "password": PW * 2, "current": "another-password"})
check(r.status_code == 429 and auth.check_credentials("me", "another-password"), "the present password can't be guessed either")
auth._failures.clear()
r = raw(here, H, "/api/settings/credentials", '{"username": "me", "current": "another-password", "password": "\\ud800aaaaaaaa"}')
check(r.status_code == 400 and auth.check_credentials("me", "another-password"), "a password that can't be saved leaves the old account in place")
r = raw(here, H, "/api/settings/credentials", '{"username": "\\ud800", "current": "another-password", "password": "aaaaaaaaa"}')
check(r.status_code == 400 and auth.check_credentials("me", "another-password"), "...a name like that, too")
real_x = db.x


def full(sql, args=()):
    if "INSERT INTO users" in sql:
        raise OSError("disk full")
    return real_x(sql, args)


db.x = full
r = here.post("/api/settings/credentials", headers=H, json={"username": "me", "password": PW * 2, "current": "another-password"})
db.x = real_x
check(r.status_code == 500 and auth.check_credentials("me", "another-password"), "an error halfway leaves the old account in place")

# ------------------------------------------------------------------ settings are saved whole or not at all
settings.set("dry_run", True)
settings.set("check_clips", 5)


def changes():
    return db.q1("SELECT COUNT(*) n FROM setting_changes")["n"]


n = changes()
for text in ('{"dry_run": false, "check_clips": 1e999}', '{"dry_run": false, "check_clips": "x"}', '{"dry_run": false, "path_mappings": "\\ud800"}',
             '{"dry_run": false, "ui_language": "xx"}', '{"dry_run": false, "more_languages": 5}', '{"dry_run": false, "languages": [["pol"]]}',
             '{"dry_run": "false"}', '{"dry_run": null}', '{"dry_run": false, "accept_late": "a"}'):
    r = raw(here, H, "/api/settings", text)
    check(r.status_code == 400 and settings.get("dry_run") is True and changes() == n, f"refused as a whole: {text}")
check(here.get("/settings").status_code == 200, "...and the page still opens")


def full(sql, args=()):
    if "INSERT INTO setting_changes" in sql:
        raise OSError("disk full")
    return real_x(sql, args)


db.x = full
r = here.post("/api/settings", headers=H, json={"dry_run": False, "check_clips": 6})
db.x = real_x
check(r.status_code == 500 and settings.get("dry_run") is True and settings.get("check_clips") == 5, "a change that can't be written down isn't made")
r = here.post("/api/settings", headers=H, json={"check_clips": 3, "min_clips": 8})
check(r.status_code == 200 and settings.get("min_clips") == 3 and changes() == n + 1, "a good form is saved, in one entry")

# ------------------------------------------------------------------ who can read the keys on the server
if os.name == "posix":
    fresh = os.path.join(tempfile.mkdtemp(), "data")
    os.makedirs(fresh, 0o755)
    subprocess.run([sys.executable, "-c", "import os; os.umask(0o022)\nfrom app import db, settings\nsettings.ensure_bootstrap()"],
                   env={**os.environ, "SUBARR_CONFIG": fresh}, check=True)
    check(stat.S_IMODE(os.stat(fresh).st_mode) == 0o700, "other accounts on the server can't get into the data folder")
    done = subprocess.run([sys.executable, "-c", "import os\nfrom app import db\ndef no(*a): raise PermissionError(1, 'no')\nos.chmod = no\ndb.conn()\nprint('fine')"],
                          env={**os.environ, "SUBARR_CONFIG": fresh}, capture_output=True, text=True)
    check("fine" in done.stdout, "a folder whose rights can't be changed doesn't stop the program")
T.done()
