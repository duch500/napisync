"""Good subtitles that another program changes: noticed, said, and brought back only by a click.

Run:  python -m tests.test_guarded
"""
import json
import os
import time
from html import unescape

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.fake_bazarr import FakeBazarr, offer
from tests.helpers import MEDIA, check, db, engine, movie, settings

from app import guarded, library, notify, results
from app.main import app

EN = T.talk(1500)
PL = [(a, b, f"Polska kwestia numer {i}, żółć") for i, (a, b, _) in enumerate(EN)]
WORSE = [(a + 1.5, b + 1.5, f"Wersja z Bazarra {i}") for i, (a, b, _) in enumerate(EN)]
for k, v in {"second_language": "eng", "dry_run": False}.items():
    settings.set(k, v)
speech = T.Speech(EN)
speech.install(1500)
said = []
notify.send = lambda event, title, body, force=False: said.append((event, T.shown(title), T.shown(body)))
n = 0


def film(pl=PL, enabled=1):
    global n
    n += 1
    movie(n, T.mkv(f"{MEDIA}/g{n}/F.mkv", [("eng", 1, "")], seconds=2), enabled=enabled)
    T.write(f"{MEDIA}/g{n}/F.en.srt", EN)
    T.write(pl_of(n), pl)
    job("check_now", n)
    return n


def pl_of(i):
    return f"{MEDIA}/g{i}/F.pl.srt"


def raw(i):
    with open(pl_of(i), "rb") as f:
        return f.read()


def job(what, i, *a):
    engine.enqueue(what, "radarr", i, *a)
    T.drain()


def g(i, lang="pol"):
    return guarded.get("radarr", i, lang)


def of(i, lang="pol"):
    return results.rows("radarr", i)[lang]


def scan():
    """What the scheduled scan does with guarded files."""
    engine.watch_all()


def other_program(i, cues=WORSE, encoding="utf-8"):
    T.write(pl_of(i), cues, encoding)
    os.utime(pl_of(i), (time.time() + 5 + i,) * 2)


