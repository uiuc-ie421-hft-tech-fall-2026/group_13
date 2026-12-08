"""Virtual feed FS, piece #2: CME/Databento symbology (instrument_id -> symbol).

A CME tick carries a numeric ``instrument_id``, NOT the human symbol; the
``instrument_id -> symbol`` map lives in separate daily *definition records*. The
virtual FS needs that map to route each tick to the right per-symbol virtual file.
(IEX needs none of this -- the symbol is on every IEX tick.)

This builds the map from a Databento **definitions export** -- the CSV/JSON form of
the `definition` schema, whose rows carry `instrument_id` and `raw_symbol`. Parsing
the raw **DBN binary** is deferred until we have real CME data from Will's
CME/NASDAQ lane; the ``SymbologyMap`` interface below does not change when that
loader is added, so the rest of the virtual FS is unaffected.

Scope: self-contained utility -- it does NOT touch the parser. It is shared infra
Will's CME lane can reuse. The CSV path is validated here only against a synthetic
fixture; validate against real Databento definitions once that data lands.
"""
from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping


def _parse_json_records(text: str) -> list:
    """Parse a definitions JSON blob into a list of record objects, accepting a JSON
    array, a single object, or JSON Lines (Databento's usual export: one JSON object
    per line). Returns [] for empty input."""
    s = text.strip()
    if not s:
        return []
    if s[0] == "[":
        data = json.loads(s)
        return data if isinstance(data, list) else [data]
    try:                                   # a single (possibly multi-line) object
        obj = json.loads(s)
        return obj if isinstance(obj, list) else [obj]
    except json.JSONDecodeError:           # fall back to JSON Lines
        return [json.loads(ln) for ln in s.splitlines() if ln.strip()]


class SymbologyMap:
    """An ``instrument_id -> symbol`` lookup for one trading day.

    Symbology can change day to day, so one map represents one day's definitions;
    the caller loads the right day. Later ids for the same symbol are fine; a
    repeated instrument_id keeps the last definition seen (a warning case, not an
    error -- within one clean day's definitions each id appears once).
    """

    def __init__(self, mapping: Mapping[int, str] | None = None):
        self._id2sym: dict[int, str] = {int(k): str(v) for k, v in (mapping or {}).items()}

    # ---- lookups ----
    def symbol(self, instrument_id: int) -> str | None:
        return self._id2sym.get(int(instrument_id))

    def symbols(self) -> set[str]:
        return set(self._id2sym.values())

    def instrument_ids(self) -> set[int]:
        return set(self._id2sym.keys())

    def ids_for(self, symbol: str) -> set[int]:
        """Every instrument_id that maps to `symbol` (a symbol can be re-listed)."""
        return {i for i, s in self._id2sym.items() if s == symbol}

    def __len__(self) -> int:
        return len(self._id2sym)

    def __contains__(self, instrument_id) -> bool:
        return int(instrument_id) in self._id2sym

    # ---- builders ----
    @classmethod
    def from_rows(cls, rows: Iterable[Mapping], id_field: str = "instrument_id",
                  sym_field: str = "raw_symbol") -> "SymbologyMap":
        """Build from definition rows (any iterable of mappings). Rows missing either
        field, or with a blank symbol, are skipped rather than poisoning the map."""
        m: dict[int, str] = {}
        for r in rows:
            if not isinstance(r, Mapping):            # skip non-record entries
                continue
            if id_field not in r or sym_field not in r:
                continue
            raw_id, sym = r[id_field], r[sym_field]
            if raw_id in (None, "") or sym in (None, ""):
                continue
            try:                                       # one garbage id must not abort
                iid = int(raw_id)                      # the whole day's map
            except (TypeError, ValueError):
                continue
            m[iid] = str(sym)
        return cls(m)

    @classmethod
    def from_csv(cls, path: str, id_field: str = "instrument_id",
                 sym_field: str = "raw_symbol") -> "SymbologyMap":
        """Build from a Databento definitions CSV export."""
        with open(path, newline="") as f:
            return cls.from_rows(list(csv.DictReader(f)), id_field, sym_field)

    @classmethod
    def from_json(cls, path: str, id_field: str = "instrument_id",
                  sym_field: str = "raw_symbol") -> "SymbologyMap":
        """Build from a Databento definitions JSON export -- a JSON array, JSON Lines
        (one record per line, Databento's usual form), or a single record object."""
        with open(path) as f:
            return cls.from_rows(_parse_json_records(f.read()), id_field, sym_field)


# Placeholder for the eventual raw-DBN loader (needs real CME data to implement +
# validate). Kept as a named seam so callers can switch to it without changing the
# SymbologyMap interface.
def from_dbn_definitions(_path: str) -> SymbologyMap:  # pragma: no cover
    raise NotImplementedError(
        "Raw DBN definition parsing is deferred until real Databento CME data is "
        "available (Will's lane). Use SymbologyMap.from_csv/from_json on a Databento "
        "definitions export in the meantime.")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        sm = SymbologyMap.from_csv(sys.argv[1])
        print(f"loaded {len(sm)} instrument_id -> symbol mappings; "
              f"{len(sm.symbols())} distinct symbols")
    else:
        print(SymbologyMap.__doc__)
