"""A film that was moved, replaced or added again in Sonarr/Radarr, and one that is another film altogether.

Run:  python -m tests.test_replaced
"""
import json
import os
import shutil

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import arr, results

settings.set("second_language", "eng")
EN = T.talk(1500)
T.Speech(EN).install(1500)
asked = []


class Radarr:
    movies, down, configured = [], False, True

    def answer(self, what):
        asked.append(what)
        if self.down:
            raise arr.ArrError("Radarr unreachable: ConnectError")

    def tags(self):
        return []

    def items(self):
        self.answer("list")
        return [{"id": m["id"], "title": m["title"], "tmdbId": m["tmdb"], "path": os.path.dirname(m["file"][1]), "hasFile": True, "runtime": m.get("runtime", 0),
                 "originalLanguage": {"name": "English"},
                 "movieFile": {"id": m["file"][0], "mediaInfo": {"runTime": m["runs"]}} if "runs" in m else {"id": m["file"][0]}} for m in self.movies]

    def files(self, item_id):
        self.answer("files")
        return [{"id": m["file"][0], "path": m["file"][1], "size": 1, "mediaInfo": {"runTime": m["runs"]} if "runs" in m else {}} for m in self.movies if m["id"] == item_id]


arr.client, arr.configured_apps = lambda app, *a: Radarr(), lambda: ["radarr"]


def put(name):
    v = T.mkv(f"{MEDIA}/{name}", [("eng", 1, "")], seconds=2)
    T.write(os.path.splitext(v)[0] + ".en.srt", EN)
    return v


def known(n, tmdb, path, enabled=1):
    movie(n, path, enabled=enabled)
    db.x("UPDATE items SET meta=? WHERE item_id=?", (json.dumps({"original_language": "English", "is": str(tmdb)}), n))


def press(n):
    asked.clear()
    engine.enqueue("check_now", "radarr", n)
    T.drain()


others = [{"id": 50 + i, "title": f"Other {i}", "tmdb": 500 + i, "file": (50 + i, f"{MEDIA}/o{i}/F.mkv")} for i in range(3)]


def world(*movies):
    engine.asked_arr.clear()
    Radarr.movies = [*others, *movies]
    for o in others:
        known(o["id"], o["tmdb"], o["file"][1], enabled=0)


# ------------------------------------------------------------------ the file has another name now
known(1, 11, f"{MEDIA}/hobbit/Old.mkv")
world({"id": 1, "title": "Hobbit", "tmdb": 11, "file": (1, put("hobbit/New.mkv"))})
press(1)
check(state(1)["path"].endswith("New.mkv") and results.rows("radarr", 1)["eng"]["status"] == "in_sync", f"renamed in Radarr: found and measured -> {results.rows('radarr', 1)['eng']['status']}: {T.shown(state(1)['detail'])[:80]}")

# ------------------------------------------------------------------ another file, with another number
known(2, 12, f"{MEDIA}/blue/Old.mkv")
world({"id": 2, "title": "Blue", "tmdb": 12, "file": (22, put("blue/New.mkv"))})
press(2)
check(state(2) is None and state(22) and results.rows("radarr", 22)["eng"]["status"] == "in_sync", "replaced in Radarr: the new file is measured in its place")

# ------------------------------------------------------------------ taken out of Radarr and added again
known(3, 13, f"{MEDIA}/again/Old.mkv")
world({"id": 33, "title": "Again", "tmdb": 13, "file": (34, put("again/New.mkv"))})
press(3)
item = db.q1("SELECT * FROM items WHERE item_id=33")
check(state(3) is None and item and item["enabled"] and state(34) and results.rows("radarr", 34)["eng"]["status"] == "in_sync", "added again under another number: still monitored, and measured")
known(4, 14, f"{MEDIA}/off/Old.mkv", enabled=0)
settings.set("monitor_new", True)
world({"id": 44, "title": "Off", "tmdb": 14, "file": (45, put("off/New.mkv"))})
engine.enqueue("list_library")
T.drain()
settings.set("monitor_new", False)
check(db.q1("SELECT enabled FROM items WHERE item_id=44")["enabled"] == 0, "one you didn't want monitored doesn't become so by being added again")

# ------------------------------------------------------------------ it really isn't there
for i in (5, 6, 7):
    os.makedirs(f"{MEDIA}/gone{i}")
    known(i, 10 + i, f"{MEDIA}/gone{i}/F.mkv")
world(*[{"id": i, "title": f"Gone {i}", "tmdb": 10 + i, "file": (i, f"{MEDIA}/gone{i}/F.mkv")} for i in (5, 6, 7)])
all_asked = []
for i in (5, 6, 7, 5, 6, 7):
    press(i)
    all_asked += asked
check(all(state(i)["status"] == "error" and "can't see the file" in state(i)["detail"] for i in (5, 6, 7)), "a file that isn't there is still an error, and says so")
check(all_asked.count("list") == 1 and all_asked.count("files") <= 3, f"many missing files don't flood Radarr with questions -> {all_asked}")
engine.asked_arr.clear()
Radarr.down = True
press(5)
Radarr.down = False
check(state(5)["status"] == "error" and "can't see the file" in state(5)["detail"] and not db.q("SELECT 1 FROM activity WHERE title='Internal error'"), "Radarr doesn't answer: the same message, nothing falls over")
engine.asked_arr.clear()
Radarr.movies, there = [], len(db.q("SELECT 1 FROM items"))
press(6)
check(state(6) and len(db.q("SELECT 1 FROM items")) == there, "Radarr suddenly lists nothing: nothing is forgotten")

# ------------------------------------------------------------------ another film than Radarr thinks
from starlette.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

db.x("DELETE FROM items")
db.x("DELETE FROM files")
db.x("DELETE FROM activity")
settings.set("_missing_radarr", None)
c = TestClient(main.app)
T.login(c)
c.cookies.set("napisync_ui", "pl")


def told(n, runtime, runs):
    world({"id": n, "title": f"Film {n}", "tmdb": 600 + n, "file": (n, f"{MEDIA}/len{n}/F.mkv"), "runtime": runtime, **({"runs": runs} if runs else {})})
    before = len(db.q("SELECT 1 FROM activity WHERE item_id=?", (n,)))
    for _ in range(2):
        engine.enqueue("list_library")
        T.drain()
    noted = len(db.q("SELECT 1 FROM activity WHERE item_id=?", (n,))) - before
    return "data-other-film" in c.get(f"/item/radarr/{n}").text, noted


check(told(70, 169, "1:51:58") == (True, 1), "a film of 169 minutes in a file of 112: its page asks whether it's another film, and it's noted once")
for n, runtime, runs, why in ((71, 169, "3:02:36", "a longer edition"), (72, 178, "3:48:12", "a much longer edition"), (73, 100, "1:35:55", "sped up for television"),
                              (74, 0, "1:40:00", "a length nobody knows"), (75, 100, None, "a file Radarr hasn't looked into"), (76, 12, "7:30", "a short film")):
    check(told(n, runtime, runs) == (False, 0), f"{why}: nothing is said")
check(told(77, 90, "2:45:00") == (True, 1), "one that is far too long is pointed out as well")
page = c.get("/item/radarr/77").text
check("2 h 45 min" in page and "1 h 30 min" in page, "the page tells both lengths")
shutil.rmtree(MEDIA, ignore_errors=True)
T.done()
