"""Both languages of the pages: every text has its Polish, the English pages hold no Polish, and what is stored can be shown in either.

Run:  python -m tests.test_i18n
"""
import json
import os
import re
import time
from html import unescape

from fastapi.testclient import TestClient

from tests import helpers as T
from tests import i18n_keys as keys
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import auth, i18n, languages, main, pl

SAID = T.talk(600)
T.Speech(SAID).install(600)
POLISH = re.compile(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")
gaps = lambda text: sorted(re.findall(r"\{\w+\}", text))      # noqa: E731

# ------------------------------------------------------------------ the dictionary is complete
pages, (shown, kept, odd) = keys.templates(), keys.code()
used = {**pages, **shown, **{k: "scripts" for k in i18n._JS}, **{k: "a table" for k in keys.constants()}}
check(len(pages) > 400 and len(i18n._JS) > 30 and len(kept) > 150, f"the texts are found -> {len(pages)}, {len(i18n._JS)}, {len(kept)}")
none = {k: f for k, f in used.items() if k not in pl.TEXTS and k not in pl.MESSAGES}
check(not none, f"every text of the pages has a Polish one -> {none}")
none = {k: f for k, f in kept.items() if k not in pl.MESSAGES}
check(not none, f"...and so has every sentence that is stored -> {none}")
none = [k for k in pl.TEXTS if k not in used and k not in kept]
check(not none, f"nothing in the dictionary is left over -> {none}")
none = [k for k, v in {**pl.TEXTS, **pl.MESSAGES}.items() if set(gaps(k)) != set(gaps(v)) and k not in keys.SHORTER]
check(not none, f"the gaps are the same in both languages -> {none}")
none = [t for k in pages for t in (k, pl.TEXTS.get(k, "")) if re.search(r'[<>"]|&', t)]
check(not none, f"no text can break a page -> {none}")
none = keys.plurals() - set(pl.PLURALS)
check(not none, f"every counted word has its plurals -> {none}")
left = [f"{os.path.basename(p)}: {line.strip()[:70]}" for p in keys.files() for line in keys.read(p).splitlines() if POLISH.search(line) and "from before 0.8.0" not in line]
check(not left, f"no Polish outside the dictionary -> {left}")
PLAIN = re.compile(r"\b(jest|odczyt|zapis|ukryte|poprawione|brak|gotowe|nieznany|sonarrze|radarrze|napisy|plik|pliki|godziny)\b", re.I)      # Polish without its letters
left = [f"{os.path.basename(p)}: {line.strip()[:70]}" for p in keys.files() for line in keys.read(p).splitlines() if PLAIN.search(line)]
check(not left, f"...nor Polish words that have no Polish letters -> {left}")

# ------------------------------------------------------------------ stored sentences
fill = lambda text: re.sub(r"\{(\w+)\}", lambda m: "Q" + m[1] + "7", text)      # noqa: E731
wrong = {}
for k, v in pl.MESSAGES.items():
    if i18n.tr(fill(k)) != fill(v).replace("..", "."):
        wrong[fill(k)] = i18n.tr(fill(k))
check(not wrong, f"each is recognised with its gaps filled in -> {len(wrong)}: {list(wrong.items())[:6]}")
both = i18n.say("The audio wasn't enough, so it was compared with the subtitles: {other}. {detail}", other="English", detail="In sync: within 0.56s at all 8 spots.")
check(i18n.tr(both) == "Dźwięk nie wystarczył, więc porównano z napisami: angielski. Najwyżej 0,56 s różnicy w 8 miejscach.", f"one inside another -> {i18n.tr(both)}")
check(i18n.tr("Checking: Harbour S01E05: interrupted, it finishes in the next window.") == "Sprawdzenie: Harbour S01E05: przerwane, dokończy się w następnym oknie.", "a job with its title")
old = "Dźwięk nie wystarczył, więc porównano z napisami: English. In sync: within 0.56s at all 8 spots."
check(i18n.tr(old) == i18n.tr(both), f"a sentence from before 0.8.0 still reads the same -> {i18n.tr(old)}")
with i18n.using("en"):
    check(i18n.tr(both) == both and i18n.t("Fix") == "Fix" and i18n.t("now|Checking") == "Checking", "in English they are shown as they are")
    check([i18n.plural(n, "file") for n in (1, 2, 5)] == ["1 file", "2 files", "5 files"] and i18n.plural(3, "out of sync") == "3 out of sync", "English plurals")
    check(i18n.secs(-.5) == "−0.50 s" and i18n.size(1.5e9) == "1.5 GB" and i18n.ago(time.time() - 7200) == "2 h ago", "English numbers and times")
check(i18n.secs(-.5) == "−0,50 s" and i18n.ago(time.time() - 7200) == "2 godz. temu", "...and Polish ones")

# ------------------------------------------------------------------ which language: new and old databases
check(settings.DEFAULTS["ui_language"] == "en", "English unless chosen otherwise")


def bootstrap(old):
    was = db.conn
    db.x("CREATE TABLE IF NOT EXISTS kept_settings AS SELECT * FROM settings")
    db.x("DELETE FROM settings")
    if old:
        settings.set("monitor_optin_done", True)
    settings.keep_polish()
    got = settings.get("ui_language"), languages.wanted(), settings.get("home_language")
    db.x("DELETE FROM settings")
    db.x("INSERT INTO settings SELECT * FROM kept_settings")
    db.x("DROP TABLE kept_settings")
    assert db.conn is was
    return got


check(bootstrap(True) == ("pl", ["pol", "eng"], "pol"), "a database from 0.7.x stays Polish, with Polish and English subtitles")
check(bootstrap(False) == ("en", ["eng"], ""), "a new one starts in English and leaves the subtitle languages to you")

# ------------------------------------------------------------------ the pages in English
settings.set("dry_run", False)


def film(n, files, title):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=2))
    db.x("UPDATE items SET title=? WHERE item_id=?", (title, n))
    for end, cues in files.items():
        T.write(f"{MEDIA}/{n}/F.{end}.srt", cues)
    engine.enqueue("check_now", "radarr", n)
    T.drain()


