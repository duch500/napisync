"""The weekly report, its schedule, the addresses it goes to, and the library's filter for odd texts.

Run:  python -m tests.test_report
"""
import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from tests import helpers as T
from tests.helpers import check, db, settings

from app import notify, report, results
from app.main import app
from fastapi.testclient import TestClient

ZONE = ZoneInfo("Europe/Warsaw")
SECRET = "discord" "://1234567890/AbCdEfGhIjKlMnOpQrStUvWxYz"
SECOND = "discord" "://9876543210/zYxWvUtSrQpOnMlKjIhGfEdCbA"
sent, works = [], {"ok": True}


class Apprise:
    def add(self, url):
        self.url = url

    def notify(self, title, body):
        sent.append((title, body))
        return works["ok"]


import apprise  # noqa: E402
apprise.Apprise = Apprise


def at(day, hour, minute=0):
    return datetime(2026, 1, day, hour, minute, tzinfo=ZONE)       # 31 January 2026 is a Saturday


# ------------------------------------------------------------------ what's in it
settings.set("subtitle_language", "pol")
settings.set("second_language", "eng")
check(settings.get("notify_events") == [] and settings.get("weekly_report") is True, "by default: the report, no message per file")
note = json.dumps({"content": ["Linie, które wyglądają na nieprzetłumaczone: 5."]})
for n, pol, eng in ((1, "in_sync", "in_sync"), (2, "review", "in_sync"), (3, "missing", "out_of_sync"), (4, "na", "na"), (5, "bad", "error")):
    T.movie(n, f"/data/media/movies/{n}/F.mkv", status=pol)
    for lang, st in (("pol", pol), ("eng", eng)):
        results.put("radarr", n, lang, status=st, verdict=note if (n, lang) in ((1, "pol"), (4, "pol")) else "{}")
db.x("UPDATE files SET cc=1 WHERE file_id=3")
now = time.time()
for kind, ts, status, extra in (("retime", now, "active", {}), ("translate", now - 86400, "active", {}), ("retime", now - 8 * 86400, "active", {}),
                                ("retime", now, "restored", {}), ("strip_cc", now, "active", {"size": 4_200_000_000})):
    db.x("INSERT INTO changes (app, item_id, file_id, kind, ts, status, extra) VALUES ('radarr',1,1,?,?,?,?)", (kind, ts, status, json.dumps(extra)))
settings.set("last_backup", now - 3 * 3600)
opened, real_scandir, real_stat = [], os.scandir, os.stat
os.scandir = lambda p=".": opened.append(p) or real_scandir(p)
os.stat = lambda p, *a, **k: (opened.append(p) if str(p).startswith("/data") else None) or real_stat(p, *a, **k)
text = report.text()
os.scandir, os.stat = real_scandir, real_stat
check(not opened, f"only the database is read -> {opened}")
for line in ("naprawione napisy: 2", "filmy z wyciętym CC: 1", "do oceny: 2", "rozjechane: 1", "nie do naprawienia: 1", "brak napisów: 1",
             "uwagami do treści: 1", "CC w obrazie: 1", "czekające na decyzję: 1, zajmują 4,2 GB", "Ostatnia kopia bazy: 3 godz. temu", "PL, EN"):
    check(line in text, f"in the report: {line}")
check("dotyczy" not in text and "Uwaga!" not in text and len(text) < 1800, f"nothing about 'not applicable', short enough for Discord ({len(text)})")
settings.set("last_backup", now - 5 * 86400)
check("Uwaga! Ostatnia kopia bazy: 5 dni temu" in report.text(), "an old copy of the database stands out")

# ------------------------------------------------------------------ when
check(not report.tick(at(31, 19)) and not sent and not settings.get("last_report"), "no address: nothing happens")
settings.set("notify_urls", SECRET)
check(not report.tick(at(30, 19)) and not report.tick(at(31, 18, 59)) and not sent, "not on Friday, not before 19:00")
check(report.tick(at(31, 19)) and len(sent) == 1, "Saturday at 19:00")
report.tick(at(31, 19, 1))
check(len(sent) == 1, "once")
db._conn.close()
db._conn = None
report.tick(at(31, 22))
report.tick(datetime(2026, 2, 1, 9, tzinfo=ZONE))
check(len(sent) == 1, "not again after a restart, nor on Sunday")
report.tick(datetime(2026, 2, 8, 23, 59, tzinfo=ZONE))
check(len(sent) == 2, "off on Saturday: it comes on Sunday")
report.tick(datetime(2026, 2, 16, 8, tzinfo=ZONE))
check(len(sent) == 2, "...but not on Monday")
settings.set("weekly_report", False)
report.tick(datetime(2026, 2, 21, 19, tzinfo=ZONE))
check(len(sent) == 2, "switched off")
settings.set("weekly_report", True)
works["ok"] = False
report.tick(datetime(2026, 2, 28, 19, tzinfo=ZONE))
report.tick(datetime(2026, 2, 28, 19, 1, tzinfo=ZONE))
bad = db.q("SELECT * FROM activity WHERE title LIKE 'Nie wysłano raportu%'")
check(len(sent) == 3 and len(bad) == 1, "one that failed is in Activity and isn't repeated by itself")
check(not notify.send("fixed", "Re-timed X", "x"), "no message about a single file")

# ------------------------------------------------------------------ the pages
c = TestClient(app)
H = T.login(c)
r = c.post("/api/settings/send-report", headers=H, json={})
check(r.status_code == 400, "the button says when it failed")
works["ok"] = True
r = c.post("/api/settings/send-report", headers=H, json={})
check(r.status_code == 200 and len(sent) == 5, "...and sends it again")

html = c.get("/settings").text
check("AbCdEf" not in html and "1234567890" not in html and "discord://••••••••WxYz" in html, "the address isn't sent to the browser, only its end")
shown = settings.all_public()["notify_urls"]


def save(value):
    return c.post("/api/settings", headers=H, json={"notify_urls": value}).status_code


check(save(shown) == 200 and settings.get("notify_urls") == SECRET, "saved as shown: the address stays")
check(save(shown + "\n" + SECOND) == 200 and settings.get("notify_urls") == f"{SECRET}\n{SECOND}", "another one is added")
check(save("discord://••••••••nope") == 400 and settings.get("notify_urls") == f"{SECRET}\n{SECOND}", "a masked line nobody knows is refused")
check(save(settings.mask_url(SECOND)) == 200 and settings.get("notify_urls") == SECOND, "one is taken away")
check(save("") == 200 and settings.get("notify_urls") == "", "and all of them")
check(c.post("/api/settings/send-report", headers=H, json={}).status_code == 400, "no address: the button says so")

html = c.get("/movies?state=notes").text
check("Uwagi do treści 1" in html and "Film 1" in html and "Film 2" not in html and "Film 4" not in html, "the library shows the titles with odd texts")
settings.set("second_language", "")
results.languages_changed()
check(results.with_notes("radarr") == {1: 1}, "the same with one language")
check("Uwagi do treści" not in c.get("/series").text, "no such filter where there's nothing")
T.done()
