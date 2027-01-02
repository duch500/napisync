"""Subarr web app."""
import asyncio
import concurrent.futures
import json
import logging
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime
from html import escape

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from . import help as manual
from . import arr, asr, auth, awaiting, bazarr, clips, content, db, dense, features, history, i18n, kept, languages, logs, net, notify, pathfind, peer, plex, redact, report, results, settings, sync, tinyasr, vocab, writer
from . import guarded as watched
from .engine import JOB_NAMES, engine, job_text
from .i18n import say

__version__ = "1.2.1"
UPSTREAM = "Subarr 0.18.1"

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logs.install()
redact.install()

HERE = os.path.dirname(__file__)


@asynccontextmanager
async def lifespan(_app):
    redact.install()   # again: the server may have set up its log outputs after this module was loaded
    db.conn()
    settings.ensure_bootstrap()
    redact.clean_database()
    if results.another_chance():
        for it in db.q("SELECT app, item_id FROM items"):
            engine.refresh_item(it["app"], it["item_id"])
    if os.environ.get("SUBARR_NO_WORKER") != "1":
        engine.start()
    yield
    engine.shutdown()


app = FastAPI(title="Napisync", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(HERE, "templates"))


def page_text(key, **kw):
    """_() in the templates. The text itself may hold no HTML special characters; what goes into its gaps is escaped."""
    return Markup(i18n.lookup(key)).format(**kw) if kw else Markup(i18n.lookup(key))



STATUS = i18n.STATUS
RESYNC = ("out_of_sync",)                      # Fix all: re-time these
UNMEASURED = ("unchecked", "error", None)       # nothing is known about them
NEEDS_NEW = ("bad", "missing", "image_only")    # Generate all: these need a new subtitle

ASKING = "Asking Bazarr for a better subtitle."

TABS = {
    "out_of_sync": ("Out of sync", ("out_of_sync", "bad")),
    "missing": ("No subtitles", ("missing",)),
    "review": ("Needs review", ("review", "image_only", "error")),
    "generating": ("Being replaced", ("gen_queued", "bazarr_queued", "bazarr_wait")),
    "fixed": ("Fixed", ("fixed", "generated", "replaced")),
}

templates.env.filters["ago"] = i18n.ago
templates.env.filters["pl"] = i18n.tr
templates.env.filters["secs"] = i18n.secs
templates.env.filters["filesize"] = i18n.size
templates.env.filters["length_of"] = i18n.length
templates.env.globals["plural"] = i18n.plural
templates.env.globals["_"] = page_text
templates.env.globals["ui"] = i18n.ui
templates.env.globals["UI"] = i18n.UI
templates.env.globals["js_texts"] = i18n.js_texts
templates.env.filters["t"] = i18n.t
templates.env.filters["num"] = i18n.num
templates.env.filters["jload"] = lambda s: db.jload(s, {}) or {}
templates.env.filters["dt"] = i18n.when
templates.env.filters["clocktime"] = lambda t: datetime.fromtimestamp(t).strftime("%H:%M:%S")
templates.env.filters["langpl"] = i18n.lang
templates.env.filters["zipself"] = lambda xs: [(x, x) for x in xs]
templates.env.filters["langname"] = i18n.langname
templates.env.filters["langadj"] = lambda c: re.sub(r"(ski|cki)$", r"\1e", i18n.langname(c))      # napisy polskie
templates.env.filters["basename"] = lambda p: os.path.basename(p or "")
templates.env.filters["mmss"] = lambda t: f"{int(t // 60)}:{int(t % 60):02d}" if t is not None else ""
templates.env.globals["status_of"] = i18n.status
templates.env.globals["TABS"] = TABS
templates.env.globals["judged"] = results.judged
templates.env.globals["entry_of"] = manual.entry_of
PAUSE = ("Pauses or resumes scans and the scheduled queue. A job that has started finishes. "
         "Single files can still be checked and fixed right away. After a restart background work resumes by itself.")
templates.env.globals["PAUSE"] = PAUSE
templates.env.globals["version"] = __version__
templates.env.globals["upstream"] = UPSTREAM
templates.env.globals["features"] = features
templates.env.filters["langshort"] = lambda c: languages.file_code(c).upper()
templates.env.globals["lang_choices"] = lambda: sorted(((c, i18n.langname(c)) for c in languages.LANGS), key=lambda x: _abc(x[1]))
# Regenerate menu: biggest first. "next bigger than the one used" is marked as the suggestion.
REGEN_MODELS = [("large-v3", "The most accurate, best for translating"), ("large-v3-turbo", "Almost as good, faster"),
                ("small", "The fastest")]
LADDER = ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"]


def _abc(text):
    """Polish alphabetical order."""
    return [("aąbcćdeęfghijklłmnńoópqrsśtuvwxyzźż".find(ch), ch) for ch in text.lower()]


def suggest_model(used):
    try:
        i = LADDER.index(used)
    except ValueError:
        return "large-v3-turbo"
    nxt = [m for m in LADDER[i + 1:] if m in dict(REGEN_MODELS)]
    return nxt[0] if nxt else ""


templates.env.globals["REGEN_MODELS"] = REGEN_MODELS
templates.env.globals["default_model"] = lambda: asr.generate_model()
templates.env.globals["suggest_model"] = suggest_model


# ------------------------------------------------------------------ middleware

def page_language(request):
    """Before anybody is logged in: the language picked on that page (?lang=), kept in a cookie. None: the one from Settings."""
    code = request.query_params.get("lang") or request.cookies.get(LANG_COOKIE)
    return code if code in i18n.UI else None


LANG_COOKIE = "napisync_lang"
PUBLIC = ("/static/", "/api/health", "/login", "/setup", "/favicon.ico")


def guarded(response):
    """What tells the browser not to run or frame anything foreign: on every answer there is."""
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'")
    return response


@app.middleware("http")
async def security(request: Request, call_next):
    return guarded(await let_in(request, call_next))


async def let_in(request, call_next):
    path = request.scope["path"]       # the one the pages are found by; request.url is made with what the browser says in Host
    method = request.method
    i18n.page_language(page_language(request) if path in ("/login", "/setup") else None)
    request.state.user = None
    request.state.csrf = request.cookies.get(auth.CSRF_COOKIE) or auth.new_csrf()

    if path.startswith("/api/peer/") and not peer.configured():
        return JSONResponse({"error": "not connected"}, status_code=404)       # Dubbarr isn't set up here
    if path.startswith("/api/webhook/"):
        if not auth.webhook_ok(request):
            return JSONResponse({"error": i18n.t("missing or wrong X-Webhook-Token header")}, status_code=401)
    elif path.startswith(PUBLIC):
        if path == "/setup" and auth.has_user():
            return RedirectResponse("/login", 303)
    elif path.startswith("/api/") and auth.api_key_ok(request):
        request.state.user = "api"
    else:
        if settings.get("auth_method") != "external" and not auth.has_user():
            return RedirectResponse("/setup", 303) if not path.startswith("/api/") else \
                JSONResponse({"error": i18n.t("Create an account first.")}, status_code=401)
        user = auth.browser_user(request)
        if user is None:
            if settings.get("auth_method") == "basic":
                return Response("Login required", 401, {"WWW-Authenticate": 'Basic realm="Napisync"'})
            if path.startswith("/api/"):
                return JSONResponse({"error": i18n.t("Log in first.")}, status_code=401)
            return RedirectResponse("/login", 303)
        request.state.user = user
        if method not in ("GET", "HEAD", "OPTIONS") and path.startswith("/api/") and not auth.csrf_ok(request):
            return JSONResponse({"error": i18n.t("The page is out of date. Reload it and try again.")}, status_code=403)

    response = await call_next(request)
    if not request.cookies.get(auth.CSRF_COOKIE):
        response.set_cookie(auth.CSRF_COOKIE, request.state.csrf, samesite="strict", httponly=False,
                            secure=request.url.scheme == "https", max_age=auth.SESSION_AGE)
    if path in ("/login", "/setup") and request.query_params.get("lang") in i18n.UI:
        response.set_cookie(LANG_COOKIE, request.query_params["lang"], samesite="lax", httponly=True,
                            secure=request.url.scheme == "https", max_age=auth.SESSION_AGE)
    return response


app.add_middleware(net.Limit)       # the last one added is the first to see a request


@app.exception_handler(Exception)
async def crash_page(request: Request, exc: Exception):
    logging.getLogger("subarr").exception("error on %s", request.scope["path"])
    msg = redact.redact(f"{exc.__class__.__name__}: {exc}")[:500]
    if request.scope["path"].startswith("/api/"):
        return guarded(JSONResponse({"error": msg}, status_code=500))
    return guarded(templates.TemplateResponse(request, "error.html", {"request": request, "where": request.scope["path"], "msg": msg, **look(request)},
                                              status_code=500))


@app.exception_handler(OverflowError)
async def too_big(request: Request, exc: OverflowError):
    """A number no title, file or setting can have."""
    return JSONResponse({"error": "bad number"}, status_code=400)


# ------------------------------------------------------------------ page helpers

def counts():
    c = {r["status"]: r["n"] for r in db.q(
        "SELECT status, COUNT(*) n FROM files GROUP BY status")}
    n = results.tally()
    for tab, (_, sts) in TABS.items():
        c["tab_" + tab] = sum(n.get(s, 0) for s in sts)
    c["series"] = (db.q1("SELECT COUNT(*) n FROM items WHERE app='sonarr'") or {}).get("n", 0)
    c["movies"] = (db.q1("SELECT COUNT(*) n FROM items WHERE app='radarr'") or {}).get("n", 0)
    c["files"] = sum(v for k, v in c.items() if k in STATUS)
    return c


GOODS = ("in_sync", "fixed", "replaced", "generated", "trusted")


def job_label(job):
    if not job:
        return ""
    return shown(job, i18n.DOING)


def shown(job, words=JOB_NAMES):
    """A job in the page's language: its name, then the title and episode as they are."""
    first, text = JOB_NAMES.get(job[0], ""), job_text(job)
    return i18n.t(words.get(job[0], first)) + text[len(first):] if first and text.startswith(first) else text


def now_text():
    """The line at the top of every page: what's being done, what comes next, and what waits for the working hours."""
    ready, checks, heavy = engine.queue_split()
    t, rest = settings.local_now(), [i18n.t("{n} in the queue", n=ready)] if ready else []
    if not engine.paused:
        for n, allowed in ((checks, settings.checks_allowed), (heavy, settings.generation_allowed)):
            if n:
                when = settings.next_open(allowed, t)
                rest.append(i18n.plural(n, "waiting") + (i18n.t(" until {when}", when=when) if when else i18n.t(" for the working hours")))
    if engine.current:
        return job_label(engine.current) + (f" ({', '.join(rest)})" if rest else "")
    if engine.paused:
        return i18n.t("On hold ({n} in the queue)", n=checks + heavy) if checks + heavy else i18n.t("On hold")
    return "" if ready else ", ".join(rest)


def look(request):
    """How this browser wants the pages to look: the theme, the animations and the folded menu are its own choice."""
    theme = request.cookies.get("napisync_theme")
    return {"theme": theme if theme in ("light", "dark") else "", "still": request.cookies.get("napisync_still") == "1",
            "nomenu": request.cookies.get("napisync_nomenu") == "1", "version": __version__}


def render(request, name, **ctx):
    base = {
        "request": request,
        "path": request.scope["path"],
        "counts": counts(),
        "csrf": request.state.csrf,
        "dry_run": settings.get("dry_run"),
        "apps": {a: arr.client(a).configured for a in ("sonarr", "radarr")},
        "bazarr_on": bazarr.Bazarr().configured,
        "dubbarr_on": peer.configured(),
        "jellyfin_on": plex.jellyfin_on(),
        "next_scan": engine.next_full_scan,
        "busy": engine.current is not None,
        "current": job_label(engine.current),
        "queued": engine.queue_size(),
        "paused": engine.paused,
        "now": now_text(),
        "planned": (db.q1("SELECT COUNT(*) n FROM planned") or {}).get("n", 0),
        "unseen": len(history.unseen()),
        "missing": {a: m for a in ("sonarr", "radarr") if (m := settings.get(f"_missing_{a}"))},
        "offline": sorted(engine.offline), "parked": len(engine.parked),
        "user": request.state.user,
        "auth_method": settings.get("auth_method"),
        "target": ", ".join(i18n.langname(c) for c in languages.wanted()),
        "progress": progress(),
        **look(request),
        "langs": languages.wanted(),
    }
    base.update(ctx)
    return templates.TemplateResponse(request, name, base)


async def body(request):
    try:
        data = await request.json()
    except (ValueError, RecursionError):
        data = {}
    return data if isinstance(data, dict) else {}


def field(form, name):
    """What was typed in a form; a file sent in its place is nothing."""
    v = form.get(name)
    return v if isinstance(v, str) else ""


def ids_of(data):
    out = []
    for v in (data.get("ids") or [])[:20000]:
        try:
            out.append(int(v))
        except (TypeError, ValueError):
            pass
    return out


NOW_MAX = 10   # titles checked right away when selected together
OFF = "This feature is switched off in Napisync."


