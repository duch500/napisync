"""Subtitles in the original language, when it isn't one of those that are checked: only a help for the others.

Run:  python -m tests.test_original
"""
import os

from tests import helpers as T
from tests.helpers import MEDIA, check, db, movie, settings
from tests.unchanged import EN, KINDS, c, film, films_so_far, found, run, texts, translated, write

from app import results, sync

settings.set("subtitle_language", "pol")
settings.set("second_language", "ger")
PL, DE = translated(EN, 5), translated(EN, 9)


def alone(**subs):
    """The same film without the English file."""
    n = film(**subs)
    run("check", n)
    return found(n)


n = film(pl=T.shifted(PL, 1.7), de=DE, en=EN)
before = texts(n)
heard, w = run("check", n)
was, without = found(n), alone(pl=T.shifted(PL, 1.7), de=DE)
check(was["pol"][0] == "out_of_sync" and was["ger"][0] == "in_sync" and was["pol"][5] and not without["pol"][5],
      f"with the English file the result is beyond doubt, without it it isn't -> {was['pol'][5]}, {without['pol'][5]}")
check(4 <= w <= 12 and abs(was["pol"][6] - 1.7) < .05, f"its words are listened to once -> {w} spots, {was['pol'][6]} s")
check(set(found(n)) == {"pol", "ger"} and not db.q("SELECT 1 FROM results WHERE lang='eng'") and texts(n) == before, "it has no result of its own, and nothing is changed")
page = c.get(f"/item/radarr/{n}").text
check('data-lang="eng"' not in page and "angielski" in page, "the page only says what the others were compared with")
check(run("check", n) == (0, 0), "nothing has changed: not measured again")
run("fix_now", n, "pol", None)
after = texts(n)
check(found(n)["pol"][0] == "fixed" and [k for k in after if after[k] != before[k]] == ["F.pl.srt"], f"the fix changes only the Polish file -> {found(n)['pol'][8]}")
write(n, "en", T.shifted(EN, .01))
check(run("check", n)[0] > 0, "another English file: measured again, the results rest on it")
os.remove(f"{MEDIA}/{n}/F.en.srt")
check(run("check", n)[0] > 0 and found(n)["pol"][0] in ("in_sync", "review") and found(n)["pol"][2] in (None, "ger"), f"the English file is gone: the others go by themselves -> {found(n)['pol']}")

# ------------------------------------------------------------------ the help is off itself
for name in KINDS:
    n = film(pl=PL, de=DE, en=KINDS[name](EN))
    before = texts(n)
    run("check", n)
    f = found(n)
    check(f["pol"][0] in ("in_sync", "review") and f["ger"][0] in ("in_sync", "review") and texts(n) == before, f"English that is \u201c{name}\u201d never makes good ones look bad -> {f['pol'][0]}, {f['ger'][0]}")
    plain = alone(pl=PL, de=DE)
    worse = [k for k in f if plain[k][0] == "in_sync" and f[k][0] != "in_sync"]
    check(not worse, f"...nor takes away a result they had without it -> {worse}, {[x[8] for x in f.values()]}")

# ------------------------------------------------------------------ when it can't help
n = film(pl=PL, de=DE)
check(run("check", n)[1] == 0, "no file in the original language: as before")
n = films_so_far() + 1000
video = T.mkv(f"{MEDIA}/{n}/F.mkv", [("fra", 1, "")])
write(n, "pl", PL)
write(n, "en", EN)
movie(n, video, original="French")
check(run("check", n)[1] == 0, "English subtitles of a French film are no original")
n = film(pl=T.shifted(PL, 1.7), en=EN)
db.x("UPDATE items SET anime=1 WHERE item_id=?", (n,))
check(run("check", n)[1] == 0, "anime: its translations don't go by the words")
settings.set("second_language", "eng")
n = film(pl=PL, en=EN)
run("check", n)
check(set(found(n)) == {"pol", "eng"} and found(n)["eng"][0] == "in_sync", "on the list: it has a result like the others")
check(sync.MEASURE and results.rows("radarr", n)["eng"]["verdict"], "...and is measured for its own sake")
T.done()
