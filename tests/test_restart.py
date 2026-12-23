"""What a restart remembers. Every step is a process of its own on the same data; the first is killed in the middle of a check,
like a container whose host lost power.

Run:  python -m tests.test_restart
"""
import json
import os
import subprocess
import sys
import tempfile

STEP = sys.argv[1] if len(sys.argv) > 1 else ""
FILMS = 4


def step():
    """One life of the service: scan, then check what the scan queued. Prints what it listened to and what it knows."""
    from tests import helpers as T
    from tests.helpers import MEDIA, db, engine, settings

    from app import arr, results

    settings.set("check_hours", "")
    settings.set("quiet_hours", "")
    settings.set("subtitle_language", "pol")
    settings.set("second_language", "")
    cues = T.talk(600)
    speech = T.Speech(cues).install(600)

    class Radarr:
        configured = True

        def tags(self):
            return []

        def items(self):
            return [{"id": n, "title": f"Film {n}", "path": f"{MEDIA}/movies/Film {n}", "hasFile": True,
                     "originalLanguage": {"name": "English"}} for n in range(1, FILMS + 1)]

        def files(self, n):
            return [{"id": n, "path": f"{MEDIA}/movies/Film {n}/F.mkv", "size": 1}]

    arr.client = lambda app, *a: Radarr()
    arr.configured_apps = lambda: ["radarr"]
    if STEP == "killed":
        for n in range(1, FILMS + 1):
            T.mkv(f"{MEDIA}/movies/Film {n}/F.mkv", [("eng", 1, "")])
            T.write(f"{MEDIA}/movies/Film {n}/F.pl.srt", cues)
        engine.sync_library("radarr", touch=False)
        db.x("UPDATE items SET enabled=1")
    if STEP == "changed":
        T.write(f"{MEDIA}/movies/Film 2/F.pl.srt", T.shifted(cues, 3))

    checked = []
    engine.enqueue("full_scan")
    while job := engine.take():
        if job[0] == "check":
            checked.append(job[2])
            if STEP == "killed" and len(checked) == 3:
                hear = speech.vad

                def dies(*a, **k):
                    hear(*a, **k)
                    print(json.dumps({"checked": checked}), flush=True)
                    os._exit(137)
                T.asr.backend.vad = dies
        engine.run_job(job)
    print(json.dumps({"checked": checked, "listened": len(speech.used),
                      "status": {n: results.rows("radarr", n)["pol"]["status"] for n in range(1, FILMS + 1)}}), flush=True)


def main():
    env = {**os.environ, "NAPISYNC_TEST_CFG": tempfile.mkdtemp(prefix="napisync-cfg-"),
           "NAPISYNC_TEST_MEDIA": tempfile.mkdtemp(prefix="napisync-media-")}

    def life(name):
        p = subprocess.run([sys.executable, "-m", "tests.test_restart", name], env=env, capture_output=True, text=True, timeout=300)
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
        if not lines:
            print(p.stdout[-1500:], p.stderr[-3000:])
            return p.returncode, {"checked": None, "listened": None, "status": {}}
        return p.returncode, json.loads(lines[-1])

    failures = 0

    def check(cond, msg):
        nonlocal failures
        print(("PASS " if cond else "FAIL ") + msg, flush=True)
        failures += not cond

    code, first = life("killed")
    check(code == 137 and len(first["checked"] or ()) == 3, f"killed while the third of {FILMS} films was being checked -> {code}, {first}")
    done = set((first["checked"] or [])[:2])
    code, second = life("again")
    check(code == 0 and set(second["checked"] or ()) == set(range(1, FILMS + 1)) - done,
          f"after the restart only the interrupted one and the ones not reached are checked -> {second['checked']}, done before: {done}")
    check(set(second["status"].values()) == {"in_sync"}, f"...and every film has its result -> {second['status']}")
    code, third = life("quiet")
    check(code == 0 and third["checked"] == [] and third["listened"] == 0 and third["status"] == second["status"],
          f"another restart: nothing is measured again, all results are there -> {third}")
    code, fourth = life("changed")
    check(code == 0 and fourth["checked"] == [2] and fourth["status"].get("2") == "out_of_sync",
          f"subtitles changed while the service was off: only that film is checked -> {fourth}")
    print("ALL PASSED" if not failures else f"{failures} FAILED")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    step() if STEP else main()
