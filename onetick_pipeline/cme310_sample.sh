#!/usr/bin/env bash
# Bounded FIN556 probe. No database writes. Run in the VM with bash.
set -eu
umask 077
cd "/student_work/$(id -un)"
work=$(mktemp -d "$PWD/es310-XXXXXXXX")
cd "$work"
export TMPDIR="$work"
printf 'Sample folder %s\n' "$work"
src=/db_pcaps/glbx_pcaps/20250430/dc3-glbx-a-20250430T140000.pcap.zst
ot=/onetick/Linux64bit/one_market_data/one_tick
# config.xml 310IA. The first tcpdump stops early, closing zstd's pipe.
filter='udp dst port 14310 and dst host 224.0.31.1'
reader=(tcpdump --time-stamp-precision=nano -r -)
zstd -dc "$src" | "${reader[@]}" -c 100000 -w - | "${reader[@]}" -w - "$filter" > feed310IA.pcap
status=("${PIPESTATUS[@]}")
[[ ${status[1]} == 0 && ${status[2]} == 0 ]]
set -o pipefail
count=$(tcpdump -nn -r feed310IA.pcap "$filter" | wc -l)
other=$(tcpdump -nn -r feed310IA.pcap "not ($filter)" | wc -l)
printf '310IA packets %s, unexpected packets %s\n' "$count" "$other"
[[ $count == 1034 && $other == 0 ]]
export ONE_TICK_CONFIG=/onetick/client_data/config/one_tick_config.txt
LD_LIBRARY_PATH="$ot/bin:$ot/lib" "$ot/bin/cme_mdp_pcap_analyze.exe" -input_files feed310IA.pcap -input_file_format pcap > native.txt
grep -Fx "num msgs in file: $count" native.txt
tail -2 native.txt
