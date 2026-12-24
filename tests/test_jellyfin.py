"""Jellyfin: errors aren't swallowed (B44), and "Test" notices when it knows the files by other paths.

Run:  python -m tests.test_jellyfin
"""
import logging

from tests import helpers as T
from tests.helpers import check, settings

from app import plex

said = []


class Ear(logging.Handler):
    def emit(self, record):
        said.append(record.getMessage())


logging.getLogger("subarr.mediaserver").addHandler(Ear())
calls, answer = [], {"code": 204, "items": []}


def post(url, **kw):
    calls.append((url, kw))
    return plex.httpx.Response(answer["code"], request=plex.httpx.Request("POST", url))


def get(url, params=None, **kw):
    kind = (params or {}).get("includeItemTypes", "")
    items = [i for i in answer["items"] if i["Type"] in kind.split(",")]
    return plex.httpx.Response(200, json={"Items": items, "TotalRecordCount": len(items)}, request=plex.httpx.Request("GET", url))


plex.net.request = lambda method, url, **kw: (post if method == "POST" else get)(url, **kw)
settings.set("jellyfin_url", "http://jellyfin.test")
settings.set("jellyfin_api_key", "sekretny-klucz")
settings.set("plex_path_mappings", "/data/media=/media")
FILE = "/data/media/movies/Film/F.mkv"

plex.refresh(FILE)
check(calls[-1][1]["json"]["Updates"][0]["Path"] == "/media/movies/Film/F.mkv" and not said, "the item is named by the path Jellyfin knows")
for code in (401, 500):
    said.clear()
    answer["code"] = code
    plex.refresh(FILE)
    check(len(said) == 1 and str(code) in said[0], f"an answer of {code} is in the logs -> {said}")
    check("sekretny" not in " ".join(said), "...without the key")

# ------------------------------------------------------------------ do both mean the same files?
T.movie(1, FILE)
T.movie(2, "/data/media/movies/Drugi/D.mkv")


def item(path, kind="Movie"):
    return {"Type": kind, "Path": path, "Overview": "Opis filmu", "ProviderIds": {"Tmdb": path}}


answer["items"] = [item("/media/movies/Film/F.mkv"), item("/media/movies/Drugi/D.mkv")]
ok, text = plex.test_jellyfin(None, None)
check(ok and "2 z 2" in text, f"the paths agree -> {text}")
answer["items"] = [item("/filmy/Film/F.mkv"), item("/filmy/Drugi/D.mkv")]
ok, text = plex.test_jellyfin(None, None)
check(not ok and "/filmy/Drugi/D.mkv" in text and "/media/movies/Drugi/D.mkv" in text, f"other paths: both are shown -> {text}")
if ok is False and "/filmy" in text:
    ok, text = plex.test_jellyfin(None, None, "/data/media/movies=/filmy")
    check(ok and "2 z 2" in text, f"a mapping not saved yet can be tried -> {text}")
answer["items"] = [item("/media/movies/Film/F.mkv")]
ok, text = plex.test_jellyfin(None, None)
check(ok and "1 z 2" in text and "Nie zna: D.mkv" in text, f"the odd one out is named -> {text}")
answer["items"] = []
ok, text = plex.test_jellyfin(None, None)
check(ok and "nie ma jeszcze" in text, f"an empty Jellyfin: nothing to compare -> {text}")
T.done()
