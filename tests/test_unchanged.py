"""What hasn't changed isn't measured again, and the results are the same as if it had been.

Run:  python -m tests.test_unchanged
"""
import hashlib
import inspect
import json
import os
import random

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine, settings
from tests.unchanged import EN, OTHER, H, KINDS, c, film, found, hear, run, same_lines, scratch, translated, words, write

from app import asr, content, results, sync

# ------------------------------------------------------------------ nothing has changed
n = film(en=EN, pl=translated(EN))
heard, w = run("check", n)
was = found(n)
check(was["eng"][0] == was["pol"][0] == "in_sync" and heard > 8 and w >= 5, f"measured once -> {heard} spots, {w} with words")
check(run("check", n) == (0, 0) and found(n) == was, "checked again: nothing is listened to, the result stays")
os.utime(f"{MEDIA}/{n}/F.mkv", (1, 1))
check(run("check", n)[0] == heard and found(n) == was, "the film was replaced: measured from the start")
T.write(f"{MEDIA}/{n}/F.de.srt", OTHER)
check(run("check", n) == (0, 0) and found(n) == was and results.rows("radarr", n)["pol"]["sig"] == T.engine_mod.local_sig(f"{MEDIA}/{n}/F.mkv"),
      "a file in a language nobody checks is no reason to measure, and the next scan knows it")

# ------------------------------------------------------------------ the way of measuring has changed
for key, value in (("accept_late", 0.25), ("check_clips", 6), ("check_model", "base"), ("assume_untagged_sidecar", False), ("trust_disc_subs", False)):
    old = settings.get(key)
    settings.set(key, value)
    check(run("check", n)[0] > 5, f"another {key}: measured again")
    settings.set(key, old)
    run("check", n)
settings.set("home_language", "eng")
run("check", n)
check(found(n)["eng"][0] == "na", "another language that needs no subtitles: seen at once")
settings.set("home_language", "pol")
run("check", n)
sync.MEASURE += 1
check(run("check", n)[0] == heard, "a new version that measures in another way: measured again")
sync.MEASURE -= 1
run("check", n)

# an update measures again only what it could see in another way
now_, asis = sync.MEASURE, {}
for old in (1, 2):
    sync.MEASURE = old
    fine, off = film(en=EN, pl=translated(EN)), film(en=EN, pl=translated(T.shifted(EN, 2.0)))
    odd = film(en=EN, pl=translated(EN))
    for k in (fine, off, odd):
        run("check", k)
    r = results.rows("radarr", odd)["pol"]
    results.put("radarr", odd, "pol", status="review", verdict=json.dumps({**json.loads(r["verdict"]), "kind": "review"}))
    sync.MEASURE = now_
    asis = found(fine), found(off)
    check(run("check", fine) == run("check", off) == (0, 0) and (found(fine), found(off)) == asis, f"measured in way {old}, in sync or evenly late: that still holds, nothing is listened to")
    n_, w = run("check", odd)
    check((n_ > 0 and w == 0) if old == 1 else n_ == 0, f"...one left to you: {'measured again, the good one beside it is not' if old == 1 else 'nothing new there, either'} -> {n_}, {w}")
db.x("UPDATE items SET meta=? WHERE item_id=?", (json.dumps({"original_language": "French"}), n))
was = found(n)
run("check", n)
check(found(n) != was, "Radarr names another original language: looked at again")

# ------------------------------------------------------------------ what you ask for is always measured
n = film(en=EN, pl=translated(EN))
run("check", n)
s = hear()
c.post("/api/files/check", headers=H, json={"app": "radarr", "ids": [n]})
T.drain()
check(len(s.used) == heard and words[0] >= 5, f"“Check” at a file measures all of it -> {len(s.used)}")
for status in ("error", "unchecked"):
    results.change("radarr", n, "pol", status=status)
    listened, w = run("check", n)
    check(listened > 0 and w == 0, f"no result ({status}): that language is measured, the other one isn't")
settings.set("auto_fix", True)
n = film(en=T.shifted(EN, 2.0), pl=same_lines(T.shifted(EN, 2.0)))
settings.set("dry_run", True)
run("check", n)
check(found(n)["eng"][0] == "out_of_sync" and run("check", n) == (0, 0), "a dry run changes nothing, so there's nothing to do again")
settings.set("dry_run", False)
check(run("check", n)[0] > 0 and found(n)["eng"][0] == "fixed", f"now it may fix without asking: an old result doesn't stand in the way -> {found(n)['eng'][0]}, {found(n)['pol'][0]}")
check(run("check", n) == (0, 0), "...and what's fixed stays fixed")
settings.set("auto_fix", False)

# ------------------------------------------------------------------ only one language has changed: the same results as from scratch
rnd = random.Random(3)


saved, differ = [0, 0], []
pairs = [(e, p) for i, e in enumerate(KINDS) for j, p in enumerate(KINDS) if (i + j) % 2 == 0]        # all 64 gave the same, too
for e, p in pairs:
    base = KINDS[e](EN)
    n = film(en=base, pl=translated(EN))
    run("check", n)
    mine = same_lines(base) if rnd.random() < .25 else KINDS[p](translated(EN, rnd.randrange(99)))
    write(n, "pl", mine)
    quick = run("check", n)
    one = found(n)
    full = scratch(n)
    two = found(n)
    saved[0] += quick[1]
    saved[1] += full[1]
    if one != two:
        differ.append((e, p, {k: (one[k], two[k]) for k in one if one[k] != two[k]}))
