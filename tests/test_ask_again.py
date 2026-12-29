"""A provider that rests for a few minutes: the order waits for the next day, unless you want Bazarr asked again sooner. Meanwhile the page shows
the subtitles as they are, and they can be fixed.

Run:  python -m tests.test_ask_again
"""
import json
import time
from html import unescape

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import awaiting, bazarr, results
from app.main import app

EN = T.talk(1500)
PL = [(a, b, f"Polska kwestia numer {i}") for i, (a, b, _) in enumerate(EN)]
GOOD = [(a + .05, b, f"Dobra kwestia {i}") for i, (a, b, _) in enumerate(EN)]
OTHER = [(a, b, f"Inny film {i}") for i, (a, b, _) in enumerate(T.talk(1500, 77))]
for k, v in {"second_language": "eng", "dry_run": False, "bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False}.items():
    settings.set(k, v)
T.Speech(EN).install(1500)
b = FakeBazarr(delay=.05).install()
RESTS = [{"name": "napiprojekt", "status": "HTTPError", "retry": "in 4 minutes"}, {"name": "napisy24", "status": "Good", "retry": "-"}]
BACK = [{"name": "napiprojekt", "status": "Good", "retry": "-"}, {"name": "napisy24", "status": "Good", "retry": "-"}]
n = 0


def film(pl):
    global n
    n += 1
    movie(n, T.mkv(f"{MEDIA}/a{n}/F.mkv", [("eng", 1, "")], seconds=2))
    T.write(f"{MEDIA}/a{n}/F.en.srt", EN)
    if pl:
        T.write(f"{MEDIA}/a{n}/F.pl.srt", pl)
    engine.enqueue("check_now", "radarr", n)
    T.drain()
    return n


def of(i):
    return results.rows("radarr", i)["pol"]


def order(i):
    return next(iter(awaiting.listed("search", "radarr", i)), None)


def later(minutes, midnight=False):
    """So much time passes. midnight: also for the day's end, which may be near when the tests run in the evening."""
    s = minutes * 60
    out = []
    for e in awaiting.listed():
        e = {**e, "after": max(0, e["after"] - s) if midnight else e["after"]}
        if e.get("again"):
            e["again"] = {**e["again"], "next": e["again"]["next"] - s}
        out.append(e)
    settings.set(awaiting.KEY, out)


def tick():
    """What the scheduler does every minute, and the work that comes of it."""
    engine.ask_providers()
    engine.see_to_searches()
    engine.see_to_awaiting()
    lanes = [lane for lane, jobs, _ in engine.snapshot() for _ in jobs]
    T.drain()
    return lanes


def asked():
    """(how often Bazarr was asked about its providers, how often it searched) since the last time"""
    said = [(m, p) for m, p, _ in b.calls]
    b.calls.clear()
    return said.count(("GET", "providers")), said.count(("GET", "providers/movies"))


def brings(what):
    T.write(f"{MEDIA}/a{what.get('radarrid') or what.get('radarrId')}/F.pl.srt", GOOD)


b.write = brings
with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)

    def post(action, *ids, **more):
        return c.post(f"/api/files/{action}", headers=H, json={"app": "radarr", "ids": list(ids), **more})

    def page(i):
        return unescape(c.get(f"/item/radarr/{i}").text)

    # -------------------------------------------------------------- it waits as before, but the page stays useful
    late, none = film(T.shifted(PL, 2.0)), film(None)
    check(of(late)["status"] == "out_of_sync" and of(none)["status"] == "missing", f"late ones, and none at all -> {of(late)['status']}, {of(none)['status']}")
    known, b.providers = of(late)["detail"], RESTS
    for i in (late, none):
        post("bazarr", i, lang="pol")
        check(of(i)["status"] == "bazarr_queued", "while it's looked for, the page says so")
        T.drain()
    check(of(late)["status"] == "out_of_sync" and of(late)["detail"] == known and of(none)["status"] == "missing", f"a provider rests: the state is what it was -> {of(late)['status']}: {T.shown(of(late)['detail'])}")
    e = order(late)
    check(e and e["after"] > time.time() + 60 and e["away"] == {"napiprojekt": "in 4 minutes"} and not e.get("again"), f"the order waits for tomorrow -> {e}")
    p = page(late)
    check(all(x in p for x in ("Napraw", "napiprojekt", "in 4 minutes", "Sprawdź teraz ponownie", "Ponawiaj", "Nie szukaj")), "the page: who rests, “Fix”, and what you can do")
    check("Szukania w Bazarrze, które czekają: 2" in unescape(c.get("/tasks").text), "Tasks counts them")
    asked()
    check(tick() == [] and asked() == (0, 0), "nothing is asked again by itself")

    # -------------------------------------------------------------- once more, now
    r = post("ask-again", late, lang="pol").json()
    check("napiprojekt (in 4 minutes)" in r["said"] and asked() == (1, 0) and engine.queue_size() == 0, f"still resting: one short question, no search -> {r}")
    check(order(late)["after"] > time.time() and not order(late).get("again"), "...and it waits for tomorrow, as before")
    b.providers, b.offers = BACK, [offer("good", provider="napiprojekt")]
    settings.set("check_hours", f"{(settings.local_now().hour + 2) % 24}-{(settings.local_now().hour + 3) % 24}")
    r = post("ask-again", late, lang="pol").json()
    check("Szuka ponownie: 1" in r["said"] and [x[0] for x in engine.snapshot() if x[2]] == ["urgent"], f"it's back: the search starts, also outside the working hours -> {r}")
    T.drain()
    check(of(late)["status"] == "replaced" and not order(late), f"...and brings good ones -> {of(late)['status']}")

    # -------------------------------------------------------------- several times, for several files
    b.providers, b.offers = RESTS, []
    more = [film(None) for _ in range(3)]
    fine = film(PL)
    post("bazarr", *more, fine)
    T.drain()
    check(all(order(i) for i in more) and not order(fine) and of(fine)["status"] == "in_sync", "several at once: only those that have none")
    asked()
    r = post("ask-again", *more, fine, times=3, every=20).json()
    check(asked() == (1, 0) and "Czeka dalej: 3" in r["said"] and "Pominięte, bo nie czekają: 1" in r["said"], f"four files, one question to Bazarr -> {r}")
    check([order(i)["again"]["left"] for i in more] == [2, 2, 2] and "Próby: 1 z 3" in page(more[0]) and "Przestań ponawiać" in page(more[0]), "the page says how often it was asked")
    check("Ponawiane na Twoje życzenie: 3" in unescape(c.get("/tasks").text), "...and Tasks")
    later(10)
    tick()
    check(asked() == (0, 0), "after 10 minutes: not yet")
    later(11)
    tick()
    check(asked() == (1, 0) and order(more[0])["again"]["left"] == 1, "after 20: once for all of them")
    post("ask-again-stop", more[0])
    check(not order(more[0]).get("again") and order(more[0]) and order(more[1]).get("again"), "stopped for one: it waits for tomorrow, the others are asked about")
    engine.enqueue("fix_now", "radarr", late)
    engine.cancel()
    b.providers, b.offers = BACK, [offer("good", provider="napiprojekt")]
    later(21)
    lanes = tick()
    check(asked()[0] >= 1 and set(lanes) <= {"urgent", "many"} and len(lanes) == 2, f"the provider is back: a search for the two, whatever the hour -> {lanes}")
    check([of(i)["status"] for i in more] == ["missing", "replaced", "replaced"], f"-> {[of(i)['status'] for i in more]}")

    # -------------------------------------------------------------- the last time, and past midnight
    b.providers, b.offers = RESTS, []
    awaiting.clear("search")
    db.x("DELETE FROM bazarr_tried")        # a provider that never brought anything: only so many days
    i = film(None)
    post("bazarr", i, lang="pol")
    T.drain()
    post("ask-again", i, times=2, every=5)
    later(6)
    tick()
    asked()
    later(6)
    check(tick() == [] and asked() == (0, 0) and order(i) and not order(i).get("again"), "asked twice, as you wanted: then it waits for tomorrow")
    post("ask-again", i, times=15, every=120)
    later(25 * 60, midnight=True)
    lanes = tick()
    check(lanes == ["urgent"] and order(i)["again"]["left"] == 14 and order(i)["after"] > time.time(), f"past midnight: it goes on, outside the working hours, too -> {lanes}, {order(i)}")
    check(order(i)["tries"] == 1, "asking many times a day counts as one day")
    b.down = True
    later(121)
    engine.ask_providers()
    check(order(i)["again"]["left"] == 13 and order(i)["away"], "Bazarr itself doesn't answer: that was one of the times, too")
    b.down = False
    post("search-off", i)
    check(not awaiting.listed(app="radarr", file_id=i) and of(i)["status"] == "missing", "“Don't look any more”")
    settings.set("check_hours", "")

    # -------------------------------------------------------------- fixed meanwhile: Bazarr mustn't bring others
    i = film(T.shifted(PL, 2.0))
    post("bazarr", i, lang="pol")
    T.drain()
    post("ask-again", i, times=5, every=5)
    post("fix", i, lang="pol")
    T.drain()
    check(of(i)["status"] == "fixed" and not order(i), f"“Fix” while it waits: fixed, and nothing is looked for any more -> {of(i)['status']}, {order(i)}")
    b.providers, b.offers = BACK, [offer("good", provider="napiprojekt")]
    later(2000)
    check(tick() == [] and "Polska kwestia" in open(f"{MEDIA}/a{i}/F.pl.srt", encoding="utf-8").read(), "...later neither")

    # -------------------------------------------------------------- an error in the middle isn't tried again every minute
    b.providers, b.offers = RESTS, []
    i = film(OTHER)
    was = of(i)["status"]
    post("bazarr", i, lang="pol")
    T.drain()
    real, type(engine).ask_bazarr = type(engine).ask_bazarr, lambda *a, **k: 1 / 0
    b.providers = BACK
    post("ask-again", i)
    T.drain()
    check(of(i)["status"] == was and tick() == [] and order(i)["after"] > time.time() + 3000, f"an error: the state is back, the next try in an hour -> {of(i)['status']}, {order(i)}")
    type(engine).ask_bazarr = real

    # -------------------------------------------------------------- from before 1.1.1
    i = film(T.shifted(PL, 2.0))
    awaiting.add([("radarr", i, "pol")], "search")
    awaiting.put_off("radarr", i, "pol", "search", "x", awaiting.tomorrow(), False)
    results.put("radarr", i, "pol", status="bazarr_wait", detail="x")
    engine.see_to_searches()
    check(of(i)["status"] == "out_of_sync" and order(i), f"one that said only “Waiting for Bazarr” shows its state again -> {of(i)['status']}")

    # -------------------------------------------------------------- others for subtitles that were ignored, or good
    b.providers, b.offers = RESTS, []
    awaiting.clear("search")
    for state in ("ignored", "in_sync"):
        i = film(PL)
        results.put("radarr", i, "pol", status=state)
        post("bazarr", i, lang="pol")
        T.drain()
        tick()
        check(of(i)["status"] == state and order(i), f"{state} when you asked: the state is back, and your order isn't lost -> {of(i)['status']}, {bool(order(i))}")
    results.put("radarr", i, "pol", status="fixed")
    engine.see_to_searches()
    check(not order(i), "corrected since then: nothing is looked for any more")

    # -------------------------------------------------------------- nonsense and dry run
    for bad in ({"times": 0}, {"times": 16}, {"times": "3"}, {"times": True}, {"every": 1}, {"every": 7}, {"every": None}, {"times": 1.5}):
        check(post("ask-again", i, **bad).status_code == 400, f"refused: {bad}")
    check("said" in post("ask-again", 99999).json(), "a file that isn't there: nothing waits")
    settings.set("dry_run", True)
    check(post("ask-again", i).status_code == 400, "dry run: refused")
    settings.set("dry_run", False)
    b.providers = [{"name": "<img src=x onerror=alert(1)>", "status": "Error", "retry": "<b>soon</b>"}]
    awaiting.drop("radarr", i, "pol", "search")
    post("bazarr", i, lang="pol")
    T.drain()
    check("<img src=x" not in c.get(f"/item/radarr/{i}").text and "<b>soon" not in c.get(f"/item/radarr/{i}").text, "what Bazarr says is shown as text only")
    check(bazarr.Bazarr().resting() == bazarr.Bazarr().away() and json.dumps(order(i)), "a search and the question see the same providers")
T.done()
