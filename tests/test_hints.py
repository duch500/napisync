"""What helps you decide: the same text again, where the offered subtitles come from, which language to rate first, and whose result an entry is about.

Run:  python -m tests.test_hints
"""
import json
import re
from html import unescape

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import notify, results
from app.main import app

EN = T.talk(1500)
PL = [(a, b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(EN)]
OTHER = [(a, b, f"Zupełnie inne tłumaczenie, linia {i * 7}") for i, (a, b, _) in enumerate(EN)]
WRONG = [(a, b, f"Nie ten film {i}") for i, (a, b, _) in enumerate(T.talk(1500, seed=9))]
for k, v in {"second_language": "eng", "dry_run": False, "bazarr_url": "http://bazarr.test", "bazarr_api_key": "key", "bazarr_set_profile": False,
             "bazarr_daily_limit": 1000}.items():
    settings.set(k, v)
T.Speech(EN).install(1500)
engine.WAIT = 30
said = []
notify.send = lambda event, title, body, force=False: said.append(T.shown(title))
n = 0


def film(pl, en=EN, name="F"):
    global n
    n += 1
    movie(n, T.mkv(f"{MEDIA}/h{n}/{name}.mkv", [("eng", 1, "")], seconds=2))
    T.write(f"{MEDIA}/h{n}/{name}.en.srt", en)
    T.write(f"{MEDIA}/h{n}/{name}.pl.srt", pl)
    job("check_now", n)
    return n, f"{MEDIA}/h{n}/{name}.pl.srt"


def job(what, i, *a):
    engine.enqueue(what, "radarr", i, *a)
    T.drain()


def of(i, lang="pol"):
    return results.rows("radarr", i)[lang]


def titles(i):
    return [T.shown(r["title"]) for r in db.q("SELECT title FROM activity WHERE file_id=? ORDER BY id", (i,))]


with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)
    b = FakeBazarr().install()

    def rate(action, i, lang="pol"):
        r = c.post(f"/api/rate/{action}", headers=H, json={"app": "radarr", "file_id": i, "lang": lang})
        T.drain()
        return r

    def page(i):
        return unescape(c.get(f"/item/radarr/{i}").text)

    def offered(i):
        """{release: what the list says about it}"""
        html = unescape(c.get(f"/offers/radarr/{i}/pol").text)
        return {re.search(r"<b>(.*?)</b>", x)[1]: x for x in html.split('<article class="ep">')[1:]}

    def pick(i, offers, brings, choice=0):
        b.offers, path = offers, f"{MEDIA}/h{i}/F.pl.srt"
        b.write = lambda what: T.write(path, brings)
        job("offers", i, "pol")
        job("pick", i, "pol", engine.offers["radarr", i, "pol"]["at"], choice)
        return T.shown(of(i)["detail"])

    # -------------------------------------------------------------- an entry says which language it's about
    i, _ = film(T.shifted(PL, 1.2))
    said.clear()
    job("fix_now", i)
    check(of(i)["status"] == "fixed" and titles(i)[-1].endswith(" (PL)") and said[-1].endswith(" (PL)"), f"a fix: in “What happened” and in the notification -> {titles(i)}, {said}")
    engine.ask_you("eng", "radarr", i, i, "Film", "x")
    check(titles(i)[-1] == "Do oceny: Film (EN)" == said[-1], f"a result to rate -> {titles(i)[-1]}")
    engine.not_done("radarr", i, "x")
    check(titles(i)[-1].endswith("(PL)"), f"an order that came to nothing -> {titles(i)[-1]}")
    settings.set("second_language", "")
    engine.ask_you("pol", "radarr", i, i, "Film", "x")
    check(titles(i)[-1] == "Do oceny: Film", f"with one language there is nothing to tell apart -> {titles(i)[-1]}")
    settings.set("second_language", "eng")

    # -------------------------------------------------------------- your verdict ends the last attempt
    i, _ = film(PL)
    results.order_failed("radarr", i, "pol", "Nic nie przyszło.")
    results.order_failed("radarr", i, "eng", "Po angielsku też nie.")
    check(page(i).count("Ostatnia próba") == 2, "an order that failed is shown")
    rate("good", i)
    check("Nic nie przyszło" not in page(i) and "Po angielsku też nie" in page(i), "rated as good: it's gone, the other language's stays")
    results.order_failed("radarr", i, "pol", "Znowu nic.")
    check("Znowu nic" in page(i), "one that fails later is shown again")

    # -------------------------------------------------------------- the same text as before?
    SAME, TIMES, NEARLY = "To ten sam tekst co poprzednio", "zmieniły się tylko czasy", "To prawie ten sam tekst co poprzednio"
    i, _ = film(T.shifted(PL, 40))
    detail = pick(i, [offer("a")], PL)
    check(SAME in detail and TIMES in detail, f"only the times differ -> {detail}")
    check(SAME in page(i), "the page says so")
    detail = pick(i, [offer("b")], PL)
    check(SAME in detail and "te same czasy" in detail.lower() and TIMES not in detail, f"the very same -> {detail}")
    joined = [(a, b_, t.upper().replace(" ", "\n")) for a, b_, t in T.shifted(PL, .1)]
    check(SAME in (detail := pick(i, [offer("c")], joined)), f"line breaks and capitals don't count -> {detail}")
    signed = T.shifted(PL, .1) + [(1495, 1498, "Napisy pobrane z pewnej strony")]
    check(NEARLY in (detail := pick(i, [offer("d")], signed)), f"with a signature at the end -> {detail}")
    detail = pick(i, [offer("e")], OTHER)
    check(SAME not in detail and NEARLY not in detail and of(i)["status"] == "replaced", f"another translation: nothing is said -> {detail}")
    i, path = film(T.shifted(WRONG, 0))
    b.offers, b.write = [offer("x", 90), offer("y", 80)], lambda what: T.write(path, T.shifted(WRONG, 2) if what.get("subtitle") == "x" else PL)
    results.put("radarr", i, "pol", status="bazarr_queued")
    job("bazarr_now", i, False)
    detail = T.shown(of(i)["detail"])
    check(of(i)["status"] == "replaced" and "ten sam tekst co poprzednio" in detail and SAME not in detail, f"a search says it of the one it refused -> {detail}")

    # -------------------------------------------------------------- the list: tried already, and where they come from
    i, _ = film(PL, name="Film.2020.2160p.WEB-DL.HDR.H265-GRP")
    row = lambda k, release, **kw: {**offer(k, release=release, provider=kw.pop("provider", "opensubtitlescom")), **kw}      # noqa: E731
    b.offers = [row("1", "Film.2020.1080p.WEBRip.x264"), row("2", "Film.2020.2160p.UHD.BluRay.REMUX"), row("3", "Film 2020"), row("4", "Film.2020.Extended.1080p.WEB.h264"),
                row("5", "Film.2020.BDRip", release_info=["Film.2020.BDRip", "Film.2020.AMZN.WEB-DL"]), row("6", "Film.2020.HDTV.x264"),
                row("7", "bez.adresu", url=None, provider="napiprojekt"), row("8", "dwa.razy", url=None), row("9", "dwa.razy.tak", url=None, release_info=["dwa.razy"]),
                row("10", "Po.Id", url="https://y/sub/778899/file"), row("11", "Inne.Id", url="https://y/sub/1778899/file"), row("12", "Nie.Dotarly")]
    b.history = [{"provider": "opensubtitlescom", "subs_id": "778899", "action": 1}, {"provider": None, "subs_id": None, "action": 6}, {"provider": "x", "subs_id": "", "action": 1}]
    for key, what in {"opensubtitlescom:https://x/1": "download", "napiprojekt:['bez.adresu']": "picked", "opensubtitlescom:['dwa.razy']": "picked",
                      "opensubtitlescom:https://x/12": engine.NOT_BROUGHT}.items():
        db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (strftime('%s','now')-7200,'radarr',?,?,?)", (i, key, what))
    db.x("INSERT INTO bazarr_tried (ts, app, file_id, key, what) VALUES (1,'radarr',?,?,'download')", (i + 1000, "opensubtitlescom:https://x/2"))
    calls = len(b.changes())
    job("offers", i, "pol")
    got = offered(i)
    check(len(got) >= 11 and len(b.changes()) == calls, f"the list is only read -> {list(got)}")
    tried = [k for k, x in got.items() if "Napisync już ich próbował" in x]
    check(tried == ["Film.2020.1080p.WEBRip.x264", "bez.adresu"], f"tried for this very film; two that can't be told apart aren't marked, nor what never came -> {tried}")
    check("2 godz. temu" in got["Film.2020.1080p.WEBRip.x264"], "...with the time")
    check([k for k, x in got.items() if "Bazarr już je pobierał" in x] == ["Po.Id"], "Bazarr's own download, by the number in its address")
    same = [k for k, x in got.items() if "To samo źródło co film: WEB" in x]
    check(same == ["Film.2020.1080p.WEBRip.x264", "Film.2020.Extended.1080p.WEB.h264", "Film.2020.BDRip"], f"the same source, whatever the resolution; one release of several is enough -> {same}")
    check("Inne źródło: BluRay" in got["Film.2020.2160p.UHD.BluRay.REMUX"] and "według nazwy pliku: WEB" in unescape(c.get(f"/offers/radarr/{i}/pol").text) and "Inne źródło: TV" in got["Film.2020.HDTV.x264"], "another source")
    check("źródło" not in got["Film 2020"] and "źródło" not in got["Po.Id"], "a name that doesn't tell: nothing is said")
    check([k for k, x in got.items() if "Inna wersja filmu: Extended" in x] == ["Film.2020.Extended.1080p.WEB.h264"], "another cut of the film")
    real = b.request

    def no_history(method, url, **kw):
        if url.endswith("/history"):
            raise T.engine_mod.bazarr.httpx.ConnectError("x")
        return real(method, url, **kw)
    T.engine_mod.bazarr.net.request = no_history
    job("offers", i, "pol")
    T.engine_mod.bazarr.net.request = b.request
    check(len(offered(i)) >= 11, "without Bazarr's history there is still a list")

    # -------------------------------------------------------------- which language to rate first
    i, _ = film(PL)
    HINT = "Najpierw oceń napisy angielskie"

    def both(pl, en, **v):
        for lang, status in (("pol", pl), ("eng", en)):
            r = of(i, lang)
            verdict = {**{k: x for k, x in (db.jload(r["verdict"], {}) or {}).items() if k != "around"}, "kind": "review", **(v if lang == "pol" else {})}
            results.put("radarr", i, lang, status=status, detail="Nie wiadomo.", verdict=json.dumps(verdict))
    rates = lambda lang: unescape(c.get(f"/rate/radarr/{i}/{lang}").text)      # noqa: E731
    both("review", "review")
    check(page(i).count(HINT) == 1 and f'href="/rate/radarr/{i}/eng"' in page(i), "both wait for you: the ones in the film's own language first")
    check(HINT in rates("pol") and "Najpierw oceń" not in rates("eng"), "...also where you rate them")
    both("review", "in_sync")
    check(HINT not in page(i) + rates("pol"), "not when the English ones are known")
    both("in_sync", "review")
    check(HINT not in page(i), "not when the Polish ones are")
    both("review", "review", around=60)
    check(HINT not in page(i), "not when the sound itself says these are off somewhere: a comparison wouldn't change that")
    both("review", "review")
    db.x("UPDATE items SET meta=? WHERE item_id=?", (json.dumps({"original_language": "Polish"}), i))
    check("Najpierw oceń napisy polskie" in page(i), "a Polish film: the Polish ones first")
    db.x("UPDATE items SET meta=? WHERE item_id=?", (json.dumps({"original_language": "Korean"}), i))
    check(HINT in page(i), "a film in a language that isn't checked: English, the usual source of translations")
    said.clear()
    rate("good", i, "eng")
    check(of(i)["status"] == "in_sync" and HINT not in page(i), f"...and rating them does settle the Polish -> {T.shown(of(i)['detail'])}")

T.done()