check(not differ, f"new Polish subtitles, {len(pairs)} cases: the same result as when everything is measured -> {differ[:2]}")
check(saved[0] < saved[1] / 2, f"...with less listening to words: {saved[0]} spots instead of {saved[1]}")
n = film(en=EN, pl=translated(EN))
run("check", n)
write(n, "en", T.shifted(EN, 2))
listened, w = run("check", n)
check(listened == scratch(n)[0] and found(n)["eng"][0] == "out_of_sync", "new English ones: both are measured, because the Polish result rests on them")

# ------------------------------------------------------------------ your own verdict and your own shift
n = film(en=EN, pl=T.shifted(translated(EN), .45))
run("check", n)
c.post("/api/rate/good", headers=H, json={"app": "radarr", "file_id": n, "lang": "pol"})
T.drain()
check(run("check", n) == (0, 0) and results.judged(results.rows("radarr", n)["pol"]), "what you rated stays")
sha = None
n = film(en=EN, pl=T.shifted(translated(EN), .45))
run("check", n)
engine.enqueue("adjust", "radarr", n, "pol", 0, -.4, 0, -.4, sha)
T.drain()
check(found(n)["pol"][0] == "fixed" and run("check", n) == (0, 0) and found(n)["pol"][0] == "fixed", "so does what you shifted by hand")

# ------------------------------------------------------------------ "Check everything", a season, from scratch
db.x("DELETE FROM files")
db.x("DELETE FROM items")
db.x("DELETE FROM results")
db.x("INSERT INTO items (app, item_id, title, sort_title, path, meta, enabled) VALUES ('sonarr', 1, 'Show', 'show', ?, ?, 0)", (f"{MEDIA}/show", json.dumps({"original_language": "English"})))
for e in range(1, 7):
    video = T.mkv(f"{MEDIA}/show/E{e}.mkv", [("eng", 1, "")])
    T.write(f"{MEDIA}/show/E{e}.en.srt", EN)
    T.write(f"{MEDIA}/show/E{e}.pl.srt", translated(EN))
    db.x("INSERT INTO files (app, file_id, item_id, season, episode, label, path) VALUES ('sonarr', ?, 1, ?, ?, ?, ?)", (e, (e - 1) // 3 + 1, e, f"E{e}", video))
engine.sync_files = lambda *a, **k: None
ran = []
measure = engine.measure_file


def noted(app_, fid, *a):
    ran.append(fid)
    return measure(app_, fid, *a)


engine.measure_file = noted


def press(**body):
    ran.clear()
    s = hear()
    r = c.post("/api/items/check", headers=H, json={"app": "sonarr", "ids": [1], **body})
    assert r.status_code == 200, r.text
    T.drain()
    return sorted(ran), len(s.used)


check(press(season=1)[0] == [1, 2, 3], "a season")
check(press()[0] == [4, 5, 6], "everything: the season measured a moment ago is left out")
page = c.get("/item/sonarr/1").text
check(press() == ([], 0) and engine.surveyed["sonarr", 1]["same"] == 6, "nothing has changed: nothing to do")
page = c.get("/item/sonarr/1").text
check("niemierzone ponownie: 6 z 6" in page and "Sprawdź od nowa" in page, "...and the page says so")
T.write(f"{MEDIA}/show/E5.pl.srt", translated(EN, 9))
check(press()[0] == [5], "one file with new subtitles: only that one")
db.x("UPDATE files SET cc_sig=NULL WHERE file_id=2")
check(press() == ([2], 0), "a film nobody has looked for CC in yet: only that is done")
check(engine.eta._spread([("urgent", [(1, ("survey_now", "sonarr", 1))], 1)] + [(x, [], 0) for x in engine.LANES[1:]], None)["many"] == [], "the forecast doesn't count what will be left out")
got = press(fresh=True, season=2)
check(got[0] == [4, 5, 6] and got[1] >= 3 * 8, f"from scratch: all of the season -> {got}")
check(press(fresh=True)[0] == [1, 2, 3, 4, 5, 6], "from scratch: everything")
for bad in ({"season": "1"}, {"season": True}, {"season": "1 OR 1"}):
    r = c.post("/api/items/check", headers=H, json={"app": "sonarr", "ids": [1], **bad})
    check(r.status_code == 400, f"nonsense -> {r.status_code}")
engine.cancel()
engine.enqueue("survey_now", "sonarr", 1, 2, True)
engine.keep_checks(force=True)
engine.lanes["urgent"].clear()
engine.pending.clear()
engine.take_up_again()
check(engine.take() == ("survey_now", "sonarr", 1, 2, True), "“from scratch” survives a restart as it was")

# ------------------------------------------------------------------ the way of measuring has a number
# If this fails you changed code that measures. Could the same files now get another result? Then raise sync.MEASURE, or old results
# would be taken for new ones. If they couldn't (a comment, a new name), only put the new checksum here.
E_ = T.engine_mod.Engine
CODE = [inspect.getsource(x) for x in (sync, content, asr.WhisperBackend.transcribe, E_.choose, E_.reference_audio, E_.not_applicable, E_.check_plan,
                                       E_.quick_check, E_.compare_languages, E_.heard_there, E_.whose, E_.blame, E_.run_check, E_.check_picture, E_.hear_original, E_.settle)]
NOTED = (4, "dbfb0d59ba00")   # 1.3: TinyASR can listen instead (chosen by hand); Whisper measures as before
now = (sync.MEASURE, hashlib.sha1("".join(CODE).replace("\r\n", "\n").encode()).hexdigest()[:12])
check(now == NOTED, f"the number of the way of measuring goes with the code -> {now}, noted here: {NOTED}")
T.done()
