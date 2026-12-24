"""The pages (stage 5): Polish everywhere, nothing useful lost, themes, judging, before and after, logs.

Run:  python -m tests.test_pages
"""
import json
import re
import time
from html import unescape

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings

from fastapi.testclient import TestClient

from app import features, history, i18n, languages, main, results

SAID = T.talk(600)
SPEECH = T.Speech(SAID).install(600)
settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
settings.set("dry_run", False)
NASTY = "<script>alert(1)</script></script>"

# ------------------------------------------------------------------ the engine's sentences in Polish
SENTENCES = """In sync: within 0.15s at all 5 spots. (subtitle next to the video)
In sync: within 0.10s at all 5 spots. Zgadza się z napisami: English. (embedded subtitle)
Dźwięk nie wystarczył, więc porównano z napisami: English. In sync: within 0.56s at all 8 spots.
In sync at most spots (+0.10s), but -0.90s at one of them.
Subtitles are 1.20s late all the way through. Re-time it with the Fix button.
Subtitles are 1.20s early all the way through. Dry run: would re-time it.
Subtitles drift from +0.40s to +2.10s (looks like a 24 → 23.976 framerate mismatch). Re-timed and confirmed: Confirmed at 4 new spots.
Subtitles drift from +0.40s to -2.10s (+5.1s per hour, no known framerate mismatch). Re-timing didn't check out (The re-timed subtitle still doesn't line up.)
Subtitles were timed for a different cut: 2 parts (+0.1s, -4.0s). Not monitored, so nothing was changed: press Fix to re-time it.
The gaps don't follow a pattern that can be fixed by shifting or stretching. Wybierz inne napisy w Bazarrze.
The gap changes slowly, from -0.50s to +0.60s, but no framerate mix-up does that.
At 3 spots people are talking but none of it matches the subtitle. It's probably for another episode, another cut, or another language. Dry run: would replace it.
The 3 usable spots are all in one part of the film. They say nothing about the rest, so nothing was changed.
Only 2 usable spot(s) out of 10 tried (6 had no clear dialogue). Not enough to judge, so nothing was changed. Porównanie z napisami (English) też nie dało odpowiedzi.
This subtitle has too few dialogue lines to check.
The two subtitles line up at only 1 of 9 spots: one of them may be for another film or cut.
The audio track has no language tag and turned out to be in another language, so it may be a voice-over. Nothing to compare the subtitle with for certain.
In sync: within 0.40s at all 5 spots. (Anime: timing checked against the English audio, a dub, so within 0.75s counts as in sync.) (subtitle next to the video)
In sync: within 0.40s at all 5 spots. (Anime: timing checked against the Japanese audio.)
No Polish subtitle.
Couldn't read the file with ffprobe.
The file has no audio track.
Napisync can't see the file. Sonarr/Radarr say /tv/a.mkv, which is /data/a.mkv in Napisync. Napisync tries to find the right folder by itself on each library sync; if it can't, mount your media at the same path Sonarr/Radarr use, or add a path mapping in Settings (e.g. /tv=/media/tv).
Picture subtitles from the disc (Blu-ray (PGS)). These come with the video and are almost always in sync, so they count as good. The quick timing check couldn't confirm it (not enough clear dialogue).
Picture subtitles (DVD (VobSub)) are out of sync: Subtitles are 1.20s late all the way through. They're images, so Napisync can't re-time them. Wybierz inne napisy w Bazarrze.
Left alone by you. Press Check to look at it again.
Restored the original. Napisync leaves this file alone until you press Check.
Asking Bazarr for a better subtitle.
Bazarr's daily limit (20 downloads) is used up. Napisync tries again tomorrow.
Bazarr had nothing better (tried 3). Tried: opensubtitles (score 90%) wasn't in sync (mismatch); blacklisted the podnapisi subtitle. Wybierz inne napisy w Bazarrze.
Replaced via Bazarr. opensubtitles (score 90%): In sync: within 0.10s at all 5 spots. (Before that: Bazarr's own pick wasn't in sync (offset).)
Cancelled by you on the Tasks page.
Needs review: Ted
Re-timed Loki S01E02
Couldn't re-time Loki S01E02
Restored original subtitle
Stopped by you
Internal error
Sonarr/Radarr error
Bazarr unreachable: ConnectError
Sonarr GET /api/v3/series returned HTTP 500
only 12% talking (music, silence or effects)
the audio is in another language (de)
14 words spoken, 3 subtitle lines here, none match
speech/subtitle pattern fit 87%
no clear fit between speech and subtitles
43 of 61 line starts together
line starts don't fall together
only 1 line(s) matched
Whisper heard no speech""".splitlines()
WORDS = re.compile(r"\b(the|and|with|was|were|is|are|this|that|not|no|of|for|from|in|at|on|by|you|your|to|subtitles?|check(ed|ing)?|spots?|late|early|"
                   r"line|lines|file|files|settings|search|save|cancel|restore|english|polish|japanese|never|ago|queued?|connected|monitored|error)\b", re.I)
