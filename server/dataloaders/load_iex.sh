#!/usr/bin/env bash
# Load one parsed IEX day (trades + price levels) into OneTick.
#
# Prepared ahead of OneTick access (W3): run as-is once the license is installed
# and the IEX db is in the locator (see README / example_locator.server). Both
# files use the same format file; `generic` carries T and PRL type blocks keyed
# on the Tick Type column, so each file loads as its matching tick type.
#
# Usage:  ./load_iex.sh [DATADATE] [DATA_DIR]
#   DATADATE  yyyymmdd of the day to load          (default 20261103)
#   DATA_DIR  folder holding <date>_trd/prl.csv    (default: bundled sample)
# Env:    INSTALL_DIR (default /vagrant/OMD), DB (default IEX), FORMAT, ONE_TICK_CONFIG
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="${INSTALL_DIR:-/vagrant/OMD}"
DB="${DB:-IEX}"
DATADATE="${1:-20261103}"
DATA_DIR="${2:-$HERE/example_data/iex_20261103}"
FORMAT="${FORMAT:-$HERE/format.cfg}"
LOADER="$INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe"
export ONE_TICK_CONFIG="${ONE_TICK_CONFIG:-$INSTALL_DIR/client_data/config/one_tick_config.txt}"

# Prefer <date>_{trd,prl}.csv; fall back to the bundled AAPL sample slice.
TRD="$DATA_DIR/${DATADATE}_trd.csv"; [ -f "$TRD" ] || TRD="$DATA_DIR/aapl_1000_1005_trd.csv"
PRL="$DATA_DIR/${DATADATE}_prl.csv"; [ -f "$PRL" ] || PRL="$DATA_DIR/aapl_1000_1005_prl.csv"

for f in "$FORMAT" "$TRD" "$PRL"; do
  [ -e "$f" ] || { echo "missing required file: $f" >&2; exit 1; }
done
if [ ! -x "$LOADER" ]; then
  echo "OneTick loader not found at: $LOADER" >&2
  echo "  -> install OneTick (server + onetickdb.zip license) first; see README." >&2
  exit 2
fi

echo "Loading $DB for $DATADATE"
echo "  trades: $TRD"
echo "  levels: $PRL"
"$LOADER" -dbname "$DB" -datadate "$DATADATE" -format "$FORMAT" -files "$TRD"
"$LOADER" -dbname "$DB" -datadate "$DATADATE" -format "$FORMAT" -files "$PRL"
echo "Loaded. Query back + validate with:  python3 query_back.py $DATADATE AAPL"
