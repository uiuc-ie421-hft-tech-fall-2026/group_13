#!/bin/bash
# Linux benchmark runner for the IEX parsers: the Linux counterpart of run_baseline.ps1.
# Times the parser over several runs and appends one CSV row per run.
#
#   bash run_bench.sh -e ../parsers/IEX/src/iex_parser_mt.out -i /data/slice_1gb.pcap \
#        [-s ALL|symbols.txt] [-a "--threads 8 --io mmap"] [-r 5] [-w] [-c out.csv] [-n note] [-C]
#
#   -e EXE    parser binary (iex_parser.out, iex_parser_mt.out, _native.out, _pgo.out)
#   -i PCAP   classic pcap input
#   -s SYMS   ALL (default) or a symbols file
#   -a ARGS   extra parser arguments, e.g. "--threads 8 --io read --cpus 2-11"
#   -r N      measured runs (default 5)        -w   one discarded warm-up run first
#   -c CSV    results file (default: bench_linux.csv next to this script)
#   -n NOTE   free text stored in the note column
#   -C        cold cache: drop the page cache before every run (needs root; on the target box)
#   -o DIR    output directory for the parsed CSVs (default: a temp dir; deleted afterwards)
#
# Wall time is measured outside the process (date +%s%N around it), so it includes start-up
# and exit. Peak RSS comes from GNU time if it is installed, otherwise from the parser's own
# "Peak RSS" line (iex_parser_mt only). For mmap input, RSS includes the mapped file pages.
set -u
EXE= PCAP= SYMS=ALL ARGS= RUNS=5 WARM=0 CSV="$(cd "$(dirname "$0")" && pwd)/bench_linux.csv" NOTE= COLD=0 OUTDIR=
while getopts "e:i:s:a:r:wc:n:Co:" opt; do
  case $opt in
    e) EXE=$OPTARG ;; i) PCAP=$OPTARG ;; s) SYMS=$OPTARG ;; a) ARGS=$OPTARG ;; r) RUNS=$OPTARG ;;
    w) WARM=1 ;; c) CSV=$OPTARG ;; n) NOTE=$OPTARG ;; C) COLD=1 ;; o) OUTDIR=$OPTARG ;;
    *) sed -n '2,22p' "$0"; exit 2 ;;
  esac
done
[ -x "$EXE" ] && [ -r "$PCAP" ] || { sed -n '2,22p' "$0"; exit 2; }

TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
OUT=${OUTDIR:-$TMP}
PREFIX="$OUT/bench"
INPUT_BYTES=$(stat -c %s "$PCAP")
CPU_MODEL=$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | sed 's/^ *//; s/,/ /g')
GIT_SHA=$(git -C "$(dirname "$0")" rev-parse --short HEAD 2>/dev/null || echo unknown)
[ -n "$(git -C "$(dirname "$0")" status --porcelain 2>/dev/null)" ] && GIT_SHA="$GIT_SHA+dirty"
GNU_TIME=; [ -x /usr/bin/time ] && /usr/bin/time -f %M true 2>/dev/null && GNU_TIME=/usr/bin/time
export LOG_FILE_PATH="$TMP/logfile.log"

[ -f "$CSV" ] || echo "timestamp,host,kernel,cpus,cpu_model,git_sha,exe,input,input_bytes,symbols,args,cache,run,exit_code,wall_s,parser_wall_s,peak_rss_mb,trd_rows,prl_rows,mb_per_s,note" > "$CSV"

one_run() {  # $1 = run label; prints "wall mb_s" for the summary
  rm -f "$PREFIX"*
  if [ "$COLD" = 1 ]; then
    sync; echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || { echo "  (cannot drop caches: need root; running warm)" >&2; COLD=2; }
  fi
  local t0 t1 code rss
  t0=$(date +%s%N)
  if [ -n "$GNU_TIME" ]; then
    # shellcheck disable=SC2086
    $GNU_TIME -f %M -o "$TMP/rss" "$EXE" "$PCAP" "$PREFIX" "$SYMS" $ARGS > "$TMP/stdout" 2> "$TMP/stderr"; code=$?
  else
    # shellcheck disable=SC2086
    "$EXE" "$PCAP" "$PREFIX" "$SYMS" $ARGS > "$TMP/stdout" 2> "$TMP/stderr"; code=$?
  fi
  t1=$(date +%s%N)
  local wall; wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.3f",(b-a)/1e9}')
  local pwall; pwall=$(grep -o 'Wall: [0-9.]*' "$TMP/stdout" | awk '{print $2}')
  if [ -n "$GNU_TIME" ]; then rss=$(awk '{printf "%.1f",$1/1000}' "$TMP/rss")
  else rss=$(grep -o 'Peak RSS: [0-9.]*' "$TMP/stdout" | awk '{print $3}'); fi
  local trd=0 prl=0
  [ -f "${PREFIX}_trd.csv" ] && trd=$(( $(wc -l < "${PREFIX}_trd.csv") - 1 ))
  [ -f "${PREFIX}_prl.csv" ] && prl=$(( $(wc -l < "${PREFIX}_prl.csv") - 1 ))
  local mbs; mbs=$(awk -v n="$INPUT_BYTES" -v w="$wall" 'BEGIN{printf "%.1f",(n/1e6)/w}')
  [ "$code" -ne 0 ] && { echo "  WARNING: exit $code" >&2; head -3 "$TMP/stderr" >&2; }
  if [ "$1" != warmup ]; then
    local cache=warm; [ "$COLD" = 1 ] && cache=cold
    echo "$(date -Iseconds),$(hostname),$(uname -r),$(nproc),$CPU_MODEL,$GIT_SHA,$(basename "$EXE"),$(basename "$PCAP"),$INPUT_BYTES,$(basename "$SYMS"),$ARGS,$cache,$1,$code,$wall,${pwall:-},${rss:-},$trd,$prl,$mbs,$NOTE" >> "$CSV"
  fi
  echo "$wall $mbs"
}

echo "$(basename "$EXE") $ARGS  symbols=$(basename "$SYMS")  $(basename "$PCAP")"
[ "$WARM" = 1 ] && { r=$(one_run warmup); echo "  warmup: ${r% *} s"; }
walls=()
for i in $(seq 1 "$RUNS"); do
  r=$(one_run "$i"); walls+=("${r% *}"); echo "  run $i: ${r% *} s  ${r#* } MB/s"
done
med=$(printf '%s\n' "${walls[@]}" | sort -n | awk '{a[NR]=$1} END{print a[int((NR+1)/2)]}')
echo "  median: $med s  $(awk -v n="$INPUT_BYTES" -v w="$med" 'BEGIN{printf "%.1f",(n/1e6)/w}') MB/s"