left = {s: i18n.tr(s) for s in SENTENCES if any(m[0].lower() not in ("to", "no", "on", "by") for m in WORDS.finditer(i18n.tr(s)))}
check(not left, f"every sentence of the engine has a Polish one -> {left}")
check(i18n.tr(SENTENCES[0]) == "Najwyżej 0,15 s różnicy w 5 miejscach.", f"...with Polish numbers -> {i18n.tr(SENTENCES[0])}")
check(i18n.tr("Ted S01E02 1.5s") == "Ted S01E02 1,5 s" and i18n.tr("Zupełnie coś innego...") == "Zupełnie coś innego...", "anything unknown stays as it is")
started = time.thread_time()        # its own work, not the wait for a processor busy with the other tests
i18n.tr("(" * 3000 + "napisami: A" * 2000 + "Bazarr had nothing better (" * 500)
check(time.thread_time() - started < 3, f"a strange text doesn't hold a page up -> {time.thread_time() - started:.2f} s")
check([i18n.plural(n, "file") for n in (1, 2, 5, 12, 22)] == ["1 plik", "2 pliki", "5 plików", "12 plików", "22 pliki"], "plurals")


def film(n, files, title=None):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=2))
    if title:
        db.x("UPDATE items SET title=?, sort_title=? WHERE item_id=?", (title, title, n))
    for end, cues in files.items():
        T.write(f"{MEDIA}/{n}/F.{end}.srt", cues)
    engine.enqueue("check_now", "radarr", n)
    T.drain()


def visible(html):
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    html = re.sub(r"</?(span|b|em|i|small)\b[^>]*>", "", html)
    html = re.sub(r'<table class="mini beforeafter".*?</table>', "", html, flags=re.S)      # the lines of the subtitles themselves
    attrs = " | ".join(re.findall(r'(?:title|aria-label|placeholder|data-confirm|data-ok|data-done)="([^"]*)"', html))
    return unescape(re.sub(r"<[^>]+>", " | ", html) + " | " + attrs)


# names of other programs' buttons and of things that have no other name
OTHERS = ("Settings → Connect → Webhook", "On File Import", "On File Upgrade", "Settings → General → Security", "Show Advanced", "Headers",
          "docker logs", "Dry run", "Live", "English", "Harry Potter and the", NASTY)

film(1, {"pl": SAID, "en": SAID}, "Aaa")
film(2, {"pl": T.shifted(SAID, 1.2), "en": SAID}, "Bbb")
film(3, {"en": SAID}, "Ccc " + NASTY)
film(4, {"pl": T.shifted(SAID, 5), "polski": SAID, "en": SAID})
bad = [(a, b, t if i != 5 else NASTY) for i, (a, b, t) in enumerate(T.talk(600, seed=9))]
film(5, {"pl": bad, "en": SAID})
results.put("radarr", 5, "pol", status="review", detail="This subtitle has too few dialogue lines to check.")