def app_of(data):
    a = data.get("app")
    return a if a in ("sonarr", "radarr") else None


# ------------------------------------------------------------------ auth pages

def _login_cookie(resp, request, user):
    resp.set_cookie(auth.SESSION_COOKIE, auth.make_session(user), httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", max_age=auth.SESSION_AGE)


def strange_name(request):
    """The first account can be made only under a name of this network: see auth.known_name. None: it's fine."""
    if auth.known_name(request):
        return None
    return templates.TemplateResponse(request, "setup.html", {"request": request, **look(request), "error": None, "closed": True,
                                                              "csrf": request.state.csrf}, status_code=403)


@app.get("/setup", response_class=HTMLResponse)
def setup_page(request: Request):
    if no := strange_name(request):
        return no
    return templates.TemplateResponse(request, "setup.html", {"request": request, **look(request), "error": None,
                                                              "csrf": request.state.csrf})


@app.post("/setup")
async def setup_post(request: Request):
    if no := strange_name(request):
        return no
    form = await request.form()
    if not auth.csrf_ok(request, field(form, "csrf")):
        return RedirectResponse("/setup", 303)
    user, pw, pw2 = field(form, "username").strip(), field(form, "password"), field(form, "password2")
    method = form.get("auth_method") if form.get("auth_method") in ("forms", "basic") else "forms"
    required = form.get("auth_required") if form.get("auth_required") in ("enabled", "disabled_for_local") else "enabled"
    error = None
    if not auth.good_account(user, pw):
        error = i18n.t("Enter a username and a password with at least 8 characters.")
    elif pw != pw2:
        error = i18n.t("The passwords differ.")
    if error:
        return templates.TemplateResponse(request, "setup.html", {"request": request, **look(request), "error": error,
                                                                  "csrf": request.state.csrf})
    with db.together():
        if not auth.create_user(user, pw, first=True):
            return RedirectResponse("/login", 303)
        settings.set("auth_method", method)
        settings.set("auth_required", required)
        settings.set("ui_language", i18n.ui())
    resp = RedirectResponse("/welcome", 303)
    _login_cookie(resp, request, user)
    return resp


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if settings.get("auth_method") != "forms":
        return RedirectResponse("/", 303)
    return templates.TemplateResponse(request, "login.html", {"request": request, **look(request), "error": None,
                                                              "csrf": request.state.csrf})


@app.post("/login")
async def login_post(request: Request):
    form = await request.form()
    ip = request.client.host if request.client else ""
    ctx = {"request": request, "csrf": request.state.csrf, **look(request)}
    if not auth.csrf_ok(request, field(form, "csrf")):
        return templates.TemplateResponse(request, "login.html", {**ctx, "error": i18n.t("Your session has expired, try again.")})
    if auth.rate_limited(ip):
        return templates.TemplateResponse(request, "login.html", {**ctx, "error": i18n.t("Too many attempts. Wait 5 minutes.")},
                                          status_code=429)
    user = field(form, "username").strip()
    if not auth.good_text(user, field(form, "password")) or not auth.check_credentials(user, field(form, "password")):
        auth.record_failure(ip)
        return templates.TemplateResponse(request, "login.html", {**ctx, "error": i18n.t("Wrong username or password.")},
                                          status_code=401)
    resp = RedirectResponse("/", 303)
    _login_cookie(resp, request, user)
    return resp


@app.post("/logout")
async def logout(request: Request):
    form = await request.form()
    resp = RedirectResponse("/login", 303)
    if auth.csrf_ok(request, field(form, "csrf")):
        resp.delete_cookie(auth.SESSION_COOKIE)
        if auth.read_session(request.cookies.get(auth.SESSION_COOKIE)):
            auth.end_sessions()       # a copy of the cookie is of no use any more
    return resp


# ------------------------------------------------------------------ pages

@app.get("/")
def home():
    return RedirectResponse("/series", 303)


def words(texts):
    """{key: English} -> {key: the page's language}"""
    return {k: i18n.t(v) for k, v in texts.items()}


FILTERS = {     # library: which titles to show. The last four came with Subarr's pages and still work in old links
    "": "All", "review": "Needs review", "resync": "Out of sync", "bad": "Can't be fixed", "missing": "No subtitles",
    "unseen": "Fixed, not looked at", "cc": "CC in the picture", "notes": "Notes about the text", "swapped": "Good ones swapped", "busy": "Being replaced", "green": "In sync", "na": "Not applicable",
    "none": "Not checked", "red": "Out of sync or missing", "yellow": "To check", "gen": "Need new subtitles"}
SORTS = {"title": "By title", "problems": "Problems first", "new": "Newest first"}
SHOWS = {"all": "All", "monitored": "Monitored", "unmonitored": "Not monitored"}
REPORT = [  # (label, statuses, colour, where clicking goes)
    ("Good", ("in_sync", "fixed", "generated", "trusted", "replaced"), "ok", ""),
    ("Out of sync", ("out_of_sync",), "miss", "/queue?tab=out_of_sync"),
    ("Can't be fixed", ("bad",), "miss", "/queue?tab=out_of_sync"),
    ("No subtitles", ("missing",), "miss", "/queue?tab=missing"),
    ("Can't be read", ("image_only", "error"), "rev", "/queue?tab=review"),
    ("Needs review", ("review",), "rev", "/queue?tab=review"),
    ("Being replaced", ("gen_queued", "bazarr_queued", "bazarr_wait"), "rep", "/queue?tab=generating"),
    ("Not checked", ("unchecked",), "off", ""),
]
BUSY = ("gen_queued", "bazarr_queued", "bazarr_wait")


def lang_line(c, movie):
    """One language of a title in a few words: (colour, text). c: {status: how many files}"""
    if movie and len(c) == 1:
        label, cls = i18n.status(next(iter(c)))
        return cls, label
    n = sum(c.values())
    good = sum(c.get(s, 0) for s in GOODS)
    worst = lambda *sts: sum(c.get(s, 0) for s in sts)      # noqa: E731
    if x := worst("out_of_sync", "bad"):
        return "miss", i18n.plural(x, "out of sync")
    if x := worst("missing"):
        return "miss", i18n.t("missing in {x}", x=x)
    if x := worst("error"):
        return "gave", i18n.plural(x, "error")
    if x := worst("review", "image_only"):
        return "rev", i18n.t("{x} to review", x=x)
    if x := worst(*BUSY):
        return "rep", i18n.t("{n} in progress", n=x)
    if x := worst("unchecked"):
        return "off", i18n.t("Not checked") if x == n else i18n.plural(x, "not checked")
    left = n - worst("na", "ignored")
    return ("ok", i18n.t("{good} of {left}", good=good, left=left)) if left else ("off", i18n.t("Ignored") if worst("ignored") and not worst("na") else i18n.t("Not applicable"))


RANK = {"miss": 0, "gave": 1, "rev": 2, "rep": 3, "off": 4, "ok": 5}


def cover_lines(by_lang, movie):
    """What a cover says: a line for each language, or a summary when there are many."""
    lines = [(languages.file_code(code).upper(), *lang_line(c, movie)) for code, c in by_lang.items() if c]
    if len(lines) <= 3:
        return lines
    if len({x[1:] for x in lines}) == 1 and lines[0][1] != "ok":
        return [("", *lines[0][1:])]
    off = [x for x in lines if x[1] != "ok"]
    return [("", "ok", i18n.t("{lines} of {lines2} languages", lines=len(lines) - len(off), lines2=len(lines)))] + sorted(off, key=lambda x: RANK[x[1]])[:1]


def library(request, app_name, page_title):
    qp = request.query_params
    q = (qp.get("q") or "").strip().lower()
    state = qp.get("state") if qp.get("state") in FILTERS else ""
    show = qp.get("show") if qp.get("show") in SHOWS else "all"
    sort = qp.get("sort") or request.cookies.get("napisync_sort") or "title"
    sort = sort if sort in SORTS else "title"
    view = qp.get("view") or request.cookies.get("subarr_view") or "posters"
    view = view if view in ("posters", "table") else "posters"
    items = db.q("SELECT * FROM items WHERE app=? ORDER BY sort_title", (app_name,))
    total = len(items)
    found = results.by_item(app_name)
    captions = {r["item_id"]: r["n"] for r in db.q("SELECT item_id, COUNT(*) n FROM files WHERE app=? AND " + db.CC_SHOWN + " GROUP BY item_id", (app_name,))}
    notes, swaps = results.with_notes(app_name), watched.swapped(app_name)
    sure = certain(app_name)
    unseen = {}
    for r in history.unseen(app_name):
        unseen[r["item_id"]] = unseen.get(r["item_id"], 0) + 1
    if q:
        items = [i for i in items if q in (i["title"] or "").lower()]
    if show != "all":
        items = [i for i in items if bool(i["enabled"]) == (show == "monitored")]
    for i in items:
        i["m"] = db.jload(i["meta"], {}) or {}
        by = found.get(i["item_id"], {})
        sts = {s for c in by.values() for s in c}
        i["lines"] = cover_lines(by, app_name == "radarr")
        i["rank"] = min((RANK[x[1]] for x in i["lines"]), default=9)
        i["unseen"] = unseen.get(i["item_id"], 0)
        i["cc"] = captions.get(i["item_id"], 0)
        i["sure"] = sure.get(i["item_id"])
        i["in"] = {"", i["state"] or "none"} | {k for k, on in (
            ("review", sts & {"review", "image_only", "error"}), ("resync", sts & set(RESYNC)), ("bad", "bad" in sts),
            ("missing", "missing" in sts), ("unseen", i["unseen"]), ("cc", i["cc"]), ("notes", notes.get(i["item_id"])), ("swapped", swaps.get(i["item_id"])), ("busy", sts & set(BUSY)), ("na", sts == {"na"}),
            ("gen", sts & set(NEEDS_NEW))) if on}
    chips = [(k, i18n.t(name), n) for k, name in FILTERS.items() if (n := sum(k in i["in"] for i in items)) or k in ("", state)]
    chips = [c for c in chips if c[0] not in ("red", "yellow", "gen") or c[0] == state]
    items = [i for i in items if state in i["in"]]
    if sort == "problems":
        items.sort(key=lambda i: i["rank"])
    elif sort == "new":
        items.sort(key=lambda i: -(i["year"] or 0))
    fc = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM files WHERE app=? GROUP BY status", (app_name,))}
    report = [(i18n.t(label), sum(fc.get(s, 0) for s in sts), cls, link) for label, sts, cls, link in REPORT]
    resp = render(request, "library.html", app_name=app_name, page_title=page_title, items=items[:3000], total=total, q=q, state=state,
                  show=show, sort=sort, view=view, chips=chips, sorts=words(SORTS), shows=words(SHOWS), report=report, report_files=sum(fc.values()))
    for key, cookie, v in (("view", "subarr_view", view), ("sort", "napisync_sort", sort)):
        if qp.get(key):
            resp.set_cookie(cookie, v, samesite="lax", max_age=365 * 86400)
    return resp


@app.get("/series", response_class=HTMLResponse)
def series(request: Request):
    return library(request, "sonarr", i18n.t("Series"))


@app.get("/movies", response_class=HTMLResponse)
def movies(request: Request):
    return library(request, "radarr", i18n.t("Movies"))


@app.get("/item/{app_name}/{item_id}", response_class=HTMLResponse)
def item_page(request: Request, app_name: str, item_id: int):
    item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app_name, item_id))
    if not item:
        return RedirectResponse("/", 303)
    item["m"] = db.jload(item["meta"], {}) or {}
    item["another"] = arr.another_film(item["m"])
    files = db.q("SELECT * FROM files WHERE app=? AND item_id=? ORDER BY season DESC, episode", (app_name, item_id))
    if not files and item["file_count"]:
        engine.enqueue("list_item", app_name, item_id)  # so that single files can be checked, monitored or not
    changes = {c["file_id"]: c for c in db.q("SELECT * FROM changes WHERE app=? AND item_id=? AND status='active' AND kind!='strip_cc' "
                                              "ORDER BY id", (app_name, item_id))}
    by_lang = {(c["file_id"], c["lang"] or (db.jload(c["extra"], {}) or {}).get("lang")): c for c in db.q(
        "SELECT * FROM changes WHERE app=? AND item_id=? AND status='active' AND kind!='strip_cc' ORDER BY id", (app_name, item_id))}
    origins = {}        # where the words of each subtitle came from: a later shift doesn't change that, a translation does
    for c in db.q("SELECT file_id, lang, extra FROM changes WHERE app=? AND item_id=? AND status='active' AND kind IN ('bazarr', 'translate') "
                  "ORDER BY id", (app_name, item_id)):
        origins[c["file_id"], c["lang"]] = (db.jload(c["extra"], {}) or {}).get("origin")
    cuts = {c["file_id"]: {**c, **(db.jload(c["extra"], {}) or {})} for c in db.q(
        "SELECT * FROM changes WHERE app=? AND item_id=? AND status='active' AND kind='strip_cc' ORDER BY id", (app_name, item_id))}
    dubs = peer.files(app_name, item_id) if peer.configured() else {}
    awaits = {(e["file_id"], e["lang"]): e for e in awaiting.listed("human", app_name)}
    waits = {(e["file_id"], e["lang"]): e for e in awaiting.listed(app=app_name) if e["why"] or e["after"] > time.time()}
    guards = {(g["file_id"], g["lang"]): g for g in db.q("SELECT g.* FROM guarded g JOIN files f ON f.app=g.app AND f.file_id=g.file_id WHERE f.app=? AND f.item_id=?", (app_name, item_id))}
    seasons = {}
    for f in files:
        f["dub"] = dubs.get(int(f["file_id"])) or {}
        f["v"] = db.jload(f["verdict"], {}) or {}
        f["src"] = db.jload(f["source"], {}) or {}
        f["change"] = changes.get(f["file_id"])
        f["cut"] = cuts.get(f["file_id"])
        f["cc_off"] = bool(f["cc"] and f["cc_ignored"]) and f["cc_ignored"] == f["cc_sig"]
        said = db.jload(f["cc_langs"], []) or []
        f["cc_said"] = ", ".join(i18n.langname(c) if c else i18n.t("unknown") for c in said) or i18n.t("unknown")
        seasons.setdefault(f["season"] if app_name == "sonarr" else 0, []).append(f)

    for f in files:
        m = f["src"].get("model")
        if not m and f["src"].get("kind") in ("generated", "realigned"):
            hit = re.search(r"([\w.-]+) model", f.get("detail") or "")
            m = hit.group(1) if hit else ""
        f["model"] = m or ""
        f["ours"] = f["src"].get("kind") in ("generated", "realigned")
        found = results.rows(app_name, f["file_id"])
        before = engine.rate_first(item, found)
        f["results"] = [f] if len(found) == 1 else [
            {**f, **r, "lang": code, "v": db.jload(r["verdict"], {}) or {}, "src": db.jload(r["source"], {}) or {}}
            for code, r in found.items()]
        c = f["change"]
        f["change_why"] = (db.jload(c["extra"], {}) or {}).get("conflict") if c else None
        for r in f["results"]:    # Restore belongs to the language it changed
            if r is not f and r["change"] and (r["change"]["lang"] or (db.jload(r["change"]["extra"], {}) or {}).get("lang")) not in (None, r["lang"]):
                r["change"] = None
        if len(found) > 1 and f["change"]:       # one fix in each language: each row has its own
            for r in f["results"]:
                r["change"] = r["change"] or by_lang.get((f["file_id"], r["lang"]))
        others = results.others(app_name, f["file_id"])
        for r in f["results"]:
            r["lang"] = r.get("lang") or languages.wanted()[0]
            r["awaits"] = awaits.get((f["file_id"], r["lang"]))
            r["waits"] = waits.get((f["file_id"], r["lang"])) if r["status"] not in results.QUEUED else None
            r["ask"] = bool(r["waits"] and r["waits"]["after"] > time.time())       # not when it's only the day's limit
        for r in f["results"]:
            r["others"] = others.get(r["lang"], [])
            r["rate_first"] = before.get(r["lang"])
            r["failed"] = results.why_failed(app_name, f["file_id"], r["lang"])
            r["origin"] = origins.get((f["file_id"], r["lang"]))
            r["guard"] = guards.get((f["file_id"], r["lang"]))
            r["guardable"] = r["status"] in GUARD and (r["src"].get("kind") == "sidecar" or bool(r["src"].get("written")))
            r["good"] = r["status"] in (*GOODS, "na", "ignored") and not r["others"] and not (r["v"].get("content"))
            r["translate"] = r["lang"] != "eng" and any(x["lang"] == "eng" and x["status"] in ("in_sync", "fixed", "replaced") for x in f["results"])
            r["untranslated"] = content.untranslated(r["v"].get("content"))
            r["watch"] = bool(r["change"] and r["change"]["kind"] in history.TIMES)
        fixable = [r["lang"] for r in f["results"] if r["status"] in UNMEASURED or r["status"] in RESYNC and dense.sure(r["v"])]
        f["sure"] = {k: 1 for k in ("all", *fixable)} if fixable and len(languages.wanted()) > 1 else None     # for a selection
        many = len(f["results"]) > 3
        f["shown"] = [r for n, r in enumerate(f["results"]) if not many or n < 2 or not r["good"] or r["watch"] or (r["guard"] or {}).get("swapped")]
        f["folded"] = [r for r in f["results"] if r not in f["shown"]]

    def groups(fs):
        return {"cc": [f["file_id"] for f in fs if f["cc"] == 1 and not f["cc_off"]], "regen": [f["file_id"] for f in fs if f.get("ours") and f["status"] in ("generated", "fixed")],
                "all": [f["file_id"] for f in fs], "off": sum(any(r["status"] in RESYNC for r in f["results"]) for f in fs),
                "fix": [f["file_id"] for f in fs if any(r["status"] in RESYNC and dense.sure(r["v"]) for r in f["results"])],
                "fix_in": {code: found for code in languages.wanted() if (found := [
                    f["file_id"] for f in fs if any(r["lang"] == code and r["status"] in RESYNC and dense.sure(r["v"]) for r in f["results"])])},
                "look": sum(r["status"] in RESYNC and not dense.sure(r["v"]) for f in fs for r in f["results"]),
                "waits": [f["file_id"] for f in fs if any(r["ask"] for r in f["results"])],
                "english": [f["label"] for f in fs if any(content.untranslated(r["v"].get("content")) for r in f["results"])],
                "machine": [f["file_id"] for f in fs if any(r["v"].get("machine") and not r["awaits"] for r in f["results"])],
                "awaits": [f["file_id"] for f in fs if any(r["awaits"] for r in f["results"])],
                "gen": [f["file_id"] for f in fs if any(r["status"] in NEEDS_NEW for r in f["results"])],
                "good": [f["file_id"] for f in fs if f["status"] in GOODS and f.get("extras") != 0],
                "extras": sum(f.get("extras") or 0 for f in fs if f["status"] in GOODS)}
    bulk = {k: {**groups(v), "season": k or 0} for k, v in seasons.items()}
    bulk["show"] = groups(files)
    log = db.q("SELECT * FROM activity WHERE app=? AND item_id=? ORDER BY id DESC LIMIT 30", (app_name, item_id))
    item["anime_why"] = engine.anime_reason(item)
    auto_item = dict(item, anime=None)
    item["anime_auto"] = engine.anime_reason(auto_item)
    drawn = {str(g).lower() for g in item["m"].get("genres") or []} & {"animation", "anime"}
    item["anime_ask"] = bool(item["anime"] is not None or item["anime_auto"] or drawn or
                             str(item["m"].get("original_language") or "").lower() == "japanese")     # elsewhere it only takes up room
    looked = engine.surveyed.get((app_name, item_id))
    if looked and time.time() - looked["at"] > 3600:
        looked = None
    return render(request, "item.html", looked=looked, keep_sdh=settings.get("keep_sdh_forced"), item=item, app_name=app_name, seasons=seasons, log=log, bulk=bulk,
                  dubbarr_link=peer.link(f"/item/{app_name}/{item_id}") if peer.configured() else "",
                  s=item["s"] if "s" in item else db.jload(item["summary"], {}) or {})


