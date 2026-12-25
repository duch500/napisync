"""Authentication modelled on Sonarr/Radarr: Forms, Basic or External; required, or off for local addresses.

Plus an API key (X-Api-Key header), a separate token for webhooks (X-Webhook-Token header), and double-submit CSRF protection for the browser.
"""
import base64
import collections
import hashlib
import hmac
import ipaddress
import logging
import re
import secrets
import time

from itsdangerous import BadSignature, URLSafeTimedSerializer

from . import db, settings

SESSION_COOKIE = "subarr_session"
CSRF_COOKIE = "subarr_csrf"
SESSION_AGE = 30 * 86400

log = logging.getLogger("subarr.auth")
_failures = collections.defaultdict(collections.deque)


# ---------------------------------------------------------------- passwords

def hash_password(pw):
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(pw, stored):
    try:
        pw.encode()
        _, salt_b64, dk_b64 = stored.split("$")
        salt, dk = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
    except (ValueError, AttributeError):
        return False
    test = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return hmac.compare_digest(test, dk)


def has_user():
    return db.q1("SELECT 1 FROM users") is not None


def good_text(*texts):
    """Can it be saved at all? Half a character can't."""
    try:
        return all(t.encode() or True for t in texts)
    except UnicodeEncodeError:
        return False


def good_account(username, pw):
    """What the pages ask for, and text that can be saved at all."""
    return bool(username) and good_text(username, pw) and len(pw) >= 8


def create_user(username, pw, first=False):
    """Replaces the only account, or leaves the old one as it was. first: only if there's none yet; False when there is."""
    pw_hash = hash_password(pw)
    with db.together():
        if first and has_user():
            return False
        db.x("DELETE FROM users")
        db.x("INSERT INTO users (username, pw_hash) VALUES (?, ?)", (username, pw_hash))
        end_sessions()
    return True


def check_credentials(username, pw):
    u = db.q1("SELECT * FROM users WHERE username=?", (username,))
    if not u:
        hash_password(pw)  # same timing whether or not the user exists
        return False
    return verify_password(pw, u["pw_hash"])


def right_password(pw):
    """The password of the only account, whatever its name."""
    u = db.q1("SELECT username FROM users")
    return bool(u) and check_credentials(u["username"], pw)


# ---------------------------------------------------------------- rate limit

def rate_limited(ip):
    dq = _failures[ip]
    while dq and dq[0] < time.time() - 300:
        dq.popleft()
    return len(dq) >= 5


def record_failure(ip):
    log.warning("wrong password from %s", ip)
    _failures[ip].append(time.time())


# ---------------------------------------------------------------- sessions

def _serializer():
    return URLSafeTimedSerializer(settings.get("secret_key"), salt="subarr-session")


def make_session(username):
    return _serializer().dumps({"u": username, "n": settings.get("_sessions") or 0})


def end_sessions():
    """Every browser has to log in again: the cookies given out so far carry an older number."""
    settings.set("_sessions", (settings.get("_sessions") or 0) + 1)


def read_session(token):
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=SESSION_AGE)
    except BadSignature:
        return None
    u = data.get("u") if data.get("n") == (settings.get("_sessions") or 0) else None
    return u if u and db.q1("SELECT 1 FROM users WHERE username=?", (u,)) else None


# ---------------------------------------------------------------- request checks

def is_local(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_private or a.is_loopback or a.is_link_local


LOCAL_ENDINGS = (".local", ".lan", ".home.arpa", ".internal", ".localdomain", ".localhost")


def known_name(request):
    """Was the page opened under a name that only this network can give? A page from the internet can have its own name
    point here, and the browser then takes it for ours. An IP address, a name without a dot or a local one can't be used for that."""
    m = re.fullmatch(r"(?:\[([0-9a-f:.]+)\]|([a-z0-9._-]+))(?::\d{1,5})?", request.headers.get("host", "").strip().lower())
    if not m:
        return False
    name = (m[1] or m[2]).rstrip(".")
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        if m[1] or not name:
            return False
    return "." not in name or name.endswith(LOCAL_ENDINGS) or name in settings.local_names()


def api_key_ok(request):
    """Header only: a key in the address would end up in the logs of every proxy on the way."""
    key = request.headers.get("x-api-key")
    return bool(key) and hmac.compare_digest(key.encode(), (settings.get("api_key") or "").encode())


def new_webhook_token():
    """Makes a new token (the old one stops working) and returns it: the only time it can be seen."""
    token = secrets.token_urlsafe(32)
    settings.set("webhook_token", hashlib.sha256(token.encode()).hexdigest())
    return token


def webhook_ok(request):
    sent = request.headers.get("x-webhook-token") or ""
    want = settings.get("webhook_token") or ""
    return bool(sent and want) and hmac.compare_digest(hashlib.sha256(sent.encode()).hexdigest(), want)


def proxied(request):
    """Came through a reverse proxy, so the address it connects from says nothing about where the person is."""
    return any(h in request.headers for h in ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip",
                                              "forwarded", "via", "x-forwarded-server", "x-forwarded-port", "x-client-ip",
                                              "true-client-ip", "cf-connecting-ip"))


_basic, _basic_key = None, secrets.token_bytes(32)       # the last right name and password, unreadable: see basic_user


def basic_user(request):
    """A browser sends name and password with every request. Once they were right, they aren't worked out again until the account
    changes, so nobody else's wrong ones at the same address (a proxy) shut the owner out."""
    global _basic
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("basic "):
        return None
    try:
        user, _, pw = base64.b64decode(h[6:]).decode().partition(":")
    except (ValueError, UnicodeDecodeError):
        return None
    ip = request.client.host if request.client else ""
    u = db.q1("SELECT pw_hash FROM users WHERE username=?", (user,))
    mark = u and (u["pw_hash"], hmac.digest(_basic_key, f"{user}:{pw}".encode(), "sha256"))
    if mark and _basic and mark[0] == _basic[0] and hmac.compare_digest(mark[1], _basic[1]):
        return user
    if rate_limited(ip):
        return None
    if check_credentials(user, pw):
        _basic = mark
        return user
    record_failure(ip)
    return None


def browser_user(request):
    """Who is this browser request from? Returns a name, '' for allowed-without-login, or None."""
    method = settings.get("auth_method")
    ip = request.client.host if request.client else ""
    if method == "external":
        return "external"
    if settings.get("auth_required") == "disabled_for_local" and is_local(ip) and not proxied(request) and known_name(request):
        return "local"
    if method == "basic":
        return basic_user(request)
    return read_session(request.cookies.get(SESSION_COOKIE))


def csrf_ok(request, token_from_body=None):
    cookie = request.cookies.get(CSRF_COOKIE)
    sent = request.headers.get("x-csrf-token") or token_from_body
    return bool(cookie and sent) and hmac.compare_digest(cookie.encode(errors="backslashreplace"), str(sent).encode(errors="backslashreplace"))


def new_csrf():
    return secrets.token_urlsafe(32)
