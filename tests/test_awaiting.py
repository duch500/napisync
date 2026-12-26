"""Orders to Bazarr that can't be carried out today aren't lost: the daily limit, a provider that rests, Bazarr switched off, a restart.
And a fix that doesn't check out leaves the subtitles out of sync, not "can't be fixed".

Run:  python -m tests.test_awaiting
"""
import json
import time

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import awaiting, bazarr, results, sync
from app.engine import Engine, content, media
from app.main import app

EN = T.talk(1500)
MACHINE = [(0.0, 3.0, "# Subtitles translated with gemini-2.5-flash #"), *[(a, b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(EN)]]
HUMAN = [(a + .08, e, f"Ludzki przekład {i}") for i, (a, e, _) in enumerate(EN)]
for k, v in {"second_language": "eng", "dry_run": False, "bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False,
             "check_hours": "", "quiet_hours": ""}.items():
    settings.set(k, v)
T.Speech(EN).install(1500)
b = FakeBazarr(delay=.1).install()

probed, real_probe = [], media.probe
media.probe = lambda path, *a, **k: (probed.append(path), real_probe(path, *a, **k))[1]
n = 0


def film(pl=MACHINE, en=EN, verdict=None, status="in_sync", enabled=1):
    """A film whose Polish is a machine translation, as known from an earlier check."""
    global n
    n += 1
    movie(n, T.mkv(f"{MEDIA}/m{n}/F.mkv", [("eng", 1, "")], seconds=12), enabled=enabled)
    for lang, cues in (("pl", pl), ("en", en)):
        if cues:
            T.write(f"{MEDIA}/m{n}/F.{lang}.srt", cues)
    results.put("radarr", n, "pol", status=status, verdict=json.dumps(verdict or {"kind": "in_sync", "machine": "gemini-2.5-flash"}))
    results.put("radarr", n, "eng", status="in_sync")
    return n


def text(i):
    return open(f"{MEDIA}/m{i}/F.pl.srt", encoding="utf-8").read()


def used(k):
    """So many downloads today, and none before."""
    db.x("DELETE FROM bazarr_tried")
    for i in range(k):
        db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (?,?,?,?,?)", (time.time(), "radarr", 0, f"other:{i}", "download"))


def next_day():
    """Midnight has passed: yesterday's downloads and clicks are yesterday's."""
    db.x("UPDATE bazarr_tried SET ts=ts-86400")
    settings.set(awaiting.KEY, [{**e, "at": e["at"] - 86400, "after": max(0, e["after"] - 86400), "counted": e.get("counted", 0) - 86400} for e in awaiting.listed()])


def waiting(kind="human"):
    return [e["file_id"] for e in awaiting.listed(kind)]


def queued():
    return [(lane, *job) for lane, jobs, _ in engine.snapshot() for _, job in jobs]


def fresh():
    engine.cancel()
    awaiting.clear("human"), awaiting.clear("search")
    b.offers, b.providers, b.down, b.calls = [], [], False, []
    used(0)
    probed.clear()


def brings(what):
    """Bazarr downloads what a person wrote."""
    T.write(f"{MEDIA}/m{(what.get('radarrid') or what.get('radarrId'))}/F.pl.srt", HUMAN)


with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)

    def post(url, **body):
        return c.post(url, headers=H, json=body)

    # -------------------------------------------------------------- the limit is used up
    fresh()
    settings.set("bazarr_daily_limit", 3)
    films = [film() for _ in range(5)]
    was = {i: text(i) for i in films}
    b.offers = [offer("a")]
    b.write = brings
    used(3)
    r = post("/api/files/human", app="radarr", ids=films).json()
    T.drain()
    check(r["queued"] == 5 and waiting() == films, f"the limit is used up: all five wait -> {r}, {waiting()}")
    check(not probed and not [x for x in b.calls if x[0] != "GET"], f"...and no film was touched for it -> {probed}")
    check(all(text(i) == was[i] and results.rows("radarr", i)["pol"]["status"] == "in_sync" and not results.why_failed("radarr", i, "pol") for i in films), "the translations stay, and nothing says that Bazarr has none")
    page = c.get("/tasks").text
    check("Ludzkie tłumaczenia do znalezienia: 5" in page and "Dziś pobrano: 3 z 3." in page and "Reszta ruszy sama jutro" in page and "2 dni" in page, "Tasks says how many wait, why and how long")
    page = c.get(f"/item/radarr/{films[0]}").text
    check("Napisync poszuka ludzkiego tłumaczenia" in page and "Usuń z listy" in page and "Szukaj ludzkiego tłumaczenia" not in page, "so does the film's page, with a way out")
    check(c.get("/api/tasks").json()["human"]["n"] == 5, "...and the API")
    settings.set("second_language", "")
    db.x("UPDATE files SET verdict=? WHERE file_id=?", (json.dumps({"kind": "in_sync", "machine": "x"}), films[0]))
    check("Usuń z listy" in c.get(f"/item/radarr/{films[0]}").text, "one language only: the same")
    settings.set("second_language", "eng")

    # -------------------------------------------------------------- the next day, within the limit
    next_day()
    engine.see_to_awaiting()
    check([q[0] for q in queued()] == ["light"] * 3 and {q[1] for q in queued()} == {"human"}, f"tomorrow: as many as the day allows, in the working hours -> {queued()}")
    engine.see_to_awaiting()
    check(len(queued()) == 3, "asked again a minute later: nothing twice")
    T.drain()
    done = [i for i in films if "Ludzki przekład" in text(i)]
    check(done == films[:3] and waiting() == films[3:], f"three are brought, two wait -> {done}, {waiting()}")
    engine.see_to_awaiting()
    check(not queued(), "no more today")
    next_day()
    engine.see_to_awaiting()
    T.drain()
    check(all("Ludzki przekład" in text(i) for i in films) and not waiting() and c.get("/api/tasks").json()["human"] is None, "the day after: all done, and the list is gone")

    # -------------------------------------------------------------- clicked today: at once, and the limit is met on the way
    fresh()
    settings.set("bazarr_daily_limit", 2)
    films = [film() for _ in range(4)]
    b.offers = [offer("a")]
    post("/api/files/human", app="radarr", ids=films)
    check([q[0] for q in queued()] == ["many"] * 2, f"several at once are a big order: whatever the hour, but after single clicks -> {queued()}")
    T.drain()
    check(sum("Ludzki przekład" in text(i) for i in films) == 2 and waiting() == films[2:], "two today, two stay on the list")
    settings.set("bazarr_daily_limit", 20)
    engine.see_to_awaiting()
    T.drain()
    check(not waiting() and all("Ludzki przekład" in text(i) for i in films), "a higher limit in Settings: they go on the same day")

    # -------------------------------------------------------------- the order
    fresh()
    settings.set("bazarr_daily_limit", 20)
    whole, partly = film(), film(verdict={"kind": "in_sync", "machine": "x", "content": ["half"]})
    real = content.untranslated
    content.untranslated = lambda notes: 40 if notes == ["half"] else 0
    post("/api/files/human", app="radarr", ids=[whole, partly])
    content.untranslated = real
    check([q[3] for q in queued()] == [partly, whole], f"the partly untranslated one goes first -> {queued()}")

    # -------------------------------------------------------------- taken off the list
    fresh()
    films = [film() for _ in range(3)]
    post("/api/files/human", app="radarr", ids=films)
    r = post("/api/files/human-off", app="radarr", ids=films[:1], lang="pol").json()
    check(r["deleted"] == 1 and waiting() == films[1:] and len(queued()) == 2, f"one removed: from the list and the queue -> {waiting()}, {queued()}")
    post("/api/files/human", app="radarr", ids=films[2:], lang="pol")
    check([q[0] for q in queued()] == ["urgent", "many"] and queued()[0][3] == films[2], f"one of them clicked alone goes first -> {queued()}")
    jid = engine.snapshot()[1][1][0][0]
    post("/api/tasks/cancel", ids=[jid])
    check(waiting() == films[2:], "removed on Tasks: it doesn't come back tomorrow")
    settings.set("bazarr_daily_limit", 1)
    post("/api/files/human", app="radarr", ids=films)
    post("/api/tasks/cancel", lane="many" if queued()[0][0] == "many" else "urgent")
    engine.see_to_awaiting()
    check(not waiting() and not queued(), "the whole group removed: the others don't move up")
    post("/api/files/human", app="radarr", ids=films)
    check(post("/api/tasks/human-off").json()["deleted"] == 3 and not waiting() and not queued(), "“Delete all” on the card")
    post("/api/files/human", app="radarr", ids=films)
    post("/api/tasks/cancel", all=True)
    check(not waiting() and not queued(), "“Clear the queue” takes them, too")
    settings.set("bazarr_daily_limit", 20)

    # -------------------------------------------------------------- not needed any more
    films = [film() for _ in range(3)]
    awaiting.add([("radarr", i, "pol") for i in films] + [("radarr", films[0], "deu"), ("radarr", 9999, "pol")], "human")
    results.put("radarr", films[0], "pol", status="ignored")
    results.put("radarr", films[1], "pol", verdict=json.dumps({"kind": "in_sync"}))
    engine.see_to_awaiting()
    check(waiting() == films[2:], f"ignored, replaced, gone, a language not wanted: off the list -> {waiting()}")
    engine.cancel()
    awaiting.add([("radarr", films[2], "pol")], "human")
    settings.set("dry_run", True)
    engine.see_to_awaiting()
    check(not queued() and waiting() == films[2:] and "Dry run jest włączony, więc czekają" in c.get("/tasks").text, "dry run switched on meanwhile: they wait")
    settings.set("dry_run", False)

    # -------------------------------------------------------------- a restart, a failure in the middle
    fresh()
    i = film()
    awaiting.add([("radarr", i, "pol")], "human")
    again = Engine()
    again.see_to_awaiting()
    check(again.queue_size() == 1, "a new process takes the list up")
    real = Engine.ask_bazarr
    Engine.ask_bazarr = lambda *a, **k: 1 / 0
    engine.see_to_awaiting()
    T.drain()
    Engine.ask_bazarr = real
    engine.see_to_awaiting()
    e = awaiting.listed("human")
    check(len(e) == 1 and not queued() and 3000 < e[0]["after"] - time.time() <= 3600, f"it went wrong in the middle: again in an hour, not at once -> {e}")
    settings.set(awaiting.KEY, [{**e[0], "cut": awaiting.TRIES, "after": 0}])
    engine.see_to_awaiting()
    T.drain()
    check(not waiting() and "wiele razy przerywane" in T.shown(results.why_failed("radarr", i, "pol")["why"]), "...but not for ever")

    # -------------------------------------------------------------- stopped by you
    i = film()
    b.offers, real = [offer("s")], bazarr.Bazarr.wait
    bazarr.Bazarr.wait = lambda *a, **k: (_ for _ in ()).throw(T.engine_mod.Cancelled())
    post("/api/files/human", app="radarr", ids=[i])
    T.drain()
    bazarr.Bazarr.wait = real
    b.idle()
    check(not waiting(), "stopped by you: it doesn't come back")

    # -------------------------------------------------------------- a provider that rests
    fresh()
    i = film()
    b.providers = [{"name": "opensubtitlescom", "status": "DownloadLimitExceeded", "retry": "in 6 hours"}, {"name": "napisy24", "status": "Good", "retry": "-"}]
    post("/api/files/human", app="radarr", ids=[i])
    T.drain()
    e = awaiting.listed("human")
    check(len(e) == 1 and e[0]["tries"] == 1 and e[0]["after"] > time.time() and "opensubtitlescom" in T.shown(e[0]["why"]) and "napisy24" not in e[0]["why"],
          f"nothing found while a provider rests isn't an answer -> {e}")
    check("Bazarr nie może teraz pytać części dostawców" in c.get(f"/item/radarr/{i}").text, "...and the page says why")
    engine.see_to_awaiting()
    check(not queued(), "not again today")
    db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (?,?,?,?,?)", (time.time() - 90000, "radarr", 0, "opensubtitlescom:1", "download"))
    for _ in range(9):
        next_day()
        db.x("UPDATE bazarr_tried SET ts=? WHERE key='opensubtitlescom:1'", (time.time() - 90000,))
        engine.see_to_awaiting()
        T.drain()
    check(waiting() == [i] and awaiting.listed("human")[0]["tries"] == 1, "a provider that does bring something: the order waits as long as it takes")
    db.x("DELETE FROM bazarr_tried")
    for _ in range(9):
        next_day()
        engine.see_to_awaiting()
        T.drain()
    check(not waiting() and "Obecne napisy zostają" in T.shown(results.why_failed("radarr", i, "pol")["why"]), "one that never does: after a week that's the answer")
    b.providers = [{"name": "napisy24", "status": "Good", "retry": "-"}]
    i = film()
    post("/api/files/human", app="radarr", ids=[i])
    T.drain()
    check(not waiting() and results.why_failed("radarr", i, "pol"), "all of them asked and nothing found: that's an answer")

    fresh()
    i = film()
    b.offers = [offer("limit", provider="opensubtitlescom")]

    def refuses(_what):
        b.providers, b.offers = [{"name": "opensubtitlescom", "status": "DownloadLimitExceeded", "retry": "x"}], []
        raise RuntimeError("limit")
    b.write = refuses
    post("/api/files/human", app="radarr", ids=[i])
    T.drain()
    check(waiting() == [i] and engine.bazarr_downloads_today() == 1, "a download refused by the provider's own limit: it waits")
    b.providers, b.offers, b.write = [], [offer("limit", provider="opensubtitlescom")], brings
    next_day()
    engine.see_to_awaiting()
    T.drain()
    check("Ludzki przekład" in text(i) and not waiting(), "...and the very same subtitles are taken the next day")

    # -------------------------------------------------------------- Bazarr is off
    fresh()
    i = film()
    b.down = True
    post("/api/files/human", app="radarr", ids=[i])
    T.drain()
    check(waiting() == [i] and not probed and awaiting.listed("human")[0]["tries"] == 0, f"Bazarr is off: it waits an hour, and the film isn't read -> {awaiting.listed('human')}")

    # -------------------------------------------------------------- a search you clicked, of a title that isn't monitored
    fresh()
    settings.set("bazarr_daily_limit", 1)
    i = film(status="missing", pl=None, enabled=0, verdict={"kind": "none"})
    b.write = brings
    used(1)
    post("/api/files/bazarr", app="radarr", ids=[i], lang="pol")
    T.drain()
    r = results.rows("radarr", i)["pol"]
    e = awaiting.listed("search")
    check(r["status"] == "missing" and len(e) == 1 and "limit pobrań (1)" in T.shown(e[0]["why"]) and not probed, f"search: waits, the film isn't touched -> {r['status']}, {e}")
    page = c.get(f"/item/radarr/{i}").text
    check("limit pobrań (1)" in page and "Nie szukaj" in page and "Sprawdź teraz ponownie" not in page, "...the page says so; asking the providers again would be no help")
    engine.see_to_searches()
    check(not queued(), "the limit is used up: not even a job")
    next_day()
    b.offers = [offer("m")]
    engine.see_to_searches()
    check([q[:2] for q in queued()] == [("light", "bazarr")], f"the next day it's taken up -> {queued()}")
    T.drain()
    r = results.rows("radarr", i)["pol"]
    check(r["status"] == "replaced" and not waiting("search"), f"...although the title isn't monitored: you clicked it -> {T.shown(r['detail'])}")
    i = film(status="bazarr_wait", enabled=0)
    next_day()
    engine.see_to_searches()
    T.drain()
    check("nie jest już monitorowany" in T.shown(results.rows("radarr", i)["pol"]["detail"]), "one that nobody clicked still isn't searched")
    i = film(status="bad")
    settings.set("bazarr_daily_limit", 20)
    post("/api/files/bazarr", app="radarr", ids=[i], lang="pol")
    engine.cancel()
    check(not waiting("search") and results.rows("radarr", i)["pol"]["status"] == "bad", "cancelled: back to what it was, and off the list")

    # -------------------------------------------------------------- a fix that doesn't check out
    fresh()
    settings.set("bazarr_daily_limit", 20)
    settings.set("auto_replace_bad", True)
    both = film(pl=[(a + 1, e + 1, f"Polska kwestia {k}") for k, (a, e, _) in enumerate(EN)], en=T.shifted(EN, 1.0), verdict={"kind": "x"}, status="unchecked")
    engine.enqueue("check_now", "radarr", both)
    settings.set("auto_fix", False)
    T.drain()
    before = {code: (r["status"], sync.sure(json.loads(r["verdict"]))) for code, r in results.rows("radarr", both).items()}
    check(before == {"pol": ("out_of_sync", True), "eng": ("out_of_sync", True)}, f"both are 1 s late, beyond doubt -> {before}")
    was, real, calls = text(both), sync.verify, []

    def refused(*a, **k):
        calls.append(1)
        return {"kind": "unclear", "detail": "The re-timed subtitle still doesn't line up."}
    sync.verify = refused
    r = post("/api/files/fix", app="radarr", ids=[both], sure=True).json()
    T.drain()
    sync.verify = real
    got = results.rows("radarr", both)
    said = {code: T.shown(r["detail"]) for code, r in got.items()}
    check(r["queued"] == 1 and all(x["status"] == "out_of_sync" for x in got.values()) and text(both) == was, f"refused: still out of sync, nothing changed -> {said}")
    check("Poprawka się nie sprawdziła" in said["eng"] and "Nic nie zmieniono" in said["eng"] and "Bazar" not in "".join(said.values()), "...it says why, without sending you to Bazarr")
    check(len(calls) == 1 and "Te same czasy" in said["pol"] and "tu też nic nie zmieniono" in said["pol"], f"the Polish with the same times isn't tried on its own -> {len(calls)}, {said['pol']}")
    r = post("/api/files/fix", app="radarr", ids=[both], sure=True).json()
    check(r["queued"] == 0 and r["left"] == 2 and not queued(), f"not again with one click for many -> {r}")
    page = c.get(f"/item/radarr/{both}").text
    check("Napraw pewne" not in page, "the page doesn't offer that, either")
    check("Poszukaj w Bazarrze (" not in page and not [x for x in b.calls if x[0] != "GET"], "nor Bazarr for many")
    post("/api/files/fix", app="radarr", ids=[both], lang="eng")
    T.drain()
    check(results.rows("radarr", both)["eng"]["status"] == "fixed", f"“Fix” at that very file tries again -> {T.shown(results.rows('radarr', both)['eng']['detail'])}")

    # -------------------------------------------------------------- results left by 1.0.0
    old = film(status="bad", verdict={"kind": "offset", "offset": 1.0, "firm": True})
    results.put("radarr", old, "pol", detail="Subtitles are 1.00s late. Re-timing didn't check out (The re-timed subtitle still doesn't line up.) Look for other subtitles in Bazarr.")
    other = film(status="bad")
    results.put("radarr", other, "pol", detail="The subtitles belong to another film.")
    settings.set("_refusals_reviewed", None)
    check(results.another_chance() == 1 and results.another_chance() == 0, "once")
    r = results.rows("radarr", old)["pol"]
    check(r["status"] == "out_of_sync" and "Bazar" not in T.shown(r["detail"]) and "Poprawka" not in T.shown(r["detail"]) and results.rows("radarr", other)["pol"]["status"] == "bad",
          f"a fix refused by 1.0.0 may be tried again -> {T.shown(r['detail'])}")

T.done()
