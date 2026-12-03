#!/bin/bash
# End-to-end check of iex_parser_mt output against the team's downstream tools.
#
#   bash server/tests/integration_check.sh <full-day classic pcap> [parser binary]
#
# Steps (AAPL, full day, as the teammates' reports use):
#   1. iex_parser_mt parses the capture with an AAPL symbol filter
#   2. server/tests/validate_output.py checks the CSVs
#   3. Asher's tools/csv_to_text_tick.py (branch w2/backtester) converts them to Strategy Studio
#      text ticks; the tick sequence numbers must be strictly increasing
#   4. Xinning's harness (branch xinning/week2-strategy-prototype): validate_order_book.py,
#      run_backtest.py --mode full --depth 5 and her unit tests. Her committed reports are
#      compared field by field (except source paths and timings), and the CSV reports byte by byte.
#
# The teammates' code is taken from the remote branches with `git archive` into a temp
# directory; nothing in the working tree changes. Run `git fetch` first to test their latest.
# Works in Git Bash (Windows) and on Linux. Needs python (3.10+) on PATH.
# Exit code 0 = every step passed.
set -u
PCAP=${1:?usage: integration_check.sh <full-day pcap> [iex_parser_mt binary]}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
EXE=${2:-}
if [ -z "$EXE" ]; then
  for c in "$REPO/server/parsers/IEX/src/iex_parser_mt.exe" "$REPO/server/parsers/IEX/src/iex_parser_mt.out"; do
    [ -x "$c" ] && EXE=$c && break
  done
fi
[ -x "$EXE" ] || { echo "parser binary not found; build it (make mt) or pass it as the 2nd argument"; exit 2; }
PY=$(command -v python3 || command -v python)
# On Linux, python3 can be a Windows-only stub inside WSL; check that it runs
"$PY" -c "import sys; assert sys.version_info >= (3, 10)" 2>/dev/null || { echo "need python 3.10+"; exit 2; }

ASHER_REF=origin/w2/backtester
XINNING_REF=origin/xinning/week2-strategy-prototype
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
fail=0
step() { echo; echo "=== $*"; }
native() { if command -v cygpath >/dev/null; then cygpath -w "$1"; else echo "$1"; fi; }   # path for Windows python

mkdir -p "$TMP/asher" "$TMP/xinning" "$TMP/run"
git -C "$REPO" archive "$ASHER_REF" | tar -x -C "$TMP/asher" || { echo "cannot read $ASHER_REF (git fetch?)"; exit 2; }
git -C "$REPO" archive "$XINNING_REF" | tar -x -C "$TMP/xinning" || { echo "cannot read $XINNING_REF (git fetch?)"; exit 2; }
X="$TMP/xinning/strategystudio/python_harness"
RUN="$TMP/run"
printf 'AAPL\n' > "$RUN/aapl.txt"
export LOG_FILE_PATH="$RUN/logfile.log"

step "1. iex_parser_mt, AAPL ($(basename "$PCAP"))"
"$EXE" "$PCAP" "$RUN/aapl" "$RUN/aapl.txt" | grep -E "rows:|Wall:" || fail=1

step "2. validate_output.py"
"$PY" "$(native "$HERE/validate_output.py")" "$(native "$RUN/aapl")" | tail -1 || fail=1
"$PY" "$(native "$HERE/validate_output.py")" "$(native "$RUN/aapl")" > /dev/null || fail=1

step "3. Asher: csv_to_text_tick.py ($ASHER_REF)"
"$PY" "$(native "$TMP/asher/tools/csv_to_text_tick.py")" "$(native "$RUN/aapl_trd.csv")" "$(native "$RUN/aapl_prl.csv")" "$(native "$RUN/ticks.txt")" || fail=1
bad=$(awk -F, 'NR>1 && $3<=p {b++} {p=$3} END{print b+0}' "$RUN/ticks.txt")
echo "tick sequence numbers out of order: $bad"; [ "$bad" = 0 ] || fail=1

step "4. Xinning: order-book validation, replay, unit tests ($XINNING_REF)"
( cd "$X" && "$PY" validate_order_book.py --book "$(native "$RUN/aapl_prl.csv")" --output "$(native "$RUN/book_validation.json")" \
      --anomalies "$(native "$RUN/book_anomalies.csv")" > /dev/null ) || fail=1
( cd "$X" && "$PY" run_backtest.py --trades "$(native "$RUN/aapl_trd.csv")" --book "$(native "$RUN/aapl_prl.csv")" \
      --summary "$(native "$RUN/replay_summary.json")" --quotes-output "$(native "$RUN/quote_intents.csv")" --mode full --depth 5 > /dev/null ) || fail=1
( cd "$X" && "$PY" -m unittest discover -s tests 2>&1 | tail -1 ) || fail=1
"$PY" - "$(native "$X/reports")" "$(native "$RUN")" <<'PYEOF' || fail=1
import json, os, sys
theirs, ours = sys.argv[1], sys.argv[2]
SKIP = ("source", "elapsed_seconds", "events_per_second")
def flat(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items(): yield from flat(v, f"{p}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from flat(v, f"{p}[{i}]")
    else: yield p, o
bad = 0
for a, b in (("20261103_order_book_validation.json", "book_validation.json"),
             ("20261103_replay_summary.json", "replay_summary.json")):
    t = dict(flat(json.load(open(os.path.join(theirs, a))))); o = dict(flat(json.load(open(os.path.join(ours, b)))))
    keys = sorted(k for k in t.keys() | o.keys() if not any(s in k for s in SKIP))
    diff = [k for k in keys if t.get(k) != o.get(k)]
    print(f"{a}: {len(keys)} fields compared, {len(diff)} differ, status {o.get('.status')}")
    for k in diff[:10]: print(f"   {k}: committed={t.get(k)!r} now={o.get(k)!r}")
    bad += len(diff) + (o.get(".status") != "PASS")
for a, b in (("20261103_quote_intents.csv", "quote_intents.csv"), ("20261103_order_book_anomalies.csv", "book_anomalies.csv")):
    norm = lambda p: open(p, "rb").read().replace(b"\r\n", b"\n")
    same = norm(os.path.join(theirs, a)) == norm(os.path.join(ours, b))
    print(f"{a}: {'identical' if same else 'DIFFERS'}")
    bad += not same
sys.exit(1 if bad else 0)
PYEOF

echo
if [ "$fail" = 0 ]; then echo "INTEGRATION CHECK: PASS"; else echo "INTEGRATION CHECK: FAIL"; fi
exit $fail
