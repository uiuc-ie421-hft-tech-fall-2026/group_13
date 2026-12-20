#!/usr/bin/env bash
# Load one parsed IEX day into the REAL FIN556 OneTick server, then query it back.
#
# Context: the prof installed a licensed OneTick server on VM `fin556btvmcli`
# (see ~/Downloads/FIN556-OneTick-Installation.md). This wraps the existing
# load_iex.sh + query_back.py with the REAL server paths (the committed scripts
# were written for the old Vagrant layout at /vagrant/OMD).
#
# RUN THIS ON THE VM (fin556btvmcli), after transferring this whole dataloaders/
# dir there. See FIN556_RUN.md for the prerequisites that only the lab admin /
# `onetick` account can satisfy (DB registration + write access).
#
# Usage:  ./fin556_run.sh [DATADATE] [DATA_DIR]
#   DATADATE  yyyymmdd (default 20261103)
#   DATA_DIR  folder with <date>_{trd,prl}.csv (default: bundled AAPL sample)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"

# --- Real FIN556 server layout (override via env if the admin used other paths) ---
OT="${OT:-/onetick/Linux64bit/one_market_data/one_tick}"
export INSTALL_DIR="${INSTALL_DIR:-/onetick/Linux64bit}"
export ONE_TICK_CONFIG="${ONE_TICK_CONFIG:-/onetick/client_data/config/one_tick_config.txt}"
export LD_LIBRARY_PATH="$OT/bin:$OT/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PATH="$OT/bin:$PATH"
export DB="${DB:-IEX}"
DATADATE="${1:-20261103}"
DATA_DIR="${2:-$HERE/example_data/iex_20261103}"

echo "== sanity =="
echo "  OT               = $OT"
echo "  ONE_TICK_CONFIG  = $ONE_TICK_CONFIG"
echo "  DB               = $DB   DATADATE = $DATADATE"
[ -x "$OT/bin/ascii_loader_daily.exe" ] || { echo "!! ascii_loader_daily.exe not found under $OT/bin — check OT path / this build's loader name" >&2; exit 2; }
[ -r "$ONE_TICK_CONFIG" ] || { echo "!! cannot read $ONE_TICK_CONFIG — are you the right user?" >&2; exit 2; }

# --- format.cfg points `config=` at the OLD /vagrant path; rewrite to the local generic ---
FMT="$(mktemp /tmp/format_fin556.XXXXXX.cfg)"
trap 'rm -f "$FMT"' EXIT
sed "s#^config=.*#config=$HERE/generic#" "$HERE/format.cfg" > "$FMT"
echo "== format file (generic path fixed) =="; cat "$FMT"

# --- 1) LOAD (needs IEX db registered in the locator + a writable location; see FIN556_RUN.md) ---
echo "== loading $DB $DATADATE =="
INSTALL_DIR="$INSTALL_DIR" FORMAT="$FMT" DB="$DB" ONE_TICK_CONFIG="$ONE_TICK_CONFIG" \
  "$HERE/load_iex.sh" "$DATADATE" "$DATA_DIR"

# --- 2) QUERY BACK + validate (needs the OneTick python module `onetick.query`) ---
# order_book.py lives in backtester/; onetick.query ships with the OneTick python.
export PYTHONPATH="$HERE:$HERE/../../backtester${PYTHONPATH:+:$PYTHONPATH}"
echo "== query-back + reconcile =="
echo "   (if 'import onetick.query' fails, this build may not expose the py module —"
echo "    use the tickdb_query.exe CLI check in FIN556_RUN.md instead.)"
python3 "$HERE/query_back.py" "$DATADATE" AAPL
