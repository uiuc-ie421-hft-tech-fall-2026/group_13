# Running the IEX load + query-back on the REAL FIN556 OneTick server

**Status (Dec 17 2026):** the prof installed a licensed OneTick server on VM
`fin556btvmcli` and gave our group access. This is the real thing — no more
license spoofing. Source of truth: `~/Downloads/FIN556-OneTick-Installation.md`
(prof-authored). We are **student users of an existing deployment**, NOT the
lab admin: we do not touch the install (that doc's §2–§9). We start at §9/§10
and load **our** data.

The committed loader (`load_iex.sh`, `format.cfg`, `example_locator.server`)
was written for the old Vagrant layout (`/vagrant/OMD`). `fin556_run.sh` wraps
it with the real server paths. This doc explains the two things only the prof
can unblock, then the run.

## Path map: old Vagrant → real FIN556 server

| Thing | Old (`/vagrant/OMD`) | Real FIN556 server |
|---|---|---|
| OneTick root (`$OT`) | `/vagrant/OMD/one_market_data/one_tick` | `/onetick/Linux64bit/one_market_data/one_tick` |
| Install dir | `/vagrant/OMD` | `/onetick/Linux64bit` |
| Runtime config | `…/client_data/config/one_tick_config.txt` | `/onetick/client_data/config/one_tick_config.txt` |
| Locator (DEFAULT) | `…/config/locator.server` | `/onetick/client_data/config/locator.server` |
| ASCII loader | `$OT/bin/ascii_loader_daily.exe` | same, under the real `$OT` |
| `generic` field map | `/vagrant/dataloaders/generic` | wherever you scp this dir (fin556_run.sh rewrites it) |
| DB data location | `/vagrant/OMD/data/iex` | a **writable** dir under `/onetick/data/…` (TBD — see below) |

Env every OneTick command needs on this VM:
```bash
OT=/onetick/Linux64bit/one_market_data/one_tick
export ONE_TICK_CONFIG=/onetick/client_data/config/one_tick_config.txt
export LD_LIBRARY_PATH="$OT/bin:$OT/lib"
export PATH="$OT/bin:$PATH"
```

## ⚠️ Two blockers only the prof (admin / `onetick` account) can clear

The install doc is explicit: `/onetick` is owned by `onetick:onetick` and
**"keep students out of the onetick group."** So as our own student login we
almost certainly **cannot** (a) write archive files into a database location
under `/onetick/data`, nor (b) edit `/onetick/client_data/config/locator.server`.
Loading data needs both. Before the run, ask the prof to do ONE of:

1. **Register an `IEX` historical DB + give us a writable location.** Add a
   block like `example_locator.server`'s to `/onetick/client_data/config/locator.server`,
   pointing at a dir we can write (e.g. `/onetick/data/iex`, chowned so our
   group can write), **or**
2. **Let us run the loader as the `onetick` account** (`sudo -iu onetick`), the
   same way the install doc runs its steps, **or**
3. **He runs `fin556_run.sh` for us** once our data + this dir are on the VM.

Locator block to hand him (adjust the location to the writable path he picks):
```xml
<db ID="IEX" SYMBOLOGY="IEX" ARCHIVE_COMPRESSION_TYPE=NATIVE_PLUS_GZIP TICK_TIMESTAMP_TYPE="NANOS">
  <LOCATIONS>
    <location access_method="file" location="/onetick/data/iex"
              start_time="19930101000000" end_time="20501231000000" />
  </LOCATIONS>
</db>
```

## The run (once access + a writable IEX DB exist)

```bash
# 0. get our data + this dataloaders/ dir onto the VM (scp/rsync to ~ on fin556btvmcli)

# 1. load a day + query it back (defaults: date 20261103, bundled AAPL sample)
cd ~/dataloaders
./fin556_run.sh 20261103 /path/to/parsed_day
#   fin556_run.sh sets the real paths, fixes format.cfg's generic path,
#   loads trd+prl via load_iex.sh, then runs query_back.py.
```

### Query path caveat
`query_back.py` validates by reconstructing OneTick's `ObSnapshotFlat` book and
reconciling it against our `order_book.py` — but it imports the **`onetick.query`
Python module**, which has to be importable on this build (OneTick ships a Python;
its path may need adding to `PYTHONPATH`). The install doc's §10 only demonstrates
the **CLI** (`tickdb_query.exe`), which is definitely present. So:
- **If `import onetick.query` works** → `query_back.py` gives the full 0-mismatch book reconciliation (the real deliverable).
- **If it doesn't** → first prove data is queryable with the CLI (adapt §10):
  ```bash
  echo 'IEX::AAPL' > /tmp/sym.txt
  echo 'NUM_TICKS;TRD trade_count' > /tmp/agg.txt
  tickdb_query.exe -context DEFAULT -symbols /tmp/sym.txt -aggrs /tmp/agg.txt \
    -s 20261103100000 -e 20261103100500 -timezone America/New_York
  ```
  then sort out the Python module for the book-level reconcile.

**The trap (unchanged):** without `onetick.query` on `PYTHONPATH`, `query_back.py`
silently falls back to OneTick-lite / source-vs-source and prints a FALSE
"0 mismatches". A real pass requires OneTick actually being queried.

## Done =
Load succeeds → query back → OneTick's top-of-book matches ours, **0 mismatches**
→ mark the OneTick board cards Done → write it up for the final report
(the prof asked for this explicitly).
