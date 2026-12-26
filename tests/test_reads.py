"""What is read from the NAS and from Jellyfin: embedded subtitles once per film, descriptions in your language.

Run:  python -m tests.test_reads
"""
import os
import time

import httpx

from tests import helpers as T
from tests.helpers import CFG, MEDIA, check, db, engine, settings

from app import arr, clips, languages, media, net, plex

SAID = T.talk(120)

# ------------------------------------------------------------------ B38: the whole film is read for each embedded subtitle
film = f"{MEDIA}/film.mkv"
T.mkv(film, [("eng", True, "")], subs=[("eng", SAID), ("pol", T.shifted(SAID, 1)), ("ger", SAID)], seconds=130)
runs, real = [], media.run


def counted(cmd, *a, **kw):
    if cmd[0] == "ffmpeg":
        runs.append(cmd)
    return real(cmd, *a, **kw)


media.run = counted


def both():
    out = {}
    for code in ("eng", "pol"):
        with languages.using(code):
            ch, err = engine.choose(film, original="eng")
            out[code] = engine.load_sub(film, ch["source"]).cues
    return out


got = both()
check(len(runs) == 1, f"two languages, one reading of the film -> {len(runs)}")
check(len(got["eng"]) == len(got["pol"]) == len(SAID) and abs(got["pol"][5].start - got["eng"][5].start - 1) < .01, "each language got its own lines")
again = both()
check(len(runs) == 1 and [c.text for c in again["pol"]] == [c.text for c in got["pol"]], "the clips made afterwards read nothing again")
kept = os.path.join(CFG, "cache", "subs")
check(len(os.listdir(kept)) == 2, f"only the languages that are checked are kept -> {os.listdir(kept)}")
os.utime(film, (time.time() + 60,) * 2)
both()
check(len(runs) == 2, "a changed film is read again")
n = len(runs)
check(media.extract_sub(film, 0, "srt", [(0, "srt"), (9, "srt")]) and media.extract_sub(film, 2, "srt", [(2, "srt"), (9, "srt")]), "a track that can't be read doesn't spoil the others")
check(media.extract_sub(film, 9, "srt") is None, "...and is reported as unreadable")
for name in os.listdir(kept):
    os.utime(os.path.join(kept, name), (time.time() - 40 * 86400,) * 2)
open(os.path.join(kept, "new"), "w").close()
clips.prune()
check(os.listdir(kept) == ["new"], "old ones go with the old clips")
media.run = real

# ------------------------------------------------------------------ descriptions
settings.set("radarr_url", "http://radarr.test")
settings.set("radarr_api_key", "k")


class Radarr:
    configured = True

    def tags(self):
        return []

    def items(self):
        return [{"id": n, "title": f"T{n}", "path": f"{MEDIA}/{n}", "overview": f"English {n}", "tmdbId": 100 + n, "imdbId": f"tt{n}"} for n in (1, 2, 3)]


arr.client = lambda app, *a: Radarr()
asked, answer = [], {}


def fake(method, url, **kw):
    asked.append((method, url, kw))
    if isinstance(answer["is"], Exception):
        raise answer["is"]
    return httpx.Response(answer.get("code", 200), json=answer["is"], request=httpx.Request(method, url))


net.request = fake


def said(n):
    return db.jload(db.q1("SELECT meta FROM items WHERE app='radarr' AND item_id=?", (n,))["meta"])["overview"]


engine.sync_library("radarr", touch=False)
check(said(1) == "English 1" and not asked, "without Jellyfin: what Radarr says")
settings.set("jellyfin_url", "http://jellyfin.test/")
settings.set("jellyfin_api_key", "secret-key")
answer["is"] = {"Items": [{"Type": "Movie", "Overview": "Opis<br>po polsku", "ProviderIds": {"Tmdb": "101"}},
                          {"Type": "Movie", "Overview": "Drugi", "ProviderIds": {"Imdb": "tt2"}},
                          {"Type": "Series", "Overview": "Serial o tym samym numerze", "ProviderIds": {"Tmdb": "103"}},
                          {"Type": "Movie", "ProviderIds": None}, {"Type": "Movie", "Overview": "", "ProviderIds": {"Tmdb": "103"}}]}
engine.sync_library("radarr", touch=False)
check((said(1), said(2)) == ("Opis po polsku", "Drugi"), f"with Jellyfin: its descriptions, in its language -> {said(1)}, {said(2)}")
check(said(3) == "English 3", f"a title Jellyfin doesn't describe, or a series with the same number: Radarr's -> {said(3)}")
m, url, kw = asked[0]
check(len(asked) == 1 and url == "http://jellyfin.test/Items" and "secret-key" not in url + str(kw.get("params")), "one question for the whole library, the key not in the address")
check(kw["headers"] == {"Authorization": 'MediaBrowser Token="secret-key"'}, "logged in the way newer versions of Jellyfin need")
for bad in (httpx.ConnectError("x"), ["?"], {"Items": [None, {"ProviderIds": "x", "Overview": 5}]}):
    answer["is"] = bad
    engine.sync_library("radarr", touch=False)
    check(said(3) == "English 3" and said(1) in ("Opis po polsku", "English 1"), f"a strange answer breaks nothing -> {type(bad).__name__}")
