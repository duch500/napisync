"""Undoing: byte for byte, undoing an undo, a file somebody else changed since, many at once, settings, and in dry run.

Run:  python -m tests.test_undo
"""
import os

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, movie, settings, state

from app import writer
from app.main import app

settings.set("subtitle_language", "pol")
settings.set("dry_run", False)
SAID = T.talk(600)
ZOLC = [(a, b, "Zażółć gęślą jaźń: " + t) for a, b, t in T.shifted(SAID, 2.0)]
T.Speech(SAID).install(600)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def film(n):
    movie(n, T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")], seconds=12))
    return T.write(f"{MEDIA}/{n}/F.pl.srt", ZOLC, "cp1250")


def last():
    return db.q1("SELECT * FROM changes ORDER BY id DESC LIMIT 1")


def status(cid):
    return db.q1("SELECT status FROM changes WHERE id=?", (cid,))["status"]


paths = {n: film(n) for n in range(1, 5)}
first = {n: read(p) for n, p in paths.items()}

with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)

    def post(url, **body):
        r = c.post(url, headers=H, json=body)
        T.drain()
        return r

    # -------------------------------------------------------------- one file, and in dry run
    post("/api/files/fix", app="radarr", ids=[1])
    a, fixed = last()["id"], read(paths[1])
    check(state(1)["status"] == "fixed" and fixed != first[1], f"re-timed -> {state(1)['status']}: {state(1)['detail']}")
    back = lambda n: c.get(f"/api/changes/{n}/back")      # noqa: E731
    b = back(a).json()
    check((b["now"]["title"], b["then"]["title"], b["again"]) == ("Napisy z poprawionymi czasami", "Napisy sprzed zmian w Napisync", False),
          f"before undoing it says from what to what -> {b['now']['title']} -> {b['then']['title']}")
    check(b["lines"] and b["lines"][0][0][2] == b["lines"][0][1][2] and b["lines"][0][0][0] != b["lines"][0][1][0], f"...with lines of both -> {b['lines'][:1]}")
    settings.set("dry_run", True)
    post(f"/api/changes/{a}/restore")
    check(read(paths[1]) == first[1] and status(a) == "restored" and state(1)["status"] == "ignored",
          "undone byte for byte (Windows-1250 too), in dry run as well")
    undo = last()["id"]
    check(undo != a and last()["kind"] == "undo" and "Przywróć cofniętą wersję" in c.get("/item/radarr/1").text, "that's a change of its own")
    b = back(undo).json()
    check((b["now"]["title"], b["then"]["title"], b["again"]) == ("Napisy sprzed zmian w Napisync", "Napisy z poprawionymi czasami", True),
          "...and the other way round after it")
    check(back(a).status_code == 404 and TestClient(app, base_url="http://localhost").get(f"/api/changes/{undo}/back").status_code == 401,
          "nothing for one that's undone already, nor without logging in")
    post(f"/api/changes/{undo}/restore")
    check(read(paths[1]) == fixed and status(undo) == "restored" and status(a) == "active", "undoing the undo brings the correction back")
    check(state(1)["status"] == "in_sync", f"...and it's checked again -> {state(1)['status']}")
    post(f"/api/changes/{a}/restore")
    check(read(paths[1]) == first[1], "and it can be undone once more")
    post(f"/api/changes/{a}/restore")
    check(read(paths[1]) == first[1] and "już cofnięta" in T.shown(db.q1("SELECT message FROM activity ORDER BY id DESC")["message"]),
          "a second click changes nothing and says why")
    settings.set("dry_run", False)

    # -------------------------------------------------------------- somebody else changed it since
    post("/api/files/fix", app="radarr", ids=[2])
    b = last()["id"]
    with open(paths[2], "wb") as f:
        f.write(b"od Bazarra\n")
    post(f"/api/changes/{b}/restore")
    check(read(paths[2]) == b"od Bazarra\n" and status(b) == "active", "changed by somebody else: nothing happens without asking")
    x = back(b).json()
    check(x["conflict"] and x["now"]["title"] == "Plik zmieniony poza Napisync" and not any(now for now, _ in x["lines"]), "the window says that somebody else changed it")
    check("mimo zmian" in c.get("/item/radarr/2").text and "Cofnij mimo zmian" in c.get("/history").text, "both pages ask")
    post(f"/api/changes/{b}/restore", force=True)
    check(read(paths[2]) == first[2], "you said yes: the original is back")
    x = back(last()["id"]).json()
    check((x["now"]["title"], x["then"]["title"]) == ("Napisy sprzed zmian w Napisync", "Napisy zapisane poza Napisync"), f"the other one isn't called the original -> {x['then']}")
    post(f"/api/changes/{last()['id']}/restore")
    check(read(paths[2]) == b"od Bazarra\n", "and the version that was there can be brought back too")

    # -------------------------------------------------------------- a newer change on top
    p = film(5)
    was = read(p)
    x = writer.save("radarr", 5, 5, "generate", p, "one\n")
    y = writer.save("radarr", 5, 5, "generate", p, "two\n")
    post(f"/api/changes/{x}/restore", force=True)
    check(read(p) == b"two\n" and status(x) == "active", "the newer change has to be undone first")
    post(f"/api/changes/{y}/restore")
    post(f"/api/changes/{x}/restore")
    check(read(p) == was, "in that order both can be undone")

    # -------------------------------------------------------------- a damaged or missing copy
    z = writer.save("radarr", 5, 5, "generate", p, "three\n")
    copy = db.jload(db.q1("SELECT extra FROM changes WHERE id=?", (z,))["extra"])["files"][0][1]
    with open(copy, "ab") as f:
        f.write(b"!")
    post(f"/api/changes/{z}/restore")
    check(read(p) == b"three\n" and "uszkodzona" in T.shown(db.q1("SELECT message FROM activity ORDER BY id DESC")["message"]),
          "a damaged copy is never put back")

    # -------------------------------------------------------------- Fix all: one batch
    settings.set("second_language", "eng")
    for n in (3, 4):          # English next to them, heard word for word: that makes the Polish result certain
        T.write(f"{MEDIA}/{n}/F.en.srt", SAID)
    check(post("/api/files/fix", app="radarr", ids=[3, 4]).json()["queued"] == 0, "never measured: nothing is corrected wholesale")
    post("/api/files/check", app="radarr", ids=[3, 4])
    post("/api/files/fix", app="radarr", ids=[3, 4])
    batch = {r["batch"] for r in db.q("SELECT batch FROM changes WHERE file_id IN (3, 4)")}
    check(len(batch) == 1 and None not in batch and all(read(paths[n]) != first[n] for n in (3, 4)), f"fixed together -> {batch}")
    batch = batch.pop()
    page = c.get("/history").text
    check("Cofnij całą partię" in page and "Przed i po" in page and "Zażółć gęślą jaźń" in page, "the page shows the batch, before and after")
    post(f"/api/batches/{batch}/restore")
    check(all(read(paths[n]) == first[n] for n in (3, 4)), "undone together")
    again = db.q1("SELECT batch FROM changes WHERE kind='undo' ORDER BY id DESC")["batch"]
    post(f"/api/batches/{again}/restore")
    check(again != batch and all(read(paths[n]) != first[n] for n in (3, 4)), "and that can be undone together too")

    # -------------------------------------------------------------- text from a subtitle is never markup
    writer.save("radarr", 5, 5, "generate", p, "1\n00:00:01,000 --> 00:00:02,000\n<script>alert(1)</script> \"x\" & y\n")
    check("<script>alert(1)" not in c.get("/history").text, "subtitle text is escaped")

    # -------------------------------------------------------------- the video's folder is gone
    g = film(6)
    gone = writer.save("radarr", 6, 6, "generate", g, "x\n")
    os.rename(f"{MEDIA}/6", f"{T.CFG}/6")
    post(f"/api/changes/{gone}/restore")
    check(status(gone) == "active" and not os.path.exists(f"{MEDIA}/6"), "no folder, no file: nothing is created")

    # -------------------------------------------------------------- settings
    n = len(db.q("SELECT 1 FROM setting_changes"))
    post("/api/settings", accept_late=0.4, check_hours="11-18", radarr_api_key="tajny-klucz-1234", notify_urls="discord://sekret/token")
    rows = db.q("SELECT * FROM setting_changes")
    text = c.get("/history").text
    check(len(rows) == n + 1 and "accept_late" in text and "radarr_api_key" in text, "changed settings are in the history")
    check("tajny" not in str(rows) + text and "sekret" not in str(rows) + text, "...of keys and addresses with tokens only that they changed")
    post("/api/settings", accept_late=0.4)
    check(len(db.q("SELECT 1 FROM setting_changes")) == n + 1, "saving the same again isn't a change")
    r = post(f"/api/settings/changes/{rows[-1]['id']}/restore")
    check(r.status_code == 200 and settings.get("accept_late") == 0.3 and settings.get("check_hours") == "" and
          settings.get("radarr_api_key") == "tajny-klucz-1234", "undone, the key stays")
    s = db.q1("SELECT id FROM setting_changes ORDER BY id DESC")["id"]
    settings.set("accept_late", 0.5)
    r = post(f"/api/settings/changes/{s}/restore")
    check(r.status_code == 400 and settings.get("accept_late") == 0.5, f"changed again since: refused -> {r.json().get('error')}")
    check(c.post(f"/api/changes/{a}/restore", json={}).status_code == 403, "undoing needs the CSRF token")

T.done()