film(1, {"pl": SAID, "en": SAID}, "Aaa")
film(2, {"pl": T.shifted(SAID, 1.2), "en": SAID}, "Bbb")
film(3, {"en": SAID}, "Ccc")
film(4, {"pl": T.shifted(SAID, 5), "polski": SAID, "en": SAID}, "Ddd")
film(5, {"pl": T.talk(600, seed=9), "en": SAID}, "Eee")


def visible(html):
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    html = re.sub(r'<table class="mini beforeafter".*?</table>', "", html, flags=re.S)
    attrs = " | ".join(re.findall(r'(?:title|aria-label|placeholder|data-confirm|data-ok)="([^"]*)"', html))
    return unescape(re.sub(r"<[^>]+>", " | ", html) + " | " + attrs)


WORDS = re.compile(r"\b(nie|jest|napis(?!ync)\w*|plik\w*|film\w*|oraz|dla|albo|teraz|brak|bez|wszystk\w*|zgodne|tylko|lista|kopi\w*|godzin\w*|cofnij|usu[nw]\w*)\b", re.I)
with TestClient(main.app, base_url="http://localhost") as c:
    H = T.login(c)
    c.post("/api/files/fix", headers=H, json={"app": "radarr", "ids": [2], "lang": "pol"})
    T.drain()
    ch = db.q1("SELECT * FROM changes ORDER BY id DESC")
    r = c.post("/api/settings", headers=H, json={"ui_language": "en"})
    check(r.status_code == 200 and c.post("/api/settings", headers=H, json={"ui_language": "xx"}).status_code == 400, "chosen in Settings, only one that exists")
    PAGES = ["/movies", "/movies?view=table", "/movies?state=review", "/series", *(f"/item/radarr/{n}" for n in range(1, 6)),
             *(f"/queue?tab={t}" for t in main.TABS), "/tasks", "/history", "/activity", "/settings", *(f"/welcome?step={s}" for s in main.STEPS), "/logs",
             "/rate/radarr/5/pol", "/offers/radarr/5/pol", f"/change/{ch['id']}"]
    engine.enqueue("full_scan")
    engine.enqueue("check_now", "radarr", 1)
    bad = {}
    for url in PAGES:
        r = c.get(url)
        text = visible(re.sub(r'<div class="card log".*?</div>', "", r.text, flags=re.S))
        text = text.replace("Język", "").replace("Polski", "")
        found = {m[0] for m in WORDS.finditer(text)} | set(re.findall(r"\S*[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]\S*", text))
        if r.status_code != 200 or found or 'lang="en"' not in r.text or "&lt;b" in r.text or re.search(r"\{\w+\}", text):
            bad[url] = r.status_code, sorted(found)[:8], re.findall(r"\{\w+\}", text)[:4]
    check(not bad, f"{len(PAGES)} pages in English hold no Polish -> {bad}")
    page = c.get("/item/radarr/2").text
    check("Review" in c.get("/item/radarr/5").text and "Before and after" in page and "Subtitles are" in visible(page), "what was measured and changed reads in English too")
    check('id="texts"' not in page, "the scripts need no dictionary for English")
    b = c.get(f"/api/changes/{ch['id']}/back").json()
    check(b["now"]["title"] == "Subtitles with corrected timing" and "Undo" in page or "Go back to the previous version" in page, "the window that asks before undoing")
    r = c.post("/api/planned/apply", headers=H, json={"ids": []})
    check(not POLISH.search(r.text), f"answers to a click -> {r.text[:90]}")
    look = c.post("/api/diagnostics", headers=H).json()["checks"]
    said = " | ".join(f"{x['name']}: {x['msg']}" for x in look)
    check("Path (" in said and not POLISH.search(said) and not WORDS.search(said) and not PLAIN.search(said), f"Diagnostics in English -> {said[:200]}")
    check("Language of the pages" in c.get("/history").text and "Polski → English" in c.get("/history").text, "History says the language was changed")
    c.post("/api/settings", headers=H, json={"ui_language": "pl"})
    page = c.get("/item/radarr/2").text
    texts = json.loads(re.search(r'id="texts">(.*?)</script>', page, re.S)[1])
    check('lang="pl"' in page and texts["Cancel"] == "Anuluj" and len(texts) == len(set(i18n._JS) - {k for k in i18n._JS if i18n.lookup(k) == k}), "back in Polish, with the scripts' texts")

    # -------------------------------------------------------------- before anybody is logged in
    out = TestClient(main.app, base_url="http://localhost")
    check("Zaloguj" in out.get("/login").text, "the login page speaks the language from Settings")
    r = out.get("/login?lang=en")
    check(">Log in<" in r.text and 'lang="en"' in r.text, "...or the one you pick there")
    check(">Log in<" in out.get("/login").text and settings.get("ui_language") == "pl", "this browser remembers it, the setting stays")
    check("Zaloguj" in out.get("/login?lang=xx%22%3E").text or ">Log in<" in out.get("/login?lang=xx%22%3E").text, "an unknown one is ignored")
    out.get("/login")
    r = out.post("/login", data={"csrf": out.cookies.get(auth.CSRF_COOKIE), "username": "me", "password": "nope nope"})
    check("Wrong username or password." in r.text, "an error in the same language")

    db.x("DELETE FROM users")
    new = TestClient(main.app, base_url="http://localhost")
    r = new.get("/setup?lang=en")
    check("Create an account first" in r.text, "the first page in English")
    r = new.post("/setup", data={"csrf": new.cookies.get(auth.CSRF_COOKIE), "username": "me", "password": "password123", "password2": "password123"},
                 follow_redirects=False)
    check(r.status_code == 303 and settings.get("ui_language") == "en", "the language of the first page becomes the setting")
settings.set("ui_language", "pl")
T.done()