@app.get("/queue", response_class=HTMLResponse)
def queue_page(request: Request):
    tab = request.query_params.get("tab") or "out_of_sync"
    if tab not in TABS:
        tab = "out_of_sync"
    tolerance = tab in ("review", "out_of_sync")
    rows = (results.tolerable if tolerance else results.listed)(TABS[tab][1])
    fixes = {}
    for u in reversed(db.q("SELECT id, app, file_id, lang, seen FROM changes WHERE status='active' AND kind NOT IN ('undo', 'strip_cc') ORDER BY id DESC LIMIT 5000")):
        fixes[u["app"], u["file_id"], u["lang"]] = u
    for r in rows:
        r["change"] = fixes.get((r["app"], r["file_id"], r["lang"]))
    return render(request, "queue.html", tab=tab, rows=rows, accepted=len(results.accepted()) if tolerance else 0,
                  gaps=sorted(r["gap"] for r in rows if r["gap"] is not None and r["gap"] <= MOST_TOLERATED) if tolerance else [], most=MOST_TOLERATED)


@app.get("/activity", response_class=HTMLResponse)
def activity_page(request: Request):
    rows = db.q("SELECT * FROM activity ORDER BY id DESC LIMIT 300")
    titles = {(i["app"], i["item_id"]): i["title"] for i in db.q("SELECT app, item_id, title FROM items")}
    for r in rows:
        r["item_title"] = titles.get((r["app"], r["item_id"]))
    return render(request, "activity.html", rows=rows)


@app.get("/logs", response_class=HTMLResponse)
def logs_page(request: Request):
    level = "WARNING" if request.query_params.get("level") == "WARNING" else ""
    return render(request, "logs.html", rows=logs.listed(level), level=level)


KINDS = {"retime": "Timing corrected", "manual": "Shifted by hand", "bazarr": "Replacement by Bazarr", "translate": "Translated by Bazarr", "undo": "Undone change", "guard": "Guarded subtitles brought back", "settings": "Settings",
         "clean": "Formatting codes removed", "remove_sidecar": "Subtitles put aside", "remove_embedded": "Track removed",
         "generate": "Generated subtitles", "realign": "Corrected line by line", "recase": "Capital letters corrected", "strip_cc": "CC cut out of the video"}
CHANGE_STATUS = {"active": "in effect", "restored": "undone", "done": "in effect", "expired": "backup deleted"}


@app.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    plans = history.planned()
    for p in plans:
        p["preview"] = db.jload(p["preview"], []) or []
    return render(request, "history.html", groups=history.listed(), plans=plans, kinds=words(KINDS), change_status=words(CHANGE_STATUS),
                  setting_name=i18n.setting, setting_value=i18n.value)


# ------------------------------------------------------------------ judged by you: the pages

def clip_state(app_name, file_id, sig=None, change=None):
    """What the player needs, or None when there's nothing to play. old: the files changed since."""
    m = clips.meta(app_name, file_id)
    if not m or not m.get("times"):
        return None
    return {"times": m["times"], "length": m["length"], "speech": m.get("speech") or [], "url": f"/clip/{app_name}/{file_id}/",
            "made": int(m["made"]), "subs": {code: x["cues"] for code, x in m["subs"].items()},
            "both": (m.get("changes") or {}).get(str(change)), "old": bool(sig and m.get("sig") and sig != m["sig"])}


@app.get("/rate/{app_name}/{file_id}/{lang}", response_class=HTMLResponse)
def rate_page(request: Request, app_name: str, file_id: int, lang: str):
    at = one_file({"app": app_name, "file_id": file_id, "lang": lang})
    if not at:
        return RedirectResponse("/queue?tab=review", 303)
    f = db.q1("SELECT f.*, i.title FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id WHERE f.app=? AND f.file_id=?", (app_name, file_id))
    if not f:
        return RedirectResponse("/queue?tab=review", 303)
    rows = results.rows(app_name, file_id)
    r, item = rows[lang], db.q1("SELECT meta FROM items WHERE app=? AND item_id=?", (app_name, f["item_id"]))
    waiting = [(x["app"], x["file_id"], x["lang"]) for x in results.listed(("review",))]
    here = waiting.index(at) if at in waiting else -1
    rest = [x for x in waiting[here + 1:] + waiting[:max(0, here)] if x != at]
    return render(request, "rate.html", f=f, r=r, lang=lang, first=engine.rate_first(item, rows).get(lang), place=here + 1, waiting=len(waiting), next=rest[0] if rest else None,
                  clip=clip_state(app_name, file_id, r["sig"]), max_shift=MAX_SHIFT,
                  other=next((c for c in languages.wanted() if c != lang), ""))


@app.get("/offers/{app_name}/{file_id}/{lang}", response_class=HTMLResponse)
def offers_page(request: Request, app_name: str, file_id: int, lang: str):
    at = one_file({"app": app_name, "file_id": file_id, "lang": lang})
    if not at:
        return RedirectResponse("/", 303)
    f = db.q1("SELECT f.*, i.title FROM files f JOIN items i ON i.app=f.app AND i.item_id=f.item_id WHERE f.app=? AND f.file_id=?", (app_name, file_id))
    if not f:
        return RedirectResponse("/", 303)
    listed = engine.offers.get(at)
    return render(request, "offers.html", f=f, r=results.rows(app_name, file_id)[lang], lang=lang, offers=listed, about=engine.about_offers(app_name, file_id, listed, f["path"]),
                  asking=at not in engine.offers and engine.offers_wanted(*at),
                  running=engine.current == ("offers", *at), failed=results.why_failed(*at))


