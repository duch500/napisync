#!/bin/sh
# Runs every test module at the same time (each one uses its own temporary folders).
# Usage: PYTHON=path/to/python tools/run_tests.sh
set -u
cd "$(dirname "$0")/.." || exit 1
PYTHON="${PYTHON:-python3}"
export TZ=Europe/Warsaw
out=$(mktemp -d)
for f in tests/test_*.py; do
  t=$(basename "$f" .py)
  ( s=$(date +%s); "$PYTHON" -m "tests.$t" >"$out/$t.log" 2>&1; echo $? >"$out/$t.rc"; echo $(($(date +%s) - s)) >"$out/$t.sec" ) &
done
wait
bad=0
for f in tests/test_*.py; do
  t=$(basename "$f" .py)
  rc=$(cat "$out/$t.rc")
  n=$(grep -cE '^\[?PASS' "$out/$t.log")
  if [ "$rc" = 0 ]; then echo "OK    $t ($n checks, $(cat "$out/$t.sec") s)"; grep '^KNOWN' "$out/$t.log" || true; else
    bad=1; echo "FAIL  $t (exit $rc)"; grep -E '^\[?FAIL' "$out/$t.log" || true; tail -n 25 "$out/$t.log"
  fi
done
rm -rf "$out"
exit $bad
