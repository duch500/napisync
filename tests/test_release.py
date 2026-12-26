"""What may go into a release package.

Run:  python -m tests.test_release
"""
import sys

from tools import build_release as B

fine = ["app/main.py", "app/static/app.js", "docker/entrypoint.sh", "docs/INSTALACJA.md", "Dockerfile", "docker-compose.yml",
        "docker-compose.build.yml", ".dockerignore", ".env.example", "requirements.txt", "LICENSE", "THIRD-PARTY.md", "README.md", "README.pl.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md"]
bad = 0


def check(cond, msg):
    global bad
    print(("PASS " if cond else "FAIL ") + msg)
    bad += not cond


def stops(paths):
    try:
        B.pick(paths)
    except SystemExit:
        return True
    return False


check(B.pick(fine) == sorted(fine), "the listed files go in, .env.example included")
check(B.pick([*fine, "tests/test_app.py", "CLAUDE.md", ".env", ".github/x.yml"]) == sorted(fine), "anything not listed stays out")
leaks = ["app/.env", "docs/.env.local", "app/subarr.db", "app/subarr.db-wal", "app/__pycache__/main.cpython-312.pyc", "docs/testdata/a.txt",
         "app/.git/config", "docs/SPEC.md", "app/server.key", "docs/film.srt", "app/.cache/x",
         "docs/AUDYT.md", "docs/audit-report.txt", "app/id_rsa", "app/credentials.json"]
got_in = [p for p in leaks if not stops([*fine, p])]
check(not got_in, f"a forbidden file inside a listed folder stops the build -> {got_in}")
check(stops(fine[1:-1]), "a missing file stops it too")
sys.exit(1 if bad else 0)