with TestClient(main.app, base_url="http://localhost") as c:
    H = T.login(c)

    def get(url):
        r = c.get(url)
        check(r.status_code == 200, f"{url} opens")
        return r.text

    page = get("/settings")
    check('data-sec="about"' in page and "Jetring1992" in page and "GPL-3.0" in page and "duch500" in page, "who made it, from what, and the licence")
    check("Jetring1992" not in get("/movies") and "duch500" in get("/movies"), "...and in the corner only the author")

    # -------------------------------------------------------------- only what this film needs
    check('data-key="anime"' not in get("/item/radarr/1"), "no Anime section for an ordinary film")
    for meta, why in (({"genres": ["Animation"]}, "a cartoon"), ({"original_language": "Japanese"}, "a Japanese film")):
        db.x("UPDATE items SET meta=? WHERE item_id=1", (json.dumps(meta),))
        check('data-key="anime"' in get("/item/radarr/1"), f"...but there is for {why}")
    db.x("UPDATE items SET meta='{}', anime=0 WHERE item_id=1")
    check('data-key="anime"' in get("/item/radarr/1"), "...and where it was set by hand")
    db.x("UPDATE items SET anime=NULL WHERE item_id=1")
    kept = results.rows("radarr", 1)["pol"]["verdict"]
    spot = {"t": 60, "offset": .1, "note": ""}
    results.put("radarr", 1, "pol", verdict=json.dumps({"kind": "in_sync", "mode": "timing", "windows": [
        {**spot, "status": "ok"}, {**spot, "status": "nomatch"}, *[{**spot, "status": "unclear"}] * 7]}))
    html = get("/item/radarr/1")
    folded = html.split("Pominięte miejsca: 7")
    check(len(folded) == 2 and "nie pasuje" in folded[0] and ">pominięte<" not in folded[0] and folded[1].count(">pominięte<") == 7,
          "spots that were skipped are folded away, the others stay in sight")
    results.put("radarr", 1, "pol", verdict=kept)

    # -------------------------------------------------------------- fixes: seen or not
    c.post("/api/files/fix", headers=H, json={"app": "radarr", "ids": [2], "lang": "pol"})
    T.drain()
    ch = db.q1("SELECT * FROM changes ORDER BY id DESC")
    check(ch["kind"] == "retime" and [u["id"] for u in history.unseen()] == [ch["id"]], "a new fix waits to be looked at")
    page = get("/movies?state=unseen")
    check(page.count('class="pc"') == 1 and "Naprawione, obejrzyj" in page, "...and the library can show such titles")

    page = get("/movies")
    check(page.count("<b>Aaa</b>") == 1 and page.count("Aaa") == 2, "a title is under its cover, not on it (and once for screen readers' checkbox)")
    check(re.search(r"<h1>Filmy</h1><span class=\"mut\">\d+ tytuł", page), "the number of titles is next to the heading")
    page = get("/tasks")
    check(page.count("Wstrzymaj pracę w tle") == 2 and ">Wstrzymaj<" not in page, "the button says what it pauses")

    # -------------------------------------------------------------- pages in Polish
    PAGES = ["/movies", "/movies?view=table", "/movies?state=review&view=posters", "/series", *(f"/item/radarr/{n}" for n in range(1, 6)),
             *(f"/queue?tab={t}" for t in main.TABS), "/tasks", "/history", "/activity", "/settings", "/logs", "/rate/radarr/5/pol", f"/change/{ch['id']}"]
    engine.enqueue("full_scan")
    engine.enqueue("check_now", "radarr", 1)
    english, raw = {}, []
    for url in PAGES:
        html = get(url)
        text = visible(html)
        if url == "/logs":      # what the programs wrote is shown as it is
            text = visible(re.sub(r'<div class="card log".*?</div>', "", html, flags=re.S))
        if NASTY in html.replace("\\u003c", "<") and NASTY in html:
            raw.append(url)
        for o in OTHERS:
            text = text.replace(o, "")
        hits = {m[0].lower() for m in WORDS.finditer(text)} - {"to", "no", "on", "by", "is"}
        if hits:
            english[url] = {h: text[max(0, (i := text.lower().find(h)) - 30):i + 40] for h in hits}
    check(not english, f"no English left on the pages -> {english}")
    check(not raw, f"a title or a line is never markup -> {raw}")
    engine.cancel()
    for url in ("/login", "/setup"):
        t = TestClient(main.app, base_url="http://localhost").get(url, follow_redirects=True).text
        check('<html lang="pl"' in t and "Zaloguj" in t, f"{url} is in Polish")

    # -------------------------------------------------------------- nothing useful got lost
    names = lambda html: set(re.findall(r'name="(\w+)"', html))      # noqa: E731
    LISTED = {"subtitle_language", "second_language", "more_languages"}    # one list, name="languages"
    OFF = {"auto_generate_missing", "auto_generate_bad", "remove_bad_embedded", "subs_only_mine", "subs_also_keep", "keep_sdh_forced", "generate_model",
           "quiet_hours", "max_line_chars", "video_backup_days", "dubbarr_url", "dubbarr_api_key", "dubbarr_nodub", "anime_auto_generate"}
    lost = set(main.SETTING_TYPES) - LISTED - OFF - names(get("/settings"))
    check(not lost, f"every setting is on the page -> {lost}")
    db.x("UPDATE items SET anime=1 WHERE item_id=2")       # its section is only there when it's of use
    actions = " ".join(c.get(u).text for u in ("/movies", "/item/radarr/2", "/item/radarr/3", "/item/radarr/4", "/tasks", "/history", "/settings"))
    WANT = ["/api/scan", "/api/library/check", "/api/items/enable", "/api/items/disable", "/api/items/check", "/api/items/fix", "/api/files/check",
            "/api/files/ignore", "/api/files/bazarr", "/api/files/set-aside", "/api/pause", "/api/tasks/cancel", "/api/backups/clear", "/api/clips/clear",
            "/anime", "/restore", "data-select-mode", "data-select-all", "data-test=\"sonarr\"", "data-test=\"radarr\"", "data-test=\"bazarr\"",
            "test-notify", "new-hook", "regen-key", "save-cred", "run-diag", "/logout", "data-key"]
    check(not (gone := [w for w in WANT if w not in actions]), f"every button is somewhere -> {gone}")
    for f in ("GENERATE", "REMOVE_TRACKS", "DUBBARR"):
        setattr(features, f, True)
    lost = set(main.SETTING_TYPES) - LISTED - names(get("/settings"))
    text = c.get("/item/radarr/3").text + c.get("/movies").text
    check(not lost and "/api/files/generate" in text and "/api/items/generate" in text and "save-words" in text, f"...and those of the switched-off functions are kept -> {lost}")
    for f in ("GENERATE", "REMOVE_TRACKS", "DUBBARR"):
        setattr(features, f, False)
    for state in ("green", "red", "yellow", "none", "resync", "gen", "cokolwiek"):
        check(c.get(f"/movies?state={state}").status_code == 200, f"an old link still works: state={state}")

    # -------------------------------------------------------------- library: filters, order, many languages
    titles = lambda url: re.findall(r"<b>([A-Z]\w\w?)[^<]*</b><small", c.get(url).text)     # noqa: E731
    check(titles("/movies?sort=title")[:2] == ["Aaa", "Bbb"], f"by title -> {titles('/movies?sort=title')}")
    check(titles("/movies?sort=problems")[-1] in ("Aaa", "Bbb"), "problems first: the good ones are last")
    c.get("/movies?sort=title")
    check(titles("/movies?state=missing") == ["Ccc"] and titles("/movies?q=bb") == ["Bbb"] and titles("/movies?show=unmonitored") == [], "filters")
    line = main.lang_line
    check(line({"in_sync": 12}, False) == ("ok", "12 z 12") and line({"in_sync": 9, "out_of_sync": 1, "bad": 1}, False) == ("miss", "2 rozjechane") and
          line({"na": 3}, False) == ("off", "Nie dotyczy") and line({"in_sync": 1}, True) == ("ok", "Zgodne") and
          line({"in_sync": 3, "na": 2}, False) == ("ok", "3 z 3"), "a cover's words")
    by = {code: {"in_sync": 1} for code in list(languages.LANGS)[:12]}
    by["ger"] = {"review": 1}
    check(main.cover_lines(by, True) == [("", "ok", f"{len(by) - 1} z {len(by)} języków"), ("DE", "rev", "Do oceny")], f"twelve languages: two lines -> {main.cover_lines(by, True)}")

    # -------------------------------------------------------------- looks: this browser's own choice
    check("data-theme" not in get("/tasks") and 'class=" "' in get("/tasks"), "by default the system's theme")
    c.cookies.set("napisync_theme", "dark")
    c.cookies.set("napisync_still", "1")
    page = get("/tasks")
    check('<html lang="pl" data-theme="dark">' in page and '<body class="still ' in page, "dark, without animations")
    c.cookies.set("napisync_theme", 'x"><script>')
    check("data-theme" not in get("/tasks"), "a made-up theme is ignored")
    for k in ("napisync_theme", "napisync_still"):
        c.cookies.delete(k)

    # -------------------------------------------------------------- judging by ear
    page = get("/rate/radarr/5/pol")
    check("Przygotuj klipy" in page and "clipdata" not in page and "Plik 1 z 1" in page, "no clips yet: a button, nothing is cut by just opening the page")
    check(not engine.queue_size(), "...and nothing is queued")
    check(c.get("/api/clips/radarr/5").json() == {"ready": False, "working": False}, "the page can ask")
    c.post("/api/clips", headers=H, json={"app": "radarr", "file_id": 5})
    check(c.get("/api/clips/radarr/5").json()["working"], "...and hears that they're waiting")
    T.drain()
    check(c.get("/api/clips/radarr/5").json() == {"ready": True, "working": False}, "...and that they're ready")
    page = get("/rate/radarr/5/pol")
    raw = re.search(r'<script type="application/json" id="clipdata">(.*?)</script>', page, re.S)[1]
    data = json.loads(raw)
    check(len(data["clip"]["times"]) == 5 and set(data["clip"]["subs"]) == {"pol", "eng"} and data["tracks"] == ["pol", "eng"] and not data["clip"]["old"], "the player gets its lines")
    check(len(data["clip"]["speech"]) == 5 and all(t <= a < b <= t + 10.5 for t, s in zip(data["clip"]["times"], data["clip"]["speech"]) for a, b in s) and
          any(data["clip"]["speech"]), "...and where somebody talks")
    check(MEDIA not in page and "<script>alert" not in page, "no paths, no markup")
    T.write(f"{MEDIA}/5/F.pl.srt", T.shifted(SAID, .5))
    engine.enqueue("check_now", "radarr", 5)
    T.drain()
    check("Odśwież klipy" in get("/rate/radarr/5/pol"), "the subtitles changed since: the page says so")
    for url in ("/rate/radarr/5/xxx", "/rate/radarr/999/pol", "/rate/x/5/pol", "/change/99999"):
        check(c.get(url, follow_redirects=False).status_code == 303, f"{url}: back to the list")

    # -------------------------------------------------------------- before and after
    page = get(f"/change/{ch['id']}")
    check("Zatwierdź" in page and "Cofnij" in page and "Kilka linii" in page and "Przygotuj klipy" in page, "before and after, without clips yet")
    c.post("/api/clips", headers=H, json={"app": "radarr", "file_id": 2, "change": ch["id"]})
    T.drain()
    check(c.get(f"/api/clips/radarr/2?change={ch['id']}").json()["ready"], "clips with both versions")
    data = json.loads(re.search(r'id="clipdata">(.*?)</script>', get(f"/change/{ch['id']}"), re.S)[1])
    check(len(data["clip"]["both"]) == 2 and data["clip"]["both"][0] != data["clip"]["both"][1], "...both reach the player")
    c.post("/api/changes/seen", headers=H, json={"ids": [ch["id"]]})
    check(not history.unseen() and "Zatwierdzone" in get(f"/change/{ch['id']}"), "approved")
    mine = db.x("INSERT INTO changes (ts, app, item_id, file_id, kind, path, extra, lang, seen) VALUES (?,'radarr',1,5,'manual','/data/x/y.pl.srt',"
                "?,'pol',1)", (time.time(), json.dumps({"detail": "Przesunięte ręcznie: −0,8 s."})))
    check(get(f"/change/{mine}").count("Przesunięte ręcznie") == 1 and get("/history").count("Przesunięte ręcznie") == 1, "the reason isn't said twice")
    db.x("DELETE FROM changes WHERE id=?", (mine,))

    # -------------------------------------------------------------- two files in one language, logs
    page = unescape(get("/item/radarr/4"))
    check("Kolejny plik" in page and "F.polski.srt" in page + str(results.others("radarr", 4)) and page.count("Odłóż ten plik") == 1 and "Użyj drugiego pliku" in page,
          "the second file has its own row, and since it's the good one, putting that one aside isn't offered")
    import logging
    logging.getLogger("subarr.x").warning("radarr api_key=tajny123 <b>x</b>")
    page = get("/logs?level=WARNING")
    check("tajny123" not in page and "[***]" in page and "&lt;b&gt;x" in page, "logs: no keys, no markup")
    check(TestClient(main.app, base_url="http://localhost").get("/logs", follow_redirects=False).status_code == 303, "logs need the login")
    csp = c.get("/movies").headers["content-security-policy"]
    check("script-src 'self'" in csp and "unsafe" not in csp.split("script-src")[1].split(";")[0] and not re.search(r"<script(?![^>]*(src=|application/json))", get("/settings")), "no inline scripts")
    check(not re.search(r"\son\w+=", get("/settings") + get("/movies")), "...nor inline handlers")

T.done()
