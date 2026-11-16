#!/bin/bash
# ThreadSanitizer check for the multithreaded IEX parser (iex_parser_mt). Linux only.
#
# Windows, via Docker Desktop (gcc 13 image):
#   docker run --rm --security-opt seccomp=unconfined `
#     -v C:\path\to\group_02_project-fork:/work `
#     -v C:\path\to\captures:/data:ro `
#     gcc:13 bash /work/server/tests/run_tsan.sh /data/slice_10k.pcap
#
# Linux / Vagrant VM:  bash server/tests/run_tsan.sh <small classic pcap>
#
# Why `setarch -R` (and therefore seccomp=unconfined in Docker): on 6.6+ kernels, which include
# WSL2's, gcc 13's TSan often aborts with "FATAL: ThreadSanitizer: unexpected memory mapping",
# because of high mmap randomization. setarch -R turns ASLR off for the test process, and
# Docker's default seccomp profile blocks that call.
#
# Use a small capture (about 10k packets). TSan makes the program 5-15x slower.
# Exit code 0 means no races were reported and the runs behaved as expected.

set -u
PCAP=${1:?usage: run_tsan.sh <small classic pcap>}
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/../parsers/IEX/src"
SYM="$HERE/../parsers/IEX/sym.txt"
OUT=$(mktemp -d)
export LOG_FILE_PATH="$OUT/logfile.log"
export TSAN_OPTIONS="halt_on_error=0 second_deadlock_stack=1"

cd "$SRC" || exit 2
make tsan || exit 2
TS="$SRC/iex_parser_mt_tsan.out"
NOASLR=(setarch "$(uname -m)" -R)
"${NOASLR[@]}" true 2>/dev/null || { echo "setarch -R not permitted (in Docker add --security-opt seccomp=unconfined)"; NOASLR=(); }

total=0; bad=0
check() {  # check <expected exit code> <description> <parser args...>
    local want=$1 desc=$2; shift 2
    "${NOASLR[@]}" "$TS" "$@" > "$OUT/run.out" 2> "$OUT/run.err"; local code=$?
    local races; races=$(grep -c "WARNING: ThreadSanitizer" "$OUT/run.err")
    total=$((total + 1))
    if [ "$races" -ne 0 ] || [ "$code" -ne "$want" ] || grep -q FATAL "$OUT/run.err"; then
        bad=$((bad + 1)); echo "FAIL  $desc  (exit $code, expected $want; $races TSan warnings)"; head -80 "$OUT/run.err"
    else
        echo "ok    $desc"
    fi
}

for t in 2 4 8 16; do for bb in 4194304 4096 64; do
    check 0 "ALL threads=$t batch=$bb" "$PCAP" "$OUT/o" ALL --threads "$t" --batch-bytes "$bb"
done; done
check 0 "sym.txt threads=8 batch=4096"          "$PCAP" "$OUT/o" "$SYM" --threads 8 --batch-bytes 4096
check 0 "--orig-decode threads=8 batch=4096"    "$PCAP" "$OUT/o" ALL --threads 8 --batch-bytes 4096 --orig-decode
head -c $(( $(stat -c %s "$PCAP") * 3 / 4 )) "$PCAP" > "$OUT/trunc.pcap"
check 0 "truncated input threads=8 (warns, exit 0)" "$OUT/trunc.pcap" "$OUT/o" ALL --threads 8 --batch-bytes 4096

rm -f "$TS"; rm -rf "$OUT"
echo "TSan: $((total - bad))/$total runs clean"
[ "$bad" -eq 0 ]