@app.get("/change/{cid}", response_class=HTMLResponse)
def change_page(request: Request, cid: int):
    ch = history.change(cid)
    if not ch:
        return RedirectResponse("/history", 303)
    there = db.q1("SELECT 1 FROM files WHERE app=? AND file_id=?", (ch["app"], ch["file_id"]))
    return render(request, "change.html", ch=ch, kinds=words(KINDS), change_status=words(CHANGE_STATUS), there=bool(there),
                  editable=bool(there) and ch["lang"] in languages.wanted(),
                  clip=clip_state(ch["app"], ch["file_id"], change=cid) if there else None)


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    base = str(request.base_url).rstrip("/")
    n, size = clips.usage()
    return render(request, "settings.html", clip_usage=(n, i18n.size(size)), wanted=languages.wanted(), s=settings.all_public(), base_url=base, media_writable=settings.get("_media_writable"),
                  whisper_ok=asr.available(), tiny_ok=tinyasr.available(), cuda=asr.cuda_ok(), models=asr.MODELS, gen_models=asr.GEN_MODELS,
                  username=(db.q1("SELECT username FROM users") or {}).get("username", ""),
                  events=words(notify.EVENTS), **schedule_clock())


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return render(request, "help.html", chapters=manual.page(i18n.ui()))


STEPS = {"connect": "Sonarr and Radarr", "folders": "Folders", "languages": "Languages", "hours": "Working hours", "done": "Ready"}


def zone_choices():
    return [("", i18n.t("As on the server ({zone})", zone=settings.server_zone())), *((z, z) for z in settings.zones())]


def schedule_clock():
    return {"clock": settings.local_now().strftime("%H:%M"), "zones": zone_choices}


@app.get("/welcome", response_class=HTMLResponse)
def welcome_page(request: Request):
    """The first steps after installing. Can be opened again at any time: it only shows and saves ordinary settings."""
    order = list(STEPS)
    step = request.query_params.get("step")
    n = order.index(step) if step in STEPS else 0
    return render(request, "welcome.html", step=order[n], steps=words(STEPS), before=order[n - 1] if n else "", after=order[min(n + 1, len(order) - 1)],
                  s=settings.all_public(), **schedule_clock())


def look_at_folders(mappings):
    """[{path, local, ok, text}] of the main folders of Sonarr and Radarr. Reads the library: only after a click."""
    out = []
    for name in arr.configured_apps():
        try:
            paths = [r["path"].rstrip("/") for r in arr.client(name).get("/rootfolder") or [] if r.get("path")]
        except arr.ArrError as e:
            out.append({"path": name.title(), "local": name.title(), "ok": False, "text": i18n.tr(str(e))})
            continue
        for p in paths:
            local = settings.map_path(p, text=mappings)
            try:
                with os.scandir(local) as found:
                    full = any(e.is_dir() for e in found)
                text = i18n.t("Found, with permission to write.") if os.access(local, os.W_OK) else i18n.t("Found, read-only: enough for checking, not for fixing.")
                if not full:
                    text = i18n.t("The folder is empty. Is the disk or the network share mounted?")
            except PermissionError:
                full, text = False, i18n.t("Napisync has no permission to read this folder. Check the user and group in the .env file.")
            except OSError:
                full, there = False, pathfind.same_name(p)
                text = i18n.t("Not found, but there is a folder of the same name: {folder}. If that's the one, enter below: {line}", folder=there, line=f"{p}={there}") if there else \
                    i18n.t("Not found. Mount the library under the same path as in Sonarr, or enter the paths below.")
            out.append({"path": p, "local": local, "ok": full, "text": text})
    return out


@app.post("/api/welcome/folders")
async def api_welcome_folders(request: Request):
    data = await body(request)
    mappings = str(data.get("path_mappings") or "")[:4000]
    folders = await asyncio.to_thread(look_at_folders, mappings)
    if not folders:
        return JSONResponse({"error": i18n.t("Connect Sonarr or Radarr first.")}, 400)
    return {"folders": folders}


# ------------------------------------------------------------------ JSON API

@app.get("/api/health")
async def health():
    """Asks nobody and waits for nothing: neither the database nor a thread that something slow may hold."""
    return {"status": "ok"} if engine.alive() else JSONResponse({"status": "the work in the background stands still, see the logs"}, 503)


LANE_INFO = {
    "urgent": ("Clicked by you", "They go first, whatever the schedule and the pause say."),
    "many": ("Many files at once", "They come after single clicks, whatever the schedule and the pause say."),
    "sync": ("Syncing", "Reading titles and files from Sonarr and Radarr and looking for changes on the disk. On schedule."),
    "light": ("Checking and fixing", "Measuring, fixing, Bazarr and tidying up for monitored titles. On schedule."),
    "heavy": ("Generating", "Whisper makes new subtitles. During the generating hours."),
}


def tasks_state():
    lanes = []
    for name, jobs, total in engine.snapshot(200):
        if name == "heavy" and not total and not features.GENERATE:
            continue
        title, note = map(i18n.t, LANE_INFO[name])
        kinds = sorted(engine.kinds(name).items(), key=lambda kv: -kv[1])
        rows = []
        for jid, job in jobs:
            model = None
            if job[0] == "generate_now":
                model = job[3] if len(job) > 3 else None
            elif job[0] == "generate":
                model = job[4] if len(job) > 4 else None
            rows.append({"id": jid, "kind": job[0], "label": shown(job),
                         "gen": job[0] in ("generate", "generate_now"), "model": model or ""})
        lanes.append({"lane": name, "title": title, "note": note, "total": total, "jobs": rows,
                      "kinds": [{"kind": k, "name": i18n.t(JOB_NAMES.get(k, k.replace("_", " ").capitalize())), "n": n}
                                for k, n in kinds]})
    now = None
    if engine.current is not None:
        now = {"label": job_label(engine.current), "for": int(time.time() - engine.current_since),
               "stopping": engine.stopping}
    t = settings.local_now()
    return {"now": now, "lanes": lanes, "queued": engine.queue_size(), "paused": engine.paused,
            "checks_open": settings.checks_allowed(t), "gen_open": settings.generation_allowed(t), "human": human_list(), "waits": search_list()}


def search_list():
    """Searches in Bazarr that wait, for the card on Tasks. None: there aren't any."""
    there = [e for e in awaiting.listed("search") if e["why"]]
    if not there:
        return None
    again = [e["again"] for e in awaiting.listed() if e.get("again")]
    return {"n": len(there), "again": len(again), "next": min((a["next"] for a in again), default=None),
            "why": list(dict.fromkeys(i18n.tr(e["why"]) for e in there))[:3]}


