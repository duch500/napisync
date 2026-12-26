"""Who translates in Bazarr, and does it have what it needs? Its answer holds every secret it has: none of them may go any further.

Run:  python -m tests.test_translator
"""
import json
import logging
import traceback

from tests import helpers as T
from tests.fake_bazarr import SECRETS, Answer, FakeBazarr, settings_of
from tests.helpers import MEDIA, check, db, engine, settings

from app import bazarr, results
from app.main import app
from fastapi.testclient import TestClient

settings.set("second_language", "eng")
settings.set("bazarr_url", "http://bazarr.test")
settings.set("bazarr_api_key", "ours")
settings.set("dry_run", False)
b = FakeBazarr().install()
c = TestClient(app)
H = T.login(c)
T.movie(1, f"{MEDIA}/1/F.mkv")
for lang, status in (("pol", "bad"), ("eng", "in_sync")):
    results.put("radarr", 1, lang, status=status, verdict="{}")

lines = []


class Listen(logging.Handler):
    def emit(self, record):
        lines.append(self.format(record))


logging.getLogger().addHandler(Listen())
logging.getLogger().setLevel(logging.DEBUG)


def asks():
    r = c.get("/api/bazarr/translator")
    return r.status_code, r.json()


def order():
    """(answer, was a translation queued?)"""
    r = c.post("/api/bazarr/translate", headers=H, json={"app": "radarr", "file_id": 1, "lang": "pol"})
    jobs = [j for lane in engine.lanes.values() for _, j in lane if j and j[0] == "translate"]
    engine.cancel()
    return r.status_code, r.json(), bool(jobs)


def stored():
    return " ".join(str(v) for t in ("activity", "results", "files", "settings", "changes") for r in db.q(f"SELECT * FROM {t}") for v in r.values())


# ------------------------------------------------------------------ what is chosen, and is it complete
Q = "Przetłumaczyć angielskie napisy w Bazarrze przez {}? To tłumaczenie automatyczne"
for what, chosen, name in (
        ("as installed", {}, "Google Translate"),
        ("Gemini with a key", {"translator_type": "gemini", "gemini_keys": ["", SECRETS[1]]}, "Gemini"),
        ("Lingarr", {"translator_type": "lingarr"}, "Lingarr")):
    b.settings = Answer(settings_of(**chosen))
    code, said = asks()
    check(code == 200 and list(said) == ["confirm"] and said["confirm"].startswith(Q.format(name)), f"{what}: the question names it -> {said}")
    check(order() == (200, {"ok": True}, True), "...and it can be ordered")
old = settings_of(translator_type="gemini", gemini_key=SECRETS[1])
del old["translator"]["gemini_keys"]
b.settings = Answer(old)
check(asks()[1].get("confirm", "").startswith(Q.format("Gemini")), "a single key, as before Bazarr 1.6")
old["translator"]["gemini_key"] = ""
b.settings = Answer(old)
check("missing" in asks()[1], "...or none")

for what, chosen, field in (
        ("Gemini without a key", {"translator_type": "gemini"}, "Gemini API keys"), ("only spaces", {"translator_type": "gemini", "gemini_keys": [" ", None]}, "Gemini API keys"),
        ("null", {"translator_type": "gemini", "gemini_keys": None}, "Gemini API keys"), ("Lingarr without an address", {"translator_type": "lingarr", "lingarr_url": ""}, "Lingarr endpoint")):
    b.settings = Answer(settings_of(**chosen))
    code, said = asks()
    check(code == 200 and list(said) == ["missing"] and f"„{field}”" in said["missing"] and "Settings, Providers, Translation" in said["missing"], f"{what}: it says where to set it -> {said}")
    got = order()
    check(got == (400, {"error": said["missing"]}, False), f"...and the server doesn't queue it, whatever the page does -> {got}")
settings.set("ui_language", "en")
b.settings = Answer(settings_of(translator_type="gemini"))
check(asks()[1]["missing"].startswith("Bazarr has no key for Gemini. ") and "“Gemini API keys”" in asks()[1]["missing"], "in English, too")
settings.set("ui_language", "pl")

# ------------------------------------------------------------------ when it can't be told, nothing is held up
gone = settings_of()
del gone["translator"]
answers = {
    "an old version without this address": Answer(status=404, text="Not found"), "a version without translators": Answer(gone),
    "one Napisync doesn't know": Answer(settings_of(translator_type="new_one")), "none chosen": Answer(settings_of(translator_type="")),
    "null chosen": Answer(settings_of(translator_type=None)), "nonsense": Answer(settings_of(translator_type=[SECRETS[1]])),
    "not a section": Answer({"translator": SECRETS[1]}), "a list": Answer([SECRETS[1]]), "nothing": Answer(status=204),
    "not JSON": Answer(text=f"<html>{SECRETS[1]}"), "an error that quotes the settings": Answer(status=500, text=json.dumps(settings_of(gemini_keys=[SECRETS[1]]))),
    "a wrong key": Answer(status=401, text=SECRETS[0]), "no answer": bazarr.httpx.ReadTimeout(f"timeout {SECRETS[0]}"), "no connection": bazarr.httpx.ConnectError("down"),
    "a failure of its own": RuntimeError(f"apikey={SECRETS[0]}")}
for what, answer in answers.items():
    b.settings = answer
    got, ordered = asks(), order()
    check(got == (200, {}) and ordered == (200, {"ok": True}, True), f"{what}: the usual question, and the order goes through -> {got}, {ordered}")

# ------------------------------------------------------------------ the secrets stay where they are
out = []
for answer in [*answers.values(), Answer(settings_of(translator_type="gemini", gemini_keys=[SECRETS[1]])), Answer(settings_of(translator_type="gemini"))]:
    b.settings = answer
    try:
        out.append(repr(bazarr.Bazarr().translator()))
    except Exception:  # noqa: BLE001
        out.append("raised " + traceback.format_exc())
    out += [c.get("/api/bazarr/translator").text, str(order()), c.get("/item/radarr/1").text, c.get("/offers/radarr/1/pol").text, c.get("/activity").text, c.get("/logs").text]
seen = {"answers and pages": " ".join(out), "the log": "\n".join(lines), "the database": stored()}
for where, text in seen.items():
    check(text and not [s for s in SECRETS if s in text] and "discord://" not in text, f"no secret of Bazarr's in {where} ({len(text)} characters)")
check(not [x for x in out if x.startswith("raised")] and "couldn't ask Bazarr which translator" in seen["the log"], "it never fails, and the log says that it couldn't ask, not why")

# ------------------------------------------------------------------ when it's asked
settings.set("dry_run", True)
b.settings, b.calls = Answer(settings_of()), []
check("confirm" in asks()[1] and [x[:2] for x in b.calls] == [("GET", "system/settings")], "reading is fine in dry run")
check(order()[0] == 400 and len(b.calls) == 1, "...ordering isn't, and Bazarr isn't bothered")
settings.set("dry_run", False)
b.calls = []
pages = [c.get("/item/radarr/1").text, c.get("/offers/radarr/1/pol").text]
check(all('data-post="/api/bazarr/translate" data-ask="/api/bazarr/translator"' in x for x in pages) and not b.calls, "both pages ask first, on a click: opening them doesn't ask Bazarr")
settings.set("bazarr_url", "")
check(asks() == (200, {}) and not b.calls, "no Bazarr: nothing to ask")
check(TestClient(app).get("/api/bazarr/translator").status_code == 401, "only for those logged in")

T.done()
