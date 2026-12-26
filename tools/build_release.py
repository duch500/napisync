"""Builds dist/napisync-<version>.tar.gz from the last commit, after the tests pass.

Usage: python3 tools/build_release.py        (Linux with ffmpeg and espeak-ng; PYTHON=... picks the interpreter for tests)

Files come from git, never from the working folder, and only from the list below. The same commit always gives the same
archive, byte for byte.
"""
import gzip
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED = ("app/", "docker/", "docs/", "Dockerfile", "docker-compose.yml", "docker-compose.build.yml", ".dockerignore", ".env.example",
           "requirements.txt", "LICENSE", "THIRD-PARTY.md", "README.md", "README.pl.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md")
FORBIDDEN = re.compile(r"(^|/)(\.env(?!\.example$).*|\.git|testdata|__pycache__|\.?cache|node_modules|data|config|"
                       r"(CLAUDE|SPEC|ETAPY|WDROZENIE)\.md|(audyt|audit|raport)[^/]*|id_[a-z0-9]+|[^/]*(credential|secret)[^/]*\.\w+|[^/]*\.(db|db-wal|db-shm|sqlite3?|pyc|pem|key|mkv|mp4|srt))(/|$)",
                       re.I)


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True).stdout


def pick(paths):
    """The allowed ones; stops if any of them must never leave this computer."""
    out = [p for p in paths if any(p == a or (a.endswith("/") and p.startswith(a)) for a in ALLOWED)]
    bad = [p for p in out if FORBIDDEN.search(p)]
    if bad:
        raise SystemExit(f"Stopped: forbidden files in the package: {', '.join(bad)}")
    missing = [a for a in ALLOWED if not any(p == a or p.startswith(a) for p in out)]
    if missing:
        raise SystemExit(f"Stopped: files are missing: {', '.join(missing)}")
    return sorted(out)


def build(version):
    modes = {}
    for line in git("ls-tree", "-r", "HEAD").decode().splitlines():
        meta, path = line.split("\t", 1)
        modes[path] = meta.split()[0]
    when = int(git("log", "-1", "--format=%ct"))
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in pick(modes):
            if modes[path] not in ("100644", "100755"):
                raise SystemExit(f"Stopped: {path} isn't an ordinary file")
            data = git("show", f"HEAD:{path}")
            if b"\r\n" in data and b"\0" not in data:
                raise SystemExit(f"Stopped: {path} has Windows line endings")
            info = tarfile.TarInfo(f"{version}/{path}")
            info.size, info.mtime, info.mode = len(data), when, int(modes[path][-3:], 8)
            tar.addfile(info, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=when, filename="") as z:
        z.write(raw.getvalue())
    return out.getvalue()


def main():
    if git("status", "--porcelain"):
        raise SystemExit("Stopped: there are uncommitted changes. The package is made only from a commit.")
    version = re.search(r'__version__ = "([\w.]+)"', git("show", "HEAD:app/main.py").decode()).group(1)
    if f"napisync:{version}" not in git("show", "HEAD:docker-compose.yml").decode():
        raise SystemExit(f"Stopped: docker-compose.yml doesn't have version {version}")
    if subprocess.run(["sh", os.path.join(ROOT, "tools", "run_tests.sh")], check=False).returncode:
        raise SystemExit("Stopped: the tests failed.")
    data = build(version)
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    path = os.path.join(ROOT, "dist", f"napisync-{version}.tar.gz")
    with open(path, "wb") as f:
        f.write(data)
    print(f"{path}\nSHA-256: {hashlib.sha256(data).hexdigest()}\ncommit: {git('rev-parse', 'HEAD').decode().strip()}")


if __name__ == "__main__":
    sys.exit(main())
