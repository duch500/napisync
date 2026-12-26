#!/bin/sh
# Runs the test modules at the same time, one per processor core (each one uses its own temporary folders).
# Usage: PYTHON=path/to/python tools/run_tests.sh
set -u
cd "$(dirname "$0")/.." || exit 1
PYTHON="${PYTHON:-python3}"
export TZ=Europe/Warsaw
out=$(mktemp -d)
export PYTHON out
# more at once than there are cores would only measure how crowded the computer is
# the longest ones first, or they'd be waited for at the end, one at a time
long="test_app test_bazarr test_unchanged_fix test_unchanged test_sync test_measure test_parts test_many test_languages test_reference test_first test_steady"
{ for t in $long; do [ -f "tests/$t.py" ] && echo "$t"; done
  for f in tests/test_*.py; do t=$(basename "$f" .py); case " $long " in *" $t "*) ;; *) echo "$t" ;; esac; done; } | xargs -P "$(nproc 2>/dev/null || echo 4)" -I{} sh -c \
  's=$(date +%s); "$PYTHON" -m "tests.$1" >"$out/$1.log" 2>&1 </dev/null; echo $? >"$out/$1.rc"; echo $(($(date +%s) - s)) >"$out/$1.sec"' _ {}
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