def human_list():
    """The human translations that are still to be looked for, for the card on Tasks. None: there aren't any."""
    n = len(awaiting.listed("human"))
    if not n:
        return None
    cap, today = int(settings.get("bazarr_daily_limit") or 20), engine.bazarr_downloads_today()
    return {"n": n, "cap": cap, "today": today, "full": today >= cap, "days": i18n.plural(-(-n // cap), "day"), "dry": bool(settings.get("dry_run"))}


@app.get("/api/backups")
def api_backups():
    return writer.backup_usage()


@app.post("/api/backups/clear")
async def api_backups_clear(request: Request):
    data = await body(request)
    if settings.get("dry_run"):
        return JSONResponse({"error": i18n.t("Dry run is on: the backups stay.")}, 400)
    engine.enqueue("clear_backups", data.get("what") == "videos")       # nobody else may be at the files meanwhile
    return {"ok": True}


@app.get("/api/tasks")
def api_tasks():
    return tasks_state()


@app.post("/api/tasks/{action}")
async def api_tasks_action(request: Request, action: str):
    data = await body(request)
    if action == "stop":
        return {"ok": engine.stop_current()}
    if action == "cancel":
        ids = [int(i) for i in data.get("ids") or [] if str(i).isdigit()]
        lane = data.get("lane") if data.get("lane") in engine.LANES else None
        kind = str(data.get("kind") or "") or None
        if not ids and not lane and not kind and not data.get("all"):
            return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
        n = engine.cancel(ids=ids, lane=lane, kind=kind) + (engine.forget_human() if data.get("all") else 0)
        if n and (len(ids) != 1):
            db.log("info", say("Jobs removed from the queue"), say("Jobs: {x}. Scheduled scans and checks come back by themselves, but what you clicked has to be clicked again.", x=n))
        return {"ok": True, "cancelled": n}
    if action == "human-off":
        return {"ok": True, "deleted": engine.forget_human()}
    if action == "search-off":
        return {"ok": True, "deleted": sum(awaiting.drop(e["app"], e["file_id"], e["lang"], "search") for e in awaiting.listed("search") if e["why"])}
    if action == "next":
        return {"ok": engine.run_next(int(data.get("id") or 0))}
    if action == "first":       # a title, or one season of it
        app_name, item_id, season = app_of(data), data.get("item_id"), data.get("season")
        if not app_name or type(item_id) is not int or not (season is None or type(season) is int):
            return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
        return {"ok": True, "moved": engine.first(app_name, item_id, season)}
    if action == "model":
        model = str(data.get("model") or "")
        if model and model not in asr.MODELS:
            return JSONResponse({"error": i18n.t("Unknown model.")}, 400)
        if not engine.set_model(int(data.get("id") or 0), model):
            return JSONResponse({"error": i18n.t("This job has already started or doesn't generate anything.")}, 400)
        return {"ok": True}
    return JSONResponse({"error": i18n.t("Unknown action.")}, 400)


@app.get("/tasks", response_class=HTMLResponse)
def page_tasks(request: Request):
    return render(request, "tasks.html", t=tasks_state())


def progress():
    """What's being done right now, in words a page can show: {"text", "n", "of", ...} or None."""
    p = engine.progress
    if not p:
        return None
    s = int(time.time() - p["since"])
    spent = f", {s // 60} min {s % 60} s" if s >= 60 else f", {s} s"
    share = f", {min(100, round(100 * p['n'] / p['of']))}%" if p["of"] else ""
    if p["what"] == "clips":
        text = i18n.t("Making clips, {x} of {of}", x=p['n'], of=p['of']) if p["of"] else i18n.t("Making clips")
    elif p["what"] == "bazarr":
        text = i18n.t("Waiting for Bazarr's answer") + share + spent
    elif p["what"] == "translate":
        text = i18n.t("Bazarr is translating") + share + spent
    elif p["what"] == "offers":
        text = i18n.t("Bazarr is asking the subtitle providers") + spent
    elif p["what"] == "listen":
        text = i18n.t("Listening to the whole film, minute {x} of {of}", x=p["n"], of=p["of"]) if p["of"] else i18n.t("Listening to the whole film")
    elif p["what"] == "match":
        text = i18n.t("Lining up the subtitles with what was heard") + spent
    elif p["what"] == "cc":
        text = i18n.t("Looking for CC in the picture now")
    elif p["what"] == "cut":
        text = i18n.t("Cutting CC, {x}%", x=p['n'])
    else:
        text = i18n.t("Checking {upper} subtitles", upper=languages.file_code(p['lang']).upper()) + (i18n.t(", spot {x} of {of}", x=p['n'], of=p['of']) if p["of"] else "")
    return {**p, "text": text}


def waiting_time(item=""):
    """How long until it's done, in words: the whole queue, and for the title on the page also its seasons and files."""
    app_name, _, n = item.partition("/")
    title = (app_name, int(n)) if app_name in ("sonarr", "radarr") and re.fullmatch(r"[0-9]{1,12}", n) else None

    def wanted(told):
        out = {"all": ("all",)}
        if title:
            out.update({f"s{s[3]}": s for s in told if s[:3] == ("season", *title)})
            out.update({f"f{r['file_id']}": ("file", title[0], r["file_id"]) for r in db.q("SELECT file_id FROM files WHERE app=? AND item_id=?", title)})
        return out
    return engine.eta.texts(wanted)


def waiting_plan(item):
    """The same in one place: every title in the queue (Tasks), or the one on the page, with its seasons and episodes."""
    if item == "tasks":
        return engine.eta.plan()
    app_name, _, n = item.partition("/")
    return engine.eta.plan((app_name, int(n))) if app_name in ("sonarr", "radarr") and re.fullmatch(r"[0-9]{1,12}", n) else []


@app.get("/api/status")
def api_status(item: str = ""):
    last = db.q1("SELECT MAX(id) m FROM activity")
    seen = db.q1("SELECT MAX((SELECT COALESCE(MAX(updated_at),0) FROM files), "
                 "(SELECT COALESCE(MAX(updated_at),0) FROM results)) m")
    return {"version": __version__, "busy": engine.current is not None, "current": job_label(engine.current),
            "queued": engine.queue_size(), "paused": engine.paused, "now": now_text(),
            "progress": progress(), "eta": waiting_time(item), "plan": waiting_plan(item), "activity": (last or {}).get("m") or 0, "results": seen["m"], "counts": counts(), "dry_run": settings.get("dry_run")}


@app.post("/api/scan")
async def api_scan(request: Request):
    engine.enqueue("list_library")   # the titles now, without waking the disks; the files in the working hours
    engine.enqueue("full_scan")
    return {"ok": True}


@app.post("/api/pause")
async def api_pause(request: Request):
    data = await body(request)
    engine.paused = bool(data.get("paused"))
    return {"ok": True, "paused": engine.paused}


@app.post("/api/items/{action}")
async def api_items(request: Request, action: str):
    data = await body(request)
    app_name, ids = app_of(data), ids_of(data)
    if not app_name or not ids:
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    known = {r["item_id"] for r in db.q("SELECT item_id FROM items WHERE app=?", (app_name,))}
    ids = [i for i in ids if i in known]
    if not ids:
        return JSONResponse({"error": i18n.t("Sonarr or Radarr doesn't have this title any more. Reload the page.")}, 400)
    if action in ("enable", "disable"):
        with db.together():
            for i in ids:
                db.x("UPDATE items SET enabled=? WHERE app=? AND item_id=?", (1 if action == "enable" else 0, app_name, i))
                if action == "disable":
                    engine.refresh_item(app_name, i)
        if action == "enable":
            for i in ids:
                engine.enqueue("sync_item", app_name, i)
        return {"ok": True}
    if action == "check":  # check every file of these items once, or of one season (unmonitored: report only)
        season, fresh = data.get("season"), data.get("fresh") is True
        if season is not None and (type(season) is not int or len(ids) > 1):
            return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
        for i in ids:
            for r in db.q("SELECT file_id FROM files WHERE app=? AND item_id=?" + (" AND COALESCE(season, 0)=?" if season is not None else ""),
                          (app_name, i, *([season] if season is not None else []))):
                results.change(app_name, r["file_id"], when=("ignored",), status="unchecked")
            # a click on a title runs now; a big selection is a library check and keeps to the working hours
            engine.enqueue("survey_now" if len(ids) <= NOW_MAX else "survey_item", app_name, i, *([season, fresh] if fresh or season is not None else []))
        return {"ok": True, "queued": len(ids)}
    if action == "cc":
        for i in ids:
            engine.enqueue("cc_item_now" if len(ids) <= NOW_MAX else "cc_item", app_name, i, many=True)      # it takes a while
        return {"ok": True, "queued": len(ids)}
    if action == "cut-cc":
        if settings.get("dry_run"):
            return JSONResponse({"error": i18n.t("Dry run is on, so videos stay as they are. You can switch it off in Settings.")}, 400)
        rows = db.q(f"SELECT file_id FROM files WHERE app=? AND cc=1 AND {db.CC_SHOWN} AND item_id IN ({','.join('?' * len(ids))}) ORDER BY item_id, season, episode",
                    (app_name, *ids))
        batch = new_batch(rows)
        for r in rows:
            engine.enqueue("cut_cc", app_name, r["file_id"], batch, many=len(rows) > 1)
        return {"ok": True, "queued": len(rows)}
    if action == "sync":
        for i in ids:
            engine.enqueue("sync_item", app_name, i)
        return {"ok": True}
    if action == "generate" and not features.GENERATE:
        return JSONResponse({"error": OFF}, 400)
    if action in ("fix", "generate", "bazarr"):
        # Fix all: re-time out-of-sync files. Generate all: files missing a subtitle or that can't be fixed
        # (Bazarr first if connected, then Whisper with the chosen model). In dry run a fix goes on the list instead.
        if settings.get("dry_run") and action != "fix":
            return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.")}, 400)
        model = str(data.get("model") or "")
        if model and model not in asr.MODELS:
            return JSONResponse({"error": i18n.t("Unknown model.")}, 400)
        if action == "bazarr" and not bazarr.Bazarr().configured:
            return JSONResponse({"error": i18n.t("First connect Bazarr in Settings.")}, 400)
        if action == "fix" and odd_language(data):
            return JSONResponse({"error": i18n.t("This language isn't checked. Reload the page.")}, 400)
        sts = RESYNC if action == "fix" else NEEDS_NEW
        rows = [r for r in db.q(f"SELECT file_id FROM files WHERE app=? AND item_id IN ({','.join('?' * len(ids))}) ORDER BY item_id, season, episode", (app_name, *ids))
                if any(x["status"] in sts for x in results.rows(app_name, r["file_id"]).values())]      # any language, not only the worst one
        if action == "fix":
            return fix_sure(app_name, [r["file_id"] for r in rows], data.get("lang"))
        for r in rows:
            if action == "bazarr":   # Bazarr's subtitles, each checked by listening; nothing good -> stays red
                look_for(app_name, r["file_id"], None, NEEDS_NEW, many=len(rows) > 1)
            else:                      # Whisper, with the chosen model
                results.change(app_name, r["file_id"], when=NEEDS_NEW, status="gen_queued",
                               detail="Queued for generation" + (f" with the {model} model." if model else "."))
                engine.enqueue("generate_now", app_name, r["file_id"], model or None, False, many=len(rows) > 1)
        for i in ids:
            engine.refresh_item(app_name, i)
        return {"ok": True, "queued": len(rows)}
    return JSONResponse({"error": i18n.t("Unknown action.")}, 400)


# ------------------------------------------------------------------ the sister app (Dubbarr)

@app.get("/api/peer/hello")
def peer_hello():
    return {"app": peer.ME, "version": __version__, "features": ["subs_policy"]}


@app.get("/api/peer/subs_policy")
def peer_subs_policy():
    """For Dubbarr: which subtitle languages to keep when it remuxes. Subarr owns this choice."""
    return {"keep_all": not (features.REMOVE_TRACKS and settings.get("subs_only_mine")), "languages": sorted(engine.keep_langs())}


@app.get("/api/peer/files")
def peer_files(app: str, item_id: int):
    """Subtitle status of every file of a show/movie, for Dubbarr's episode page."""
    if app not in ("sonarr", "radarr"):
        return JSONResponse({"error": "bad app"}, 400)
    out = {}
    for f in db.q("SELECT file_id, status, detail FROM files WHERE app=? AND item_id=?", (app, item_id)):
        label, cls = i18n.status(f["status"])
        out[str(f["file_id"])] = {"status": f["status"], "label": label, "class": cls,
                                  "detail": (f["detail"] or "")[:300]}
    return {"files": out, "url": f"/item/{app}/{item_id}"}


@app.post("/api/peer/lock")
async def peer_lock(request: Request):
    data = await body(request)
    k, owner = str(data.get("key") or ""), str(data.get("owner") or "")
    if not k or not owner:
        return JSONResponse({"error": "key and owner"}, 400)
    if not peer.take(k, owner):
        return JSONResponse({"ok": False, "busy": True}, 409)
    return {"ok": True}


@app.post("/api/peer/unlock")
async def peer_unlock(request: Request):
    data = await body(request)
    peer.release(str(data.get("key") or ""), str(data.get("owner") or ""))
    return {"ok": True}


@app.post("/api/library/confirm-removal")
async def api_confirm_removal(request: Request):
    """Yes, those titles are really gone from Sonarr/Radarr: forget them here too."""
    app_name = app_of(await body(request))
    if not app_name or not settings.get(f"_missing_{app_name}"):
        return JSONResponse({"error": i18n.t("There is nothing to confirm.")}, 400)
    engine.enqueue("confirm_removal", app_name)
    return {"ok": True}


@app.post("/api/library/check")
async def api_library_check(request: Request):
    """Check All: every title in Series or Movies (or the ones given), once. Unmonitored ones: report only."""
    data = await body(request)
    app_name = app_of(data)
    if not app_name:
        return JSONResponse({"error": "bad app"}, 400)
    ids = ids_of(data) or [r["item_id"] for r in db.q("SELECT item_id FROM items WHERE app=?", (app_name,))]
    for i in ids:
        engine.enqueue("survey_item", app_name, i)
    return {"ok": True, "queued": len(ids)}


@app.post("/api/items/{app_name}/{item_id}/anime")
async def api_anime(request: Request, app_name: str, item_id: int):
    data = await request.json()
    mode = str(data.get("mode") or "auto")
    if mode not in ("auto", "on", "off"):
        return JSONResponse({"error": "mode must be auto, on or off"}, 400)
    db.x("UPDATE items SET anime=? WHERE app=? AND item_id=?",
         ({"auto": None, "on": 1, "off": 0}[mode], app_name, item_id))
    return {"ok": True}


@app.post("/api/items/{app_name}/{item_id}/words")
async def api_words(request: Request, app_name: str, item_id: int):
    data = await body(request)
    words = "\n".join(vocab.parse_list(str(data.get("words") or "")))
    db.x("UPDATE items SET words=? WHERE app=? AND item_id=?", (words, app_name, item_id))
    return {"ok": True, "count": len(vocab.parse_list(words))}


def one_file(data):
    """(app, file id, language) from a request, or None if there's no such file."""
    app_name, lang = app_of(data), data.get("lang")
    try:
        fid = int(data.get("file_id"))
    except (TypeError, ValueError):
        return None
    if not app_name or lang not in languages.wanted() or not db.q1("SELECT 1 FROM files WHERE app=? AND file_id=?", (app_name, fid)):
        return None
    return app_name, fid, lang


@app.post("/api/files/set-aside")
async def api_set_aside(request: Request):
    data = await body(request)
    at = one_file(data)
    other = data.get("other")
    if not at or not (other is None or isinstance(other, int)):
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    if settings.get("dry_run"):
        return JSONResponse({"error": i18n.t("Dry run is on, so the files stay in place.")}, 400)
    engine.enqueue("set_aside", *at, other)
    return {"ok": True}


def translating():
    """{"confirm": the question before a translation, "missing": what Bazarr lacks for it}, each only when it's known."""
    kind, ready = bazarr.Bazarr().translator() or ("", True)
    if not kind:
        return {}
    if ready:
        return {"confirm": i18n.t("Translate the English subtitles in Bazarr with {translator}? This is a machine translation, so the text may have mistakes. The current subtitles go to the backup and can be brought back. It may take a few minutes or longer.", translator=bazarr.Bazarr.TRANSLATORS[kind])}
    if kind == "gemini":
        return {"missing": i18n.t("Bazarr has no key for Gemini. It is set to translate with Gemini, which needs an API key. In Bazarr open Settings, Providers, Translation and fill in “Gemini API keys”, or choose another translator there. In versions before 1.6.1 it's in Settings, Subtitles, under “Translating”.")}
    return {"missing": i18n.t("Bazarr has no address of Lingarr. It is set to translate with Lingarr, a program of its own. In Bazarr open Settings, Providers, Translation and fill in “Lingarr endpoint”, or choose another translator there. In versions before 1.6.1 it's in Settings, Subtitles, under “Translating”.")}


@app.get("/api/bazarr/translator")
def api_translator():
    """For the window that asks before a translation. Only reads, so in dry run, too."""
    return translating() if bazarr.Bazarr().configured else {}


@app.post("/api/bazarr/{action}")
async def api_bazarr(request: Request, action: str):
    """For one subtitle: the list of what Bazarr has, one from that list (by its number: what it is stays here), a translation."""
    data = await body(request)
    at = one_file(data)
    if not at:
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    if not bazarr.Bazarr().configured:
        return JSONResponse({"error": i18n.t("First connect Bazarr in Settings.")}, 400)
    if action == "offers":
        if engine.offers_wanted(*at) and at not in engine.offers:
            return {"ok": True}       # it's being asked already
        engine.offers.pop(at, None)
        engine.enqueue("offers", *at)
        return {"ok": True}
    if action not in ("pick", "translate"):
        return JSONResponse({"error": i18n.t("Unknown action.")}, 400)
    if settings.get("dry_run"):
        return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.")}, 400)
    if action == "translate":
        if at[2] == "eng":
            return JSONResponse({"error": i18n.t("Only translating from English into another language is possible.")}, 400)
        if lacks := (await asyncio.to_thread(translating)).get("missing"):
            return JSONResponse({"error": lacks}, 400)
        engine.enqueue("translate", *at)
        return {"ok": True}
    listed, n = engine.offers.get(at) or {"rows": []}, data.get("n")
    if type(n) is not int or not 0 <= n < len(listed["rows"]) or data.get("at") != listed["at"]:
        return JSONResponse({"error": i18n.t("The list of subtitles is out of date. Get it again.")}, 400)
    engine.enqueue("pick", *at, listed["at"], n)
    return {"ok": True}


@app.post("/api/files/{action}")
async def api_files(request: Request, action: str):
    data = await body(request)
    app_name, ids = app_of(data), ids_of(data)
    if not app_name or not ids:
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    if (action in ("generate", "regenerate") and not features.GENERATE) or \
            (action == "cleanup" and not features.REMOVE_TRACKS):
        return JSONResponse({"error": OFF}, 400)
    dry = settings.get("dry_run")
    lang = data.get("lang") if data.get("lang") in languages.wanted() else None    # one language only, or all of them
    model = str(data.get("model") or "")
    if action in ("generate", "bazarr", "replace", "regenerate", "cut-cc") and dry:
        return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.")}, 400)
    if action == "fix" and odd_language(data):
        return JSONResponse({"error": i18n.t("This language isn't checked. Reload the page.")}, 400)
    if action == "fix" and (len(ids) > 1 or data.get("sure") is True):
        return fix_sure(app_name, ids, lang, unmeasured=data.get("unmeasured") is True)
    if action in ("cc-ignore", "cc-heed"):       # only noted down: this very video's captions are left alone
        for fid in ids:
            db.x(f"UPDATE files SET cc_ignored={'cc_sig' if action == 'cc-ignore' else 'NULL'} WHERE app=? AND file_id=? AND cc>0", (app_name, fid))
        return {"ok": True}
    if action == "human":
        if dry or not bazarr.Bazarr().configured:
            return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.") if dry else
                                 i18n.t("First connect Bazarr in Settings.")}, 400)
        jobs = [(fid, code) for fid in ids for code, r in results.rows(app_name, fid).items()
                if lang in (None, code) and (db.jload(r["verdict"], {}) or {}).get("machine") and r["status"] not in results.QUEUED]
        if len(jobs) == 1:        # maybe it waits already, among many
            for kind in engine.HUMAN:
                engine.hurry(kind, app_name, *jobs[0])
        awaiting.add([(app_name, fid, code) for fid, code in jobs], "human")       # as many as the day allows, the rest on the days after
        engine.see_to_awaiting()
        return {"ok": True, "queued": len(jobs)}
    if action == "human-off":
        return {"ok": True, "deleted": engine.forget_human(app_name, ids, lang)}
    if action in ("guard", "guard-off", "guard-restore"):
        return guarding(action, app_name, ids, lang)
    if action in ("ask-again", "ask-again-stop", "search-off"):
        return await asyncio.to_thread(waiting_orders, action, app_name, ids, lang, data)        # Bazarr may take its time
    batch, many, left_out = new_batch(ids), len(ids) > 1, 0
    for fid in ids:
        if action == "check":
            results.change(app_name, fid, lang, ("ignored",), status="unchecked")
            if data.get("changed_only") is not True:
                results.forget(app_name, file_ids=[fid])       # you want it measured, whatever is known
            engine.enqueue("check_now", app_name, fid, many=many)
        elif action == "fix":
            engine.enqueue("fix_now", app_name, fid, lang, batch)
        elif action == "cut-cc":
            engine.enqueue("cut_cc", app_name, fid, batch, many=many)
        elif action == "generate":
            if model and model not in asr.MODELS:
                return JSONResponse({"error": i18n.t("Unknown model.")}, 400)
            results.change(app_name, fid, lang, status="gen_queued",
                           detail="Queued for generation" + (f" with the {model} model." if model else "."))
            engine.enqueue("generate_now", app_name, fid, model or None, False, many=many)
        elif action == "regenerate":
            if model not in asr.MODELS:
                return JSONResponse({"error": i18n.t("Choose a model.")}, 400)
            results.change(app_name, fid, lang, status="gen_queued", detail=f"Queued: regenerating with the {model} model.")
            engine.enqueue("generate_now", app_name, fid, model, True, many=many)
        elif action == "replace":
            f = db.q1("SELECT f.status, f.label, i.title FROM files f JOIN items i ON i.app=f.app AND "
                      "i.item_id=f.item_id WHERE f.app=? AND f.file_id=?", (app_name, fid))
            if f and f["status"] in NEEDS_NEW:
                engine.replace(app_name, fid, f"{f['title']} {f['label'] if app_name == 'sonarr' else ''}".strip(),
                               "you asked for it", manual=True, missing=f["status"] == "missing",
                               model=model if model in asr.MODELS else None)
        elif action == "bazarr":
            if not bazarr.Bazarr().configured:
                return JSONResponse({"error": i18n.t("First connect Bazarr in Settings.")}, 400)
            several = lang is None and len(languages.wanted()) > 1     # then only where there's something to replace
            left_out += not look_for(app_name, fid, lang, NEEDS_NEW if several or many else None, many)
        elif action == "cleanup":
            if dry:
                return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.")}, 400)
            engine.enqueue("tidy_now", app_name, fid, many=many)
        elif action == "ignore":
            for code in results.change(app_name, fid, lang, status="ignored", detail="Left alone by you. Press Check to look at it again."):
                history.unplan(app_name, fid, code)       # a fix worked out in dry run must not come later
        else:
            return JSONResponse({"error": i18n.t("Unknown action.")}, 400)
    for r in db.q(f"SELECT DISTINCT item_id FROM files WHERE app=? AND file_id IN ({','.join('?' * len(ids))})",
                  (app_name, *ids)):
        engine.refresh_item(app_name, r["item_id"])
    return {"ok": True, "queued": len(ids) - left_out}


GUARD = ("in_sync", "fixed", "replaced", "generated")        # states in which subtitles are good


def guarding(action, app_name, ids, lang):
    """Watch over good subtitles, stop that, or bring the good version back. The files themselves are only touched by the jobs."""
    if action == "guard-restore" and settings.get("dry_run"):
        return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.")}, 400)
    if action == "guard-off":
        n = watched.forget(app_name, ids, lang)
        for fid in ids:
            db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (time.time(), app_name, fid))
        return {"ok": True, "deleted": n}
    jobs = []
    for fid in ids:
        mine = {g["lang"]: g for g in watched.rows(app_name, fid)}
        for code, r in results.rows(app_name, fid).items():
            g, src = mine.get(code), db.jload(r["source"], {}) or {}
            if lang not in (None, code) or (action == "guard-restore" and not (g and g["swapped"])):
                continue
            if action == "guard-restore" or (g and g["swapped"] and lang) or (not g and r["status"] in GUARD and (src.get("kind") == "sidecar" or src.get("written"))):
                jobs.append((fid, code))
    for fid, code in jobs:
        engine.enqueue("guard_restore" if action == "guard-restore" else "guard", app_name, fid, code, many=len(jobs) > 1)
    return {"ok": True, "queued": len(jobs)}


