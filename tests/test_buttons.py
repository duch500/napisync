"""What a click promises and what it does: cancelling, ignoring, clicking twice, many titles at once, odd settings.

Run:  python -m tests.test_buttons
"""
import json
import os

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from fastapi.testclient import TestClient  # noqa: E402

from app import history, report, results, writer  # noqa: E402
from app.main import app  # noqa: E402

os.environ["SUBARR_SEARCH_ROOTS"] = MEDIA
settings.set("second_language", "eng")
for k, v in {"bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False, "sonarr_url": "", "radarr_url": ""}.items():
    settings.set(k, v)
EN = T.talk(1500)
PL = [(a, b, f"Polska kwestia numer {i}") for i, (a, b, _) in enumerate(EN)]
T.Speech(EN).install(1500)
c = TestClient(app, base_url="http://localhost")
H = T.login(c)


def post(path, **data):
    r = c.post(path, headers=H, json=data)
    return r.status_code, r.json()


def film(n, late=0.0, pl=True):
    d = f"{MEDIA}/{n}"
    movie(n, T.mkv(f"{d}/F.mkv", [("eng", 1, "")], seconds=12))
    T.write(f"{d}/F.en.srt", T.shifted(EN, late))
    if pl:
        T.write(f"{d}/F.pl.srt", PL)
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    return d


def of(n):
    return {code: r["status"] for code, r in results.rows("radarr", n).items()}


def sums(d):
    return {f: writer.sha(open(f"{d}/{f}", "rb").read()) for f in os.listdir(d) if f.endswith(".srt")}


# ------------------------------------------------------------------ ignored means ignored
settings.set("dry_run", True)
d = film(1, 3.0)
check(of(1)["eng"] == "out_of_sync", f"English subtitles 3 s late -> {of(1)}")
post("/api/files/fix", app="radarr", ids=[1], lang="eng")
T.drain()
check(len(history.planned()) == 1, "dry run: the fix goes on the list")
before = sums(d)
post("/api/files/ignore", app="radarr", ids=[1], lang="eng")
check(not history.planned() and of(1)["eng"] == "ignored", "...and leaves it when you say to ignore the file")

# ------------------------------------------------------------------ cancelling brings back what was known
settings.set("dry_run", False)
film(2, 3.0)
was = results.rows("radarr", 2)["eng"]
for how in ("removed from the queue", "stopped"):
    code, r = post("/api/files/bazarr", app="radarr", ids=[2], lang="eng")
    check(of(2)["eng"] == "bazarr_queued", "asked Bazarr for other subtitles")
    if how == "stopped":
        results.before_queued.clear()          # as after a restart: the measurement tells
        engine.undo_queued_status(("bazarr_now", "radarr", 2, False))
        engine.cancel(kind="bazarr_now", lane="urgent")
    else:
        post("/api/tasks/cancel", all=True)
    now = results.rows("radarr", 2)["eng"]
    check(now["status"] == "out_of_sync" and json.loads(was["verdict"])["detail"] in now["detail"] and "Cancelled" in now["detail"],
          f"{how}: out of sync again, with what was measured -> {now['status']}: {T.shown(now['detail'])}")
engine.enqueue("fix_now", "radarr", 2, "eng", None)
T.drain()
check(of(2)["eng"] == "fixed", "...and it can still be fixed")
post("/api/files/bazarr", app="radarr", ids=[2], lang="eng")
post("/api/tasks/cancel", all=True)
check(of(2)["eng"] == "fixed", "a fixed file is a fixed one after cancelling, too")

# ------------------------------------------------------------------ many at once: every language counts, not only the worst
film(3, 3.0, pl=False)
check(of(3) == {"pol": "missing", "eng": "out_of_sync"}, f"no Polish ones, English out of sync -> {of(3)}")
b = FakeBazarr(delay=.1).install()
code, r = post("/api/items/bazarr", app="radarr", ids=[3])
check(r.get("queued") == 1 and of(3) == {"pol": "bazarr_queued", "eng": "out_of_sync"}, f"“Look in Bazarr” for titles: the missing language only -> {r} {of(3)}")
post("/api/tasks/cancel", all=True)
code, r = post("/api/files/bazarr", app="radarr", ids=[3])
check(of(3) == {"pol": "bazarr_queued", "eng": "out_of_sync"}, f"the same button for a season or a title: only what it says, not those that need a fix -> {of(3)}")
post("/api/tasks/cancel", all=True)
b.offers = []
film(4, 3.0)
was = results.rows("radarr", 4)["eng"]
post("/api/files/bazarr", app="radarr", ids=[4], lang="eng")
T.drain()
now = results.rows("radarr", 4)["eng"]
check(now["status"] == "out_of_sync" and json.loads(was["verdict"])["detail"] in now["detail"] and "nothing better" in now["detail"],
      f"Bazarr has nothing better: still out of sync, so it can still be fixed -> {now['status']}: {T.shown(now['detail'])}")
engine.enqueue("fix_now", "radarr", 4, "eng", None)
T.drain()
check(of(4)["eng"] == "fixed", "...and it is")
check("Poszukaj w Bazarrze (1)" in c.get("/item/radarr/3").text or "Szukaj w Bazarrze" in c.get("/item/radarr/3").text, "the page of the title offers it as well")
check(post("/api/items/check", app="radarr", ids=[999])[0] == 400, "a title that is gone: an error, not “added to the queue”")

# ------------------------------------------------------------------ clicked twice
b.offers = [offer("0")]
engine.enqueue("offers", "radarr", 3, "pol")
T.drain()
at = engine.offers["radarr", 3, "pol"]["at"]
for job in (("pick", "radarr", 3, "pol", at, 0), ("translate", "radarr", 3, "pol"), ("human_now", "radarr", 3, "pol")):
    engine.current = job
    check(engine.enqueue(*job) is False and not engine.queue_size(), f"{job[0]}: a second click while it runs doesn't order it again")
engine.current = ("check_now", "radarr", 3)
check(engine.enqueue("check_now", "radarr", 3), "...a check may be asked for again, the file can have changed")
engine.current = None
post("/api/tasks/cancel", all=True)

# ------------------------------------------------------------------ "Monitor" looks at what was only reported before
results.put("radarr", 3, "eng", status="out_of_sync", detail="3 s late. Not monitored, so nothing was changed: press Fix to re-time it.")
results.put("radarr", 3, "pol", status="missing", sig=results.rows("radarr", 3)["eng"]["sig"], detail="x")


class Radarr:
    def files(self, _i):
        return [{"id": 3, "path": f"{MEDIA}/3/F.mkv", "size": 1}]


from app import engine as engine_module  # noqa: E402
real, engine_module.arr.client = engine_module.arr.client, lambda *_a: Radarr()
engine.sync_files("radarr", 3)
check(("check", "radarr", 3) in engine.pending, "a title monitored now is checked, although it was reported on before")
engine_module.arr.client = real
post("/api/tasks/cancel", all=True)

# ------------------------------------------------------------------ settings
for bad in ({"check_days": []}, {"check_hours": "25-30"}, {"check_hours": "10-99"}):
    check(post("/api/settings", **bad)[0] == 400, f"refused: {bad}")
check(post("/api/settings", check_hours="0-24")[0] == 200 and post("/api/settings", check_hours="")[0] == 200, "hours up to 24 are fine")
code, r = post("/api/settings/test/sonarr", url="192.168.1.5:8989", api_key="x")
check(code == 400 and "http://" in r["error"], f"an address without http:// is explained -> {r}")
settings.set("ui_language", "en")
check("Teraz" not in report.text() and "rozjechane" not in report.text() and "- out of sync:" in report.text(), "the weekly report in English is all English")
settings.set("ui_language", "pl")
check("Teraz (PL, EN):" in report.text() and "- rozjechane:" in report.text(), "...and in Polish all Polish")
results.order_failed("radarr", 3, "pol", "why not")
check(r"\\h" not in c.get("/settings").text, "codes in the settings are shown as they look in a file")
# ------------------------------------------------------------------ 0 seconds at the ends means 0, not the usual 120
for n in (0, 45, 120):
    settings.set("skip_edges_sec", n)
    check(T.engine_mod.cfg().skip_edges == n, f"“Skip the start and the end”: {n} -> {T.engine_mod.cfg().skip_edges}")

T.done()