answer["is"] = httpx.ConnectError("x")
db.x("UPDATE items SET meta=? WHERE item_id=1", ('{"overview": "Opis", "overview_from": "jellyfin"}',))
engine.sync_library("radarr", touch=False)
check(said(1) == "Opis", "Jellyfin is off for a moment: the description stays")
asked.clear()
answer["is"] = {}
plex.refresh("/data/x/f.srt")
check(asked[0][0] == "POST" and asked[0][2]["headers"]["Authorization"].endswith('Token="secret-key"'), "telling Jellyfin about new subtitles: the same login")

# ------------------------------------------------------------------ is Jellyfin connected? It has to show
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

with TestClient(main.app) as c:
    H = T.login(c)
    side = lambda: c.get("/movies").text.split('class="stat"')[1].split("</nav>")[0]      # noqa: E731
    check("Jellyfin" in side() and side().count("Połączono") == 3, "the corner says that Jellyfin is connected, next to Radarr")
    settings.set("jellyfin_url", "")
    check("Jellyfin" in side() and side().count("Połączono") == 2, "...or that it isn't")
    settings.set("jellyfin_url", "http://jellyfin.test")       # the saved key is only for this address
    answer.update({"is": {"Items": [{"Type": "Movie", "Overview": "Były zabójca wraca.", "ProviderIds": {"Tmdb": "1"}}]}})
    r = c.post("/api/settings/test/jellyfin", json={"url": "http://jellyfin.test", "api_key": "••••"}, headers=H)
    check(r.status_code == 200 and "Były zabójca" in r.json()["version"] and asked[-1][2]["headers"]["Authorization"].endswith('"secret-key"'),
          f"Test shows a description, so you see the language -> {r.text}")
    for code, word in ((401, "klucz"), (404, "404"), (200, "")):
        answer.update({"is": {} if code != 200 else httpx.ConnectError("x"), "code": code})
        r = c.post("/api/settings/test/jellyfin", json={"url": "http://jellyfin.test", "api_key": "k2"}, headers=H)
        check(r.status_code == 400 and word in r.json()["error"] and "k2" not in r.text, f"...or what's wrong -> {r.json()['error']}")
    queued = []
    engine.enqueue = lambda *job: queued.append(job)
    settings.set("jellyfin_url", "")
    c.post("/api/settings", json={"jellyfin_url": "http://jellyfin.test", "jellyfin_api_key": "secret-key"}, headers=H)
    check(("list_library",) in queued, "after connecting the descriptions come by themselves")
# ------------------------------------------------------------------ a 4K remux: 60 GB and more take a network a quarter of an hour
from app import sync  # noqa: E402
size, limits, real_run, real_size = [0], [], media.run, os.path.getsize
os.path.getsize = lambda p: size[0] or real_size(p)
PICTURES = b'{"packets":[' + b",".join(b'{"pts_time":"%d","size":"%d"}' % (i * 5 + 2 * k, 20 if k else 5000) for i in range(100) for k in (0, 1)) + b"]}"


def slow(cmd, timeout=600, **kw):
    """A disk that brings 80 MB a second."""
    if "packet=pts_time,duration_time,size" not in cmd and "-map" not in cmd:
        return real_run(cmd, timeout=timeout, **kw)
    limits.append(timeout)
    if size[0] / 80e6 > timeout:
        raise media.subprocess.TimeoutExpired(cmd, timeout)
    return media.subprocess.CompletedProcess(cmd, 0, PICTURES, b"")


media.run = slow
size[0] = 80 * 10 ** 9
check(len(media.picture_timings(film, 1)) == 100, f"80 GB: read to the end -> allowed {limits[-1] / 60:.0f} min")
k = len(limits)
check(len(media.picture_timings(film, 1)) == 100 and len(limits) == k, "...and only once")
media._read_subs(film, [(0, "srt")])
check(limits[-1] >= 80e9 / 80e6, f"the same for texts -> {limits[-1] / 60:.0f} min")
size[0] = 0
media._read_subs(film, [(0, "srt")])
check(limits[-1] == 1800, "a small film: no longer than before")

heard = []
engine._set = lambda app, fid, **kw: heard.append(kw)
engine.require_library = lambda item: None
real_check, sync.check = sync.check, lambda *a, **k: 1 / 0
film2 = f"{MEDIA}/film2.mkv"
T.mkv(film2, [("eng", True, "")], seconds=2)
media.patience = lambda path, least: 1
size[0] = 80 * 10 ** 9
engine.check_picture("radarr", {"file_id": 1, "item_id": 1}, "F", film2, "s", {"kind": "image", "n": 0, "codec": "hdmv_pgs_subtitle", "lang": "eng"}, {"audio": [{"n": 0, "lang": "eng"}], "info": {"duration": 130}}, False)
size[0], sync.check = 0, real_check
check(heard and heard[-1]["status"] == "error" and "sig" in heard[-1] and heard[-1]["sig"] is None and "Nie udało się odczytać napisów obrazkowych" in T.shown(heard[-1]["detail"]),
      f"the time wasn't enough: nothing is known, instead of “they count as good” -> {heard[-1]['status']}: {T.shown(heard[-1]['detail'])}")
os.path.getsize, media.run = real_size, real_run
T.done()