def waiting_orders(action, app_name, ids, lang, data):
    """What waits in vain for a subtitle provider: ask again now ("ask-again", also a few times: times, every), stop that, or don't look at all."""
    if action == "ask-again-stop":
        n = awaiting.stop_asking(app_name, set(ids), lang)
    elif action == "search-off":
        n = sum(awaiting.drop(app_name, fid, lang, kind) for fid in ids for kind in ("search", "human"))
    else:
        times, every = data.get("times", 1), data.get("every", awaiting.EVERY[0])
        if type(times) is not int or not 1 <= times <= awaiting.MOST_TIMES or type(every) is not int or every not in awaiting.EVERY:
            return JSONResponse({"error": i18n.t("Choose 1 to {n} times, and one of the intervals.", n=awaiting.MOST_TIMES)}, 400)
        if settings.get("dry_run"):
            return JSONResponse({"error": i18n.t("Dry run is on, so the files stay as they are. You can switch it off in Settings.")}, 400)
        if not bazarr.Bazarr().configured:
            return JSONResponse({"error": i18n.t("First connect Bazarr in Settings.")}, 400)
        chosen = [(e["app"], e["file_id"], e["lang"], e["kind"]) for e in awaiting.listed(app=app_name) if e["file_id"] in set(ids) and lang in (None, e["lang"])]
        n = awaiting.ask_again(chosen, times, every)
        if not n:
            return {"ok": True, "said": i18n.t("None of these waits for a subtitle provider.")}
        back, on = engine.ask_providers()
        engine.see_to_searches()
        engine.see_to_awaiting()
        away = sorted({k + (f" ({x})" if x else "") for e in on for k, x in (e.get("away") or {}).items()})
        said = [i18n.t("Looking again: {n}", n=len(back))] if back or not on else []
        if on:
            said.append(i18n.t("Still resting: {names}. Waiting on: {n}", names=", ".join(away), n=len(on)) if away else i18n.t("Bazarr doesn't answer. Waiting on: {n}", n=len(on)))
        if len(ids) > 1 and (rest := len(set(ids) - {e["file_id"] for e in (*back, *on)})):
            said.append(i18n.t("Left out, because they don't wait: {n}", n=rest))
        return {"ok": True, "said": ". ".join(said)}
    for fid in ids:
        db.x("UPDATE files SET updated_at=? WHERE app=? AND file_id=?", (time.time(), app_name, fid))
    return {"ok": True, "deleted": n} if action == "search-off" else {"ok": True}


def look_for(app_name, fid, lang, when, many=False):
    """You asked for other subtitles from Bazarr. Noted down: when the day's downloads are used up, it's still your click tomorrow."""
    with db.together():         # the scheduler mustn't see the one without the other
        changed = results.change(app_name, fid, lang, when, status="bazarr_queued", detail=ASKING)
        awaiting.add([(app_name, fid, code) for code, r in results.rows(app_name, fid).items() if r["status"] in ("bazarr_queued", "bazarr_wait")], "search")
    if changed:
        engine.enqueue("bazarr_now", app_name, fid, False, many=many)
    return bool(changed)


def fix_sure(app_name, ids, lang=None, unmeasured=False):
    """Many at once: only the corrections that are beyond doubt. The others are counted, for you to look at one by one.
    lang: only that language, the others stay as they are. unmeasured: those nobody has measured yet are measured, too, and
    corrected if there's no doubt then."""
    found = [(fid, r["status"] in UNMEASURED or dense.sure(db.jload(r["verdict"], None))) for fid in ids
             for code, r in results.rows(app_name, fid).items()
             if lang in (None, code) and r["status"] in RESYNC + (UNMEASURED if unmeasured else ())]
    files = list(dict.fromkeys(fid for fid, ok in found if ok))
    batch = new_batch(files)
    for fid in files:
        engine.enqueue("fix_now", app_name, fid, lang, batch, True, many=len(files) > 1)
    return {"ok": True, "queued": len(files), "left": sum(not ok for _, ok in found)}


def certain(app_name):
    """{title: {language: how many files fix_sure() would take there, "all": in any language}}, for a selection in the library."""
    langs, found = languages.wanted(), {}
    if len(langs) < 2:
        return found
    for r in db.q("SELECT f.item_id, f.file_id, r.lang, r.verdict FROM results r JOIN files f ON f.app=r.app AND f.file_id=r.file_id "
                  f"WHERE r.app=? AND r.status IN ({','.join('?' * len(RESYNC))}) AND r.lang IN ({','.join('?' * len(langs))})", (app_name, *RESYNC, *langs)):
        if dense.sure(db.jload(r["verdict"], None)):
            for k in (r["lang"], "all"):
                found.setdefault(r["item_id"], {}).setdefault(k, set()).add(r["file_id"])
    return {i: {k: len(files) for k, files in x.items()} for i, x in found.items()}


def odd_language(data):
    """A request about one language, but not one that's checked: it mustn't turn into one about all of them."""
    return data.get("lang") not in (None, *languages.wanted())


def new_batch(items):
    """What's done with one click can be undone with one click."""
    return secrets.token_hex(6) if len(items) > 1 else None


@app.get("/api/changes/{cid}/back")
def api_change_back(cid: int):
    """For the window that asks: what's there now, and what would come back. From the database only."""
    b = history.back(cid)
    if not b:
        return JSONResponse({"error": i18n.t("This change can't be undone: it already is, or its backup was deleted.")}, 404)
    if b["blocked"]:
        return JSONResponse({"error": i18n.t("This file has a newer change: undo that one first.")}, 409)
    for v in (b["now"], b["then"]):
        v["title"] = i18n.tr(v["title"])
        v["note"], v["when"] = i18n.tr(v["note"]), i18n.when(v.pop("ts")) if v.get("ts") else ""
    return b


@app.post("/api/changes/{cid}/restore")
async def api_restore(request: Request, cid: int):
    data = await body(request)
    engine.enqueue("restore", cid, data.get("force") is True)
    return {"ok": True}


@app.post("/api/changes/{cid}/drop-original")
async def api_drop_original(cid: int):
    """The film without captions is fine: its original may go."""
    if settings.get("dry_run"):
        return JSONResponse({"error": i18n.t("Dry run is on, so the original stays.")}, 400)
    if not db.q1("SELECT 1 FROM changes WHERE id=? AND kind='strip_cc' AND status='active'", (cid,)):
        return JSONResponse({"error": i18n.t("This original is already gone.")}, 400)
    engine.enqueue("drop_original", cid)
    return {"ok": True}


@app.post("/api/batches/{batch}/restore")
async def api_restore_batch(batch: str):
    rows = db.q("SELECT id FROM changes WHERE batch=? AND status='active' ORDER BY id DESC", (batch,))
    undo = new_batch(rows)
    for r in rows:
        engine.enqueue("restore", r["id"], False, undo)
    return {"ok": True, "queued": len(rows)}


@app.post("/api/planned/{action}")
async def api_planned(request: Request, action: str):
    """The fixes worked out in dry run. Each one is measured again before it's written."""
    data = await body(request)
    if action not in ("apply", "drop"):
        return JSONResponse({"error": i18n.t("Unknown action.")}, 400)
    rows = history.planned(None if data.get("all") is True else ids_of(data))
    if not rows:
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    if action == "apply" and settings.get("dry_run"):
        return JSONResponse({"error": i18n.t("Dry run is on. Switch it off in Settings to save fixes.")}, 400)
    batch = new_batch(rows)
    for r in rows:
        if action == "apply" and r["args"]:      # a shift you set by hand
            engine.enqueue("adjust", r["app"], r["file_id"], r["lang"], *db.jload(r["args"]), batch, many=len(rows) > 1)
        elif action == "apply":
            engine.enqueue("fix_now", r["app"], r["file_id"], r["lang"], batch, many=len(rows) > 1)
        else:
            history.unplan(r["app"], r["file_id"], r["lang"])
    return {"ok": True, "queued": len(rows)}


# ------------------------------------------------------------------ judged by you