with TestClient(app, base_url="http://localhost") as c:
    H = T.login(c)

    def post(action, *ids, url="/api/files/", **more):
        r = c.post(f"{url}{action}", headers=H, json={"app": "radarr", "ids": list(ids), **more})
        T.drain()
        return r

    def rate(action, i, lang="pol"):
        r = c.post(f"/api/rate/{action}", headers=H, json={"app": "radarr", "file_id": i, "lang": lang})
        T.drain()
        return r

    def page(i):
        return unescape(c.get(f"/item/radarr/{i}").text)

    # -------------------------------------------------------------- guarded by a click
    a = film()
    good = raw(a)
    check("Pilnuj<" in page(a) and not g(a), "“Guard” is offered for good ones")
    before = T.sums()
    check(post("guard", a, lang="pol").json()["queued"] == 1 and g(a) and guarded.copy_of(g(a)) == good and T.sums() == before, "a copy is kept, the library isn't touched")
    check("Pilnowane od" in page(a) and "Nie pilnuj" in page(a), "the page says so")
    scan()
    check(not said and not g(a)["swapped"], "nothing has changed: nothing is said")
    os.utime(pl_of(a), (1, 1))
    scan()
    check(not said and not g(a)["swapped"], "only another time: nothing is said")
    T.write(pl_of(a), PL, "cp1250")
    scan()
    check(not said and not g(a)["swapped"] and guarded.copy_of(g(a)) == raw(a), "the same lines, only stored in another way: that isn't a swap, the present file is guarded")
    T.write(pl_of(a), PL)
    scan()

    # -------------------------------------------------------------- another program swaps them
    other_program(a)
    heard = len(speech.used)
    scan()
    check(g(a)["swapped"] and len(said) == 1 and said[0][0] == "review" and "Podmieniono dobre napisy" in said[0][1] and "Bazarr" in said[0][2], f"noticed and said, once -> {said}")
    check(b"Wersja z Bazarra" in raw(a) and len(speech.used) == heard, "...but nothing is brought back by itself")
    scan()
    job("check_now", a)
    check(len(said) == 1 or [x for x in said if "Podmieniono" in x[1]] == said[:1], "not said again with every scan")
    p = page(a)
    check("Przywróć dobre" in p and "Zostaw nowe" in p and "Inny program zmienił" in p, "the page offers both")
    lib = unescape(c.get("/movies").text)
    check("Podmienione" in lib and "F" in unescape(c.get("/movies?state=swapped").text), "there is a filter for them in the library")
    settings.set("dry_run", True)
    check(post("guard-restore", a, lang="pol").status_code == 400 and b"Wersja z Bazarra" in raw(a), "dry run: refused")
    engine.enqueue("guard_restore", "radarr", a, "pol")
    T.drain()
    check(b"Wersja z Bazarra" in raw(a) and g(a)["swapped"], "...in the job itself, too")
    settings.set("dry_run", False)
    worse, heard = raw(a), len(speech.used)
    check(post("guard-restore", a, lang="pol").json()["queued"] == 1 and raw(a) == good and not g(a)["swapped"], "one click: back, byte for byte")
    check(of(a)["status"] == "in_sync" and len(speech.used) == heard, f"...with the result they had, without listening again -> {of(a)['status']}")
    job("check_now", a)
    scan()
    check(not g(a)["swapped"] and g(a), "...and still guarded")
    ch = db.q1("SELECT * FROM changes WHERE file_id=? AND kind='guard' AND status='active'", (a,))
    c.post(f"/api/changes/{ch['id']}/restore", headers=H, json={})
    T.drain()
    check(raw(a) == worse, "it can be undone")
    said.clear()
    scan()
    check(not said and guarded.copy_of(g(a)) == worse, "...by your own click, so that isn't a swap")
    check("Przywrócone pilnowane napisy" in unescape(c.get("/history").text), "History has it")

    # -------------------------------------------------------------- changed again between the look and the click
    b_ = film()
    post("guard", b_, lang="pol")
    other_program(b_)
    scan()
    real = engine.watch
    engine.watch = lambda *a: other_program(b_, T.shifted(WORSE, 3))
    r = post("guard-restore", b_, lang="pol")
    engine.watch = real
    check("Wersja z Bazarra 1" in raw(b_).decode() and results.why_failed("radarr", b_, "pol"), "the file changed at the last moment: nothing is written over it")
    scan()
    post("guard-restore", b_, lang="pol")
    check(b"Polska kwestia" in raw(b_), "the next click works")
    other_program(b_)
    scan()
    for name in os.listdir(guarded.root()):
        if name.startswith(g(b_)["sha"]):
            with open(os.path.join(guarded.root(), name), "wb") as f:
                f.write(b"x")
    now_ = raw(b_)
    post("guard-restore", b_, lang="pol")
    check(raw(b_) == now_ and "uszkodzona" in T.shown(results.why_failed("radarr", b_, "pol")["why"]), "a damaged copy is never put into the library")

    # -------------------------------------------------------------- your rating guards, too
    d = film()
    said.clear()
    rate("good", d)
    check(g(d) and g(d)["rated"], "“they match” guards them")
    other_program(d)
    scan()
    post("guard-restore", d, lang="pol")
    check(results.judged(of(d), of(d)["sig"]) and b"Polska kwestia" in raw(d), "brought back with your verdict")
    rate("forget", d)
    check(not g(d), "verdict withdrawn: not guarded any more")
    post("guard", d, lang="pol")
    rate("good", d)
    rate("forget", d)
    check(g(d), "...unless you had pressed “Guard” yourself")
    other_program(d)
    scan()
    post("guard", d, lang="pol")
    check(not g(d)["swapped"] and guarded.copy_of(g(d)) == raw(d), "“Keep the new ones”: those are guarded from now on")
    check(post("guard-off", d, lang="pol").json()["deleted"] == 1 and not g(d), "“Don't guard”")
    said.clear()
    other_program(d, T.shifted(WORSE, 1))
    scan()
    check(not said, "...then nothing is said")

    # -------------------------------------------------------------- what Napisync does on your order isn't a swap
    e = film()
    post("guard", e, lang="pol")
    T.write(pl_of(e), T.shifted(PL, 2.0))       # another program shifted them
    os.utime(pl_of(e), (time.time() + 9,) * 2)
    scan()
    check(g(e)["swapped"], "times shifted by another program: that is a swap")
    post("guard-off", e, lang="pol")
    job("check_now", e)
    job("guard", e, "pol")
    said.clear()
    post("fix", e, lang="pol")
    scan()
    check(of(e)["status"] == "fixed" and not [x for x in said if "Podmieniono" in x[1]] and g(e) and guarded.copy_of(g(e)) == raw(e), f"corrected by Napisync: the corrected ones are guarded -> {of(e)['status']}")
    FakeBazarr().install()
    settings.set("bazarr_url", "http://b.test"), settings.set("bazarr_api_key", "k"), settings.set("bazarr_set_profile", False)
    b = FakeBazarr(delay=.05).install()
    b.offers, b.write = [offer("x")], lambda what: T.write(pl_of(e), [(x, y, f"Nowe {i}") for i, (x, y, _) in enumerate(EN)])
    post("bazarr", e, lang="pol")
    said.clear()
    scan()
    check(of(e)["status"] == "replaced" and not [x for x in said if "Podmieniono" in x[1]] and not g(e), f"replaced because you wanted it: guarding ends, without an alarm -> {of(e)['status']}")

    # -------------------------------------------------------------- deleted, renamed, another film, not monitored
    h = film(enabled=0)
    post("guard", h, lang="pol")
    said.clear()
    os.rename(pl_of(h), f"{MEDIA}/g{h}/F.pol.srt")
    scan()
    check(not said and g(h)["path"].endswith("F.pol.srt"), "renamed: found again")
    os.remove(f"{MEDIA}/g{h}/F.pol.srt")
    scan()
    check(len(said) == 1 and "usunął" in said[0][2], f"deleted, in a title that isn't monitored: said, too -> {said}")
    post("guard-restore", h, lang="pol")
    check(os.path.isfile(f"{MEDIA}/g{h}/F.pol.srt"), "...and brought back")
    real, library.require = library.require, lambda item: (_ for _ in ()).throw(library.LibraryOffline("/x"))
    os.rename(f"{MEDIA}/g{h}", f"{MEDIA}/away")
    said.clear()
    scan()
    check(not said and g(h) and not g(h)["swapped"], "the NAS is away: nothing is concluded from that")
    os.rename(f"{MEDIA}/away", f"{MEDIA}/g{h}")
    library.require = real
    T.mkv(f"{MEDIA}/g{h}/F.mkv", [("eng", 1, "")], seconds=5)
    scan()
    check(not g(h) and not said, "another video in its place: guarding ends")

    # -------------------------------------------------------------- many at once; tidying up
    x, y, z = film(), film(T.shifted(PL, 2.0)), film()
    r = post("guard", x, y, z).json()
    check(r["queued"] == 5 and g(x) and g(z) and not g(y) and g(y, "eng"), f"several at once: only the good ones -> {r}")
    check(post("guard", x, y, z).json()["queued"] == 0, "again: nothing to do")
    db.x("DELETE FROM files WHERE file_id=?", (z,))
    check(not g(z), "a file that is gone takes its guard with it")
    for name in os.listdir(guarded.root()):
        os.utime(os.path.join(guarded.root(), name), (1, 1))
    n_ = len(os.listdir(guarded.root()))
    guarded.prune()
    left = set(os.listdir(guarded.root()))
    check(len(left) < n_ and {f"{r_['sha']}.gz" for r_ in db.q("SELECT sha FROM guarded")} <= left | {f"{g(b_)['sha']}.gz"}, f"copies nobody needs are deleted, the others stay -> {n_} to {len(left)}")
    check(json.loads(g(x)["result"])["status"] == "in_sync", "the result is kept with the copy")
    check(post("guard-restore", 99999).json()["queued"] == 0 and post("guard", 99999).json()["queued"] == 0, "a file that isn't there")
T.done()
