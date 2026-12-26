"""“Fix” goes by the last measurement when nothing has changed since, and writes the same files as after measuring again.

Run:  python -m tests.test_unchanged_fix
"""
import random

from tests import helpers as T
from tests.helpers import MEDIA, check, db, engine
from tests.unchanged import EN, KINDS, film, found, run, same_lines, texts, translated, write

from app import results, sync

rnd = random.Random(3)

# ------------------------------------------------------------------ fixing
differ, listened = [], [0, 0]
for e in KINDS:
    for how in ("same", "own"):
        for lang in rnd.sample((None, "pol", "eng"), 1 if KINDS[e] in (KINDS["right"], KINDS["another film"]) else 2):
            base = KINDS[e](EN)
            pl = same_lines(base) if how == "same" else KINDS[rnd.choice(list(KINDS))](translated(EN))
            ends = []
            for quick in (True, False):
                n = film(en=base, pl=pl)
                run("check", n)
                if not quick:
                    results.forget("radarr", file_ids=[n])
                sure = rnd.random() < .5 if quick else sure
                listened[not quick] += run("fix_now", n, lang, None, sure)[0]
                ends.append((texts(n), {k: x[:8] for k, x in found(n).items()}, [x[8].split("(")[0] for x in found(n).values()]))
            if ends[0] != ends[1]:
                differ.append((e, how, lang, sure, [x[1:] for x in ends]))
check(not differ, f"“Fix” with what's known writes the same files as after measuring again -> {differ[:2]}")
check(listened[0] < listened[1] * .75, f"...with less listening: {listened[0]} spots instead of {listened[1]}")

n = film(en=T.shifted(EN, 0, 24 / 23.976), pl=T.shifted(translated(EN), 1.7))
run("check", n)
run("fix_now", n, "eng", None)
check(found(n)["eng"][0] == "fixed" and found(n)["pol"][0] == "out_of_sync", f"one language fixed -> {found(n)}")
had = results.rows("radarr", n)["eng"]
run("fix_now", n, "pol", None)
now = results.rows("radarr", n)
check(now["pol"]["status"] == "fixed" and {k: now["eng"][k] for k in ("status", "detail", "last_check")} == {k: had[k] for k in ("status", "detail", "last_check")},
      "fixing the other one later doesn't question the first fix again")
write(n, "pl", translated(EN, 8))
listened, w = run("check", n)
check(w == 0 and listened > 0 and found(n)["eng"][0] == "fixed" and found(n)["pol"][0] == "in_sync" and "Agrees" in found(n)["pol"][8], f"new Polish ones are compared with the fixed English ones -> {found(n)}")
write(n, "pl", same_lines(T.shifted(EN, .01)))
with open(f"{MEDIA}/{n}/F.en.srt", encoding="utf-8") as f:
    fixed = f.read()
run("check", n)
check(found(n)["pol"][0] == "in_sync", f"...also those with the very times of the fixed ones -> {found(n)['pol']}")

n = film(en=T.shifted(EN, 1.7), pl=translated(EN))
run("check", n)
write(n, "en", T.shifted(EN, 1.9))
run("fix_now", n, "eng", None)
check(found(n)["eng"][0] == "fixed" and abs(found(n)["eng"][6] - 1.9) < .05, "changed since the check: measured before it's fixed")
real, sync.verify = sync.verify, lambda clip, sub, *a, **k: {"kind": "unclear", "detail": "no", "windows": []}
n = film(en=T.shifted(EN, 1.7), pl=same_lines(T.shifted(EN, 1.7)))
run("check", n)
run("fix_now", n, None, None)
a = found(n)
check([x[0] for x in a.values()] == ["out_of_sync"] * 2 and all((db.jload(r["verdict"], {})).get("refused") for r in results.rows("radarr", n).values()), f"a fix that's refused, with those that have the same times -> {a}")
sync.verify = real
_, w = run("fix_now", n, "eng", None)
check(found(n)["eng"][0] == "fixed" and w > 10, "tried again: measured from the start")
T.done()