@app.get("/api/clips/{app_name}/{file_id}")
def api_clips_ready(app_name: str, file_id: int, change: int = 0):
    m = clip_state(app_name, file_id, change=change) if app_name in ("sonarr", "radarr") and file_id >= 0 else None
    return {"ready": bool(m and (not change or m["both"])), "working": engine.clips_wanted(app_name, file_id)}


@app.post("/api/clips")
async def api_clips(request: Request):
    data = await body(request)
    app_name = app_of(data)
    try:
        fid, change = int(data.get("file_id")), int(data.get("change") or 0) or None
    except (TypeError, ValueError):
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    if not app_name or not db.q1("SELECT 1 FROM files WHERE app=? AND file_id=?", (app_name, fid)) or (
            change and not db.q1("SELECT 1 FROM changes WHERE id=? AND app=? AND file_id=?", (change, app_name, fid))):
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    engine.enqueue("clips", app_name, fid, change)
    return {"ok": True}


@app.post("/api/clips/clear")
async def api_clips_clear():
    n, size = clips.clear()
    return {"ok": True, "deleted": n, "bytes": size}


@app.get("/clip/{app_name}/{file_id}/{n}")
def clip(app_name: str, file_id: int, n: int):
    if app_name not in ("sonarr", "radarr") or file_id < 0 or not 0 <= n < clips.COUNT:
        return Response(status_code=404)
    p = clips.path(app_name, file_id, n)
    if not os.path.isfile(p):
        return Response(status_code=404)
    return FileResponse(p, media_type="video/mp4", headers={"Cache-Control": "private, max-age=86400"})


MOST_TOLERATED = 1.5         # seconds: further off than this nobody accepts a whole list at once


@app.post("/api/tolerance/{action}")
async def api_tolerance(request: Request, action: str):
    """Many small differences at once: "accept" those that are at most `limit` seconds off, "back" takes that back."""
    data = await body(request)
    if action == "accept":
        try:
            limit = float(data.get("limit"))
        except (TypeError, ValueError):
            limit = 0
        if not 0 < limit <= MOST_TOLERATED or data.get("tab") not in ("review", "out_of_sync"):
            return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
        done = [r for r in results.tolerable(TABS[data["tab"]][1]) if r["gap"] is not None and r["gap"] <= limit + 1e-6 and results.accept(r["app"], r["file_id"], r["lang"], limit + 1e-6)]
        for r in done:
            history.unplan(r["app"], r["file_id"], r["lang"])
        titles = {(r["app"], r["item_id"]) for r in done}
    elif action == "back":
        done = results.accepted()
        for app_name, fid, _, lang in done:
            results.take_back(app_name, fid, lang)
        titles = {(app_name, item_id) for app_name, _, item_id, _ in done}
    else:
        return JSONResponse({"error": i18n.t("Unknown action.")}, 400)
    for at in titles:
        engine.refresh_item(*at)
    if done:
        db.log("info", say("Small differences accepted") if action == "accept" else say("Accepted differences taken back"),
               say("Subtitles: {n}, at most {x}s off.", n=len(done), x=f"{limit:.2f}") if action == "accept" else say("Subtitles: {n}.", n=len(done)))
    return {"ok": True, "said": i18n.t("Subtitles accepted: {n}", n=len(done)) if action == "accept" else i18n.t("Back on the list: {n}", n=len(done))}


@app.post("/api/rate/{action}")
async def api_rate(request: Request, action: str):
    """Your verdict about one subtitle: it fits ("good"), it fits after a shift ("shift"), or never mind ("forget")."""
    data = await body(request)
    at = one_file(data)
    if not at:
        return JSONResponse({"error": i18n.t("Nothing was chosen.")}, 400)
    app_name, fid, lang = at
    if action == "good":
        r = results.rows(app_name, fid)[lang]
        if r["status"] in (*results.QUEUED, "missing", "na"):
            return JSONResponse({"error": i18n.t("There is nothing to rate.")}, 400)
        results.put(app_name, fid, lang, status="in_sync", detail=results.JUDGED, updated_at=time.time())
        history.unplan(app_name, fid, lang)
        results.order_failed(app_name, fid, lang)          # why others didn't come doesn't matter any more
        engine.enqueue("guard", app_name, fid, lang, True)         # good by your word: watched over from now on
        engine.refresh_item(app_name, db.q1("SELECT item_id FROM files WHERE app=? AND file_id=?", (app_name, fid))["item_id"])
        if "around" in (db.jload(r["verdict"], {}) or {}):         # then the other language must be wrong there: measured again, against this one
            results.forget(app_name, file_ids=[fid])
            engine.enqueue("check_now", app_name, fid)
        elif any(x["status"] in engine.UNSETTLED for x in results.rows(app_name, fid).values()):
            engine.enqueue("compare_judged", app_name, fid)
        return {"ok": True}
    if action == "forget":
        if not results.judged(results.rows(app_name, fid)[lang]):
            return JSONResponse({"error": i18n.t("These subtitles haven't been rated.")}, 400)
        results.put(app_name, fid, lang, status="unchecked", detail="", updated_at=time.time())
        watched.forget(app_name, [fid], lang, rated=True)
        results.forget(app_name, file_ids=[fid])
        engine.enqueue("check_now", app_name, fid)
        return {"ok": True}
    if action != "shift":
        return JSONResponse({"error": i18n.t("Unknown action.")}, 400)
    m = clips.meta(app_name, fid) or {}
    sub = (m.get("subs") or {}).get(lang)
    if not sub:
        return JSONResponse({"error": i18n.t("Make the clips first.")}, 400)
    try:
        a, b = (round(float(data.get(k)), 3) for k in ("start", "end"))
    except (TypeError, ValueError):
        return JSONResponse({"error": i18n.t("Enter the shift in seconds.")}, 400)
    t0, t1 = m["times"][0], m["times"][-1]
    if not (abs(a) <= MAX_SHIFT and abs(b) <= MAX_SHIFT) or abs(b - a) > max(.1, .1 * (t1 - t0)):
        return JSONResponse({"error": i18n.t("The shift can be at most {x} s.", x=MAX_SHIFT)}, 400)
    if not a and not b:
        return JSONResponse({"error": i18n.t("Without a shift there is nothing to save.")}, 400)
    engine.enqueue("adjust", app_name, fid, lang, t0, a, t1, b if t1 > t0 else a, sub["sha"])
    return {"ok": True, "planned": bool(settings.get("dry_run"))}


MAX_SHIFT = clips.AROUND - clips.LENGTH      # the page has lines for that much


@app.post("/api/changes/seen")
async def api_seen(request: Request):
    """You've looked at these fixes and they're fine."""
    ids = ids_of(await body(request))
    for i in ids:
        db.x("UPDATE changes SET seen=1 WHERE id=?", (i,))
    return {"ok": True}


SETTING_TYPES = {
    "sonarr_url": str, "sonarr_api_key": str, "radarr_url": str, "radarr_api_key": str,
    "auth_method": str, "auth_required": str, "local_names": str, "dry_run": bool, "scan_interval_min": int, "path_mappings": str,
    "subtitle_language": str, "second_language": str, "more_languages": list, "clips_auto": bool, "clip_max_mb": int, "clip_max_days": int, "accept_late": float, "accept_early": float, "monitor_new": bool, "auto_fix": bool, "listen_whole": bool, "autopilot": bool, "auto_generate_missing": bool, "auto_generate_bad": bool,
    "assume_untagged_sidecar": bool, "check_forced": bool, "trust_disc_subs": bool, "remove_bad_embedded": bool, "subs_only_mine": bool, "subs_also_keep": str, "clean_codes": bool, "keep_sdh_forced": bool,
    "bazarr_set_profile": bool, "bazarr_profile": str,
    "check_clips": int, "min_clips": int, "clip_seconds": int, "sync_tolerance": float, "skip_edges_sec": int,
    "whisper_device": str, "check_model": str, "speech_engine": str, "generate_model": str, "cpu_threads": int, "quiet_hours": str,
    "check_hours": str, "check_days": list, "ui_language": str, "home_language": str, "time_zone": str,
    "max_line_chars": int, "whisper_idle_minutes": int, "video_backup_days": int,
    "dubbarr_url": str, "dubbarr_api_key": str, "dubbarr_nodub": bool,
    "anime_detect": bool, "anime_auto_generate": bool, "anime_dub_tolerance": float,
    "bazarr_url": str, "bazarr_api_key": str, "bazarr_replace": bool, "bazarr_candidates": int,
    "bazarr_daily_limit": int, "notify_urls": str, "notify_events": list, "weekly_report": bool,
    "plex_url": str, "plex_token": str, "plex_path_mappings": str, "jellyfin_url": str, "jellyfin_api_key": str,
}
LIMITS = {"clip_max_mb": (50, 50000), "clip_max_days": (1, 365), "whisper_idle_minutes": (1, 240), "bazarr_candidates": (1, 10), "bazarr_daily_limit": (1, 1000), "scan_interval_min": (15, 10080), "check_clips": (3, 10), "min_clips": (2, 8), "clip_seconds": (15, 60),
          "skip_edges_sec": (0, 600), "cpu_threads": (0, 64), "max_line_chars": (20, 80), "video_backup_days": (1, 365)}


@app.post("/api/settings")
async def api_settings(request: Request):
    data = await body(request)
    errors, new = [], {}
    before = {k: settings.get(k) for k in SETTING_TYPES}
    if "languages" in data:      # one list on the page, in order of importance
        codes = list(dict.fromkeys(c for c in data["languages"] if isinstance(c, str) and c in languages.LANGS)) if isinstance(data["languages"], list) else []
        if not codes:
            return JSONResponse({"error": i18n.t("Leave at least one language.")}, 400)
        data |= {"subtitle_language": codes[0], "second_language": (codes[1:2] or [""])[0], "more_languages": codes[2:]}
    for k, typ in SETTING_TYPES.items():
        if k not in data or settings.env_value(k) is not None:
            continue
        v = data[k]
        if k in settings.SECRET_KEYS and (v is None or str(v).startswith("•") or str(v) == ""):
            continue  # unchanged secret
        try:
            if typ is bool:
                if not isinstance(v, int):      # "false" would switch it on
                    raise ValueError
                v = bool(v)
            elif typ is int:
                lo, hi = LIMITS.get(k, (0, 10 ** 6))
                v = max(lo, min(hi, int(v)))
            elif typ is float:
                v = max(0.1, min(2.0, float(v)))
            elif typ is list and k == "check_days":
                v = sorted({int(d) for d in v if str(d).isdigit() and 0 <= int(d) <= 6})
                if not v:             # it would mean every day
                    raise ValueError
            elif typ is list and k == "more_languages":
                v = list(dict.fromkeys(c for c in v if c in languages.LANGS))
            elif typ is list:
                v = [e for e in v if e in notify.EVENTS]
            else:
                v = str(v).strip()[:4000]
                if k in ("quiet_hours", "check_hours"):
                    v = v.replace(" ", "").replace("–", "-")
                v.encode()            # half a character can't be shown on the page
                if k == "notify_urls" and (v := settings.unmask_urls(v)) is None:
                    raise ValueError
        except (TypeError, ValueError, OverflowError):
            errors.append(k)
            continue
        if k.endswith("_url") and k != "notify_urls" and v and not re.match(r"^https?://", v):
            errors.append(k)
            continue
        if (k == "auth_method" and v not in ("forms", "basic", "external")) or \
           (k == "auth_required" and v not in ("enabled", "disabled_for_local")) or \
           (k == "check_model" and v not in asr.MODELS) or (k == "speech_engine" and v not in tinyasr.ENGINES) or (k == "generate_model" and v not in asr.GEN_MODELS) or \
           (k == "whisper_device" and v not in ("auto", "cpu", "cuda")) or \
           (k == "subtitle_language" and v not in languages.LANGS) or \
           (k in ("second_language", "home_language") and v and v not in languages.LANGS) or (k == "ui_language" and v not in i18n.UI) or \
           (k == "time_zone" and v and v not in settings.zones()) or \
           (k in ("quiet_hours", "check_hours") and v and not re.match(r"^([01]?\d|2[0-4])-([01]?\d|2[0-4])$", v)):
            errors.append(k)
            continue
        new[k] = v
    if errors == ["check_days"]:
        return JSONResponse({"error": i18n.t("Choose at least one day.")}, 400)
    if errors:
        return JSONResponse({"ok": False, "errors": errors}, 400)
    if why := key_missing(new):
        return JSONResponse({"error": i18n.tr(why)}, 400)
    if no := unproven(request, data, new):
        return no
    save_settings(new, before)
    return {"ok": True}


WHO_GETS_IN = ("auth_method", "auth_required", "local_names")


def unproven(request, data, new):
    """Where no login is asked for on the local network, any device there could open Napisync to the rest of the world. So who gets
    in is decided with the password. None: go on."""
    if request.state.user != "local" or not any(k in new and new[k] != settings.get(k) for k in WHO_GETS_IN):
        return None
    return wrong_password(request, data)


def wrong_password(request, data):
    ip = request.client.host if request.client else ""
    if auth.rate_limited(ip):
        return JSONResponse({"error": i18n.t("Too many attempts. Wait 5 minutes.")}, 429)
    if auth.right_password(str(data.get("current") or "")):
        return None
    if data.get("current"):
        auth.record_failure(ip)
        return JSONResponse({"error": i18n.t("The present password is wrong.")}, 403)
    return JSONResponse({"error": i18n.t("This decides who gets in, so enter the present password under “Change the account” first.")}, 403)


def key_missing(new):
    """A saved key never goes to another server: with a new address comes a new key, without one the key goes too. One from the
    environment can't go, so its address stays. Returns why these settings can't be saved, None when they can."""
    for url, key in settings.KEY_OF.items():
        if url in new and settings.env_value(key) is not None and settings.get(url) and not settings.key_fits(url, new[url]):
            return settings.KEY_FIXED
        if url in new and key not in new and settings.get(key) and settings.env_value(key) is None and not settings.key_fits(url, new[url]):
            if new[url]:
                return settings.KEY_AGAIN
            new[key] = ""
    return None


def save_settings(new, before, also=lambda: None):
    """All of them and the line in History, or nothing. Then what the change calls for."""
    with db.together():
        for k, v in new.items():
            settings.set(k, v)
        if int(settings.get("min_clips")) > int(settings.get("check_clips")):
            settings.set("min_clips", int(settings.get("check_clips")))
        also()
        diff = history.note_settings(before)
    if "time_zone" in diff:
        settings.apply_zone()
    if {"subtitle_language", "second_language", "more_languages"} & set(diff):
        results.languages_changed()
        for i in db.q("SELECT app, item_id FROM items"):
            engine.refresh_item(i["app"], i["item_id"])
    if {"sonarr_url", "sonarr_api_key", "radarr_url", "radarr_api_key"} & set(diff):
        engine.enqueue("list_library")
        engine.enqueue("full_scan")
    elif {"jellyfin_url", "jellyfin_api_key"} & set(diff):
        engine.enqueue("list_library")       # the descriptions come from there


@app.post("/api/settings/changes/{cid}/restore")
async def api_settings_restore(request: Request, cid: int):
    ch = history.setting_change(cid)
    if not ch or ch["status"] != "active" or not ch["before"]:
        return JSONResponse({"error": i18n.t("This change of settings can't be undone.")}, 400)
    newer = [k for k, v in ch["after"].items() if settings.get(k) != v]
    if newer:
        return JSONResponse({"error": i18n.t("These settings were changed again later: {newer}. Undo the newer change first.", newer=', '.join(newer))}, 400)
    before = {k: settings.get(k) for k in SETTING_TYPES}
    new = {k: v for k, v in ch["before"].items() if k in SETTING_TYPES and k not in history.SECRET and settings.env_value(k) is None}
    if key_missing(new):
        return JSONResponse({"error": i18n.t("This change can't be undone here, because the key that went with the old address isn't kept. Enter the address and the key in Settings.")}, 400)
    if no := unproven(request, await body(request), new):
        return no
    save_settings(new, before, lambda: db.x("UPDATE setting_changes SET status='restored' WHERE id=?", (cid,)))
    return {"ok": True}


@app.post("/api/settings/credentials")
async def api_credentials(request: Request):
    data = await body(request)
    user, pw = str(data.get("username") or "").strip(), str(data.get("password") or "")
    if not auth.good_account(user, pw):
        return JSONResponse({"error": i18n.t("Enter a username and a password with at least 8 characters.")}, 400)
    ip = request.client.host if request.client else ""
    if auth.has_user():
        if auth.rate_limited(ip):
            return JSONResponse({"error": i18n.t("Too many attempts. Wait 5 minutes.")}, 429)
        if not auth.right_password(str(data.get("current") or "")):
            auth.record_failure(ip)
            return JSONResponse({"error": i18n.t("The present password is wrong.")}, 400)
    with db.together():
        auth.create_user(user, pw)
        db.log("info", say("Account changed"), say("Other browsers have to log in again."))
    resp = JSONResponse({"ok": True})
    if settings.get("auth_method") == "forms":
        _login_cookie(resp, request, user)
    return resp


def tested(app_name, data):
    """(address, key) for a connection test: typed in, or the saved ones. A saved key only for its own address."""
    url = str(data.get("url") or settings.get(f"{app_name}_url") or "")
    try:
        httpx.URL(url)
    except httpx.InvalidURL:
        raise ValueError(say("This isn't an address: {url}", url=url[:100])) from None
    if url and not re.match(r"^https?://", url):
        raise ValueError(say("The address has to start with http:// or https://"))
    key = str(data.get("api_key") or "")
    if key and not key.startswith("•"):
        if not key.isascii():
            raise ValueError(say("A key can't have such characters. Copy it again."))
        return url, key
    key = settings.get(f"{app_name}_api_key") or ""
    if key and not settings.key_fits(f"{app_name}_url", url):
        raise ValueError(settings.KEY_AGAIN)
    return url, key


@app.post("/api/settings/test/{app_name}")
async def api_test(request: Request, app_name: str):
    if app_name not in ("sonarr", "radarr", "bazarr", "dubbarr", "jellyfin"):
        return JSONResponse({"error": "bad app"}, 400)
    data = await body(request)
    try:
        url, key = tested(app_name, data)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": i18n.tr(str(e))}, 400)
    if app_name == "dubbarr":
        try:
            return {"ok": True, "version": (await asyncio.to_thread(peer.hello, url, key)).get("version", "?")}
        except (RuntimeError, ValueError) as e:
            return JSONResponse({"ok": False, "error": i18n.tr(str(e))}, 400)
    if app_name == "bazarr":
        try:
            st = await asyncio.to_thread(bazarr.Bazarr(url, key).status) or {}
            return {"ok": True, "version": st.get("bazarr_version", "?")}
        except bazarr.BazarrError as e:
            return JSONResponse({"ok": False, "error": i18n.tr(str(e))}, 400)
    if app_name == "jellyfin":
        ok, text = await asyncio.to_thread(plex.test_jellyfin, url, key, str(data["mappings"])[:4000] if data.get("mappings") is not None else None)
        return {"ok": True, "version": text} if ok else JSONResponse({"ok": False, "error": text}, 400)
    try:
        st = await asyncio.to_thread(arr.client(app_name, url, key).status) or {}
        return {"ok": True, "version": st.get("version", "?")}
    except arr.ArrError as e:
        if str(e).endswith("HTTP 401"):
            return JSONResponse({"ok": False, "error": i18n.t("{app} refused the API key. Copy it again from its settings.", app=app_name.title())}, 400)
        return JSONResponse({"ok": False, "error": i18n.tr(str(e))}, 400)


@app.post("/api/settings/test-notify")
async def api_test_notify(request: Request):
    ok = await asyncio.to_thread(notify.send, "digest", say("test message"), say("If you can see this, notifications work."), force=True)
    return {"ok": ok}


@app.post("/api/settings/send-report")
async def api_send_report(request: Request):
    if not (settings.get("notify_urls") or "").strip():
        return JSONResponse({"error": i18n.t("First enter an address to send the report to and save the settings.")}, 400)
    if not await asyncio.to_thread(report.send):
        return JSONResponse({"error": i18n.t("Couldn't send the report. Check the addresses.")}, 400)
    return {"ok": True}


@app.post("/api/settings/webhook-token")
async def api_webhook_token(request: Request):
    return {"ok": True, "token": auth.new_webhook_token()}


@app.post("/api/settings/regenerate-key")
async def api_regen(request: Request):
    if settings.env_value("api_key"):
        return JSONResponse({"error": i18n.t("The API key is set by the SUBARR_API_KEY variable.")}, 400)
    if request.state.user == "local" and (no := wrong_password(request, await body(request))):
        return no
    import secrets as _s
    settings.set("api_key", _s.token_hex(16))
    return {"ok": True, "api_key": settings.get("api_key")}


@app.post("/api/diagnostics")
def api_diagnostics():
    import shutil
    out = []

    def add(name, ok, msg):
        out.append({"name": name, "ok": ok, "msg": msg})

    for tool in ("ffprobe", "ffmpeg"):
        path = shutil.which(tool)
        add(tool, bool(path), path or i18n.t("it isn't in the container"))
    if asr.available():
        add(i18n.t("Graphics card"), True, "NVIDIA (CUDA)" if asr.cuda_ok() else i18n.t("none, the CPU does the work"))
        ok, msg = asr.selftest()
        add("Whisper", ok, msg)
    else:
        add("Whisper", False, i18n.t("it isn't in this image"))
    samples = db.q("SELECT title, path FROM items WHERE path IS NOT NULL ORDER BY RANDOM() LIMIT 50")
    checked = 0
    for it in samples:
        local = settings.map_path(it["path"])
        exists = os.path.isdir(local)
        add(i18n.t("Path ({it})", it=it['title']), exists,
            i18n.t("in Sonarr or Radarr {path}, in Napisync {local}:", path=it["path"], local=local) + " " + (i18n.t("found") if exists else
            i18n.t("NOT THERE. Mount the library under the same path Sonarr uses, or add a path mapping.")))
        if exists:
            add(i18n.t("Access to the library"), os.access(local, os.W_OK),
                i18n.t("reading and writing") if os.access(local, os.W_OK) else i18n.t("read-only: checking works, fixing doesn't"))
        checked += 1
        if checked >= 3:
            break
    if not checked:
        add(i18n.t("Path"), False, i18n.t("the library hasn't been synced yet"))
    return {"checks": out}


@app.post("/api/webhook/{app_name}")
async def webhook(request: Request, app_name: str):
    if app_name not in ("sonarr", "radarr"):
        return JSONResponse({"error": "bad app"}, 400)
    raw = await request.body()
    if len(raw) > 2_000_000:
        return JSONResponse({"error": "too large"}, 413)
    try:
        data = json.loads(raw or b"{}")
    except (ValueError, RecursionError):
        return JSONResponse({"error": "bad json"}, 400)
    if not isinstance(data, dict):
        return JSONResponse({"error": "bad json"}, 400)
    event = data.get("eventType", "")
    if event == "Test":
        db.log("info", say("Webhook: test from {title}", title=app_name.title()), say("The connection works."))
        return {"ok": True}
    obj = data.get("series" if app_name == "sonarr" else "movie") or {}
    try:
        iid = int(obj.get("id"))
        if not 0 < iid < 2 ** 63:
            raise ValueError
    except (AttributeError, TypeError, ValueError, OverflowError):
        return {"ok": True, "ignored": True}
    if event in ("Download", "Upgrade", "SeriesAdd", "MovieAdded", "Rename", "MovieFileDelete", "EpisodeFileDelete"):
        engine.enqueue("hook_item", app_name, iid)
    return {"ok": True}


POSTER_DIR = os.path.join(db.CONFIG_DIR, "cache", "posters")
PLACEHOLDER = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 170 250"><rect width="170" height="250" fill="#1a1d22"/>'
               '<rect x="45" y="150" width="80" height="10" rx="5" fill="#3a414c"/><rect x="60" y="168" width="50" '
               'height="10" rx="5" fill="#3a414c"/></svg>')


_covers = concurrent.futures.ThreadPoolExecutor(6, "covers")     # their own threads: a page full of them never holds up the other pages


async def cover(*what):
    return await asyncio.get_running_loop().run_in_executor(_covers, _cover, *what)


@app.get("/poster/{app_name}/{item_id}")
async def poster(app_name: str, item_id: int):
    return await cover(app_name, item_id, "poster-500.jpg", "poster")


@app.get("/fanart/{app_name}/{item_id}")
async def fanart(app_name: str, item_id: int):
    return await cover(app_name, item_id, "fanart.jpg", "fanart")


_silent = {}       # {app: since when it doesn't answer}


def _cover(app_name, item_id, remote, kind):
    """Covers come through Subarr so the Sonarr/Radarr API key never reaches the browser. Cached 7 days."""
    if app_name not in ("sonarr", "radarr"):
        return Response(PLACEHOLDER, media_type="image/svg+xml")
    path = os.path.join(POSTER_DIR, f"{app_name}-{item_id}-{kind}.jpg")
    if not (os.path.isfile(path) and time.time() - os.path.getmtime(path) < 7 * 86400) and time.time() - _silent.get(app_name, 0) > 60:
        c = arr.client(app_name)
        try:
            r = net.request("GET", f"{c.url}/api/v3/mediacover/{item_id}/{remote}", headers={"X-Api-Key": c.api_key}, timeout=10, limit=15_000_000)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/") and kept.room():
                os.makedirs(POSTER_DIR, exist_ok=True)
                with open(path + ".tmp", "wb") as fh:
                    fh.write(r.content)
                os.replace(path + ".tmp", path)
        except httpx.HTTPError:
            _silent[app_name] = time.time()       # it doesn't answer: a page full of covers mustn't wait for each
        except Exception:  # noqa: BLE001
            pass
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            return Response(fh.read(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
    if kind == "fanart":
        return Response(status_code=404)
    return Response(PLACEHOLDER, media_type="image/svg+xml", headers={"Cache-Control": "private, max-age=600"})


@app.get("/favicon.ico")
def favicon():
    return RedirectResponse("/static/logo.svg")
