# Private OneTick market databases

Use the Ubuntu VM in Bash. In a fresh terminal run `newgrp onetick` on its own line, wait for the prompt, then use the commands below. All dates and times passed to query are UTC. Only use the symbol keys actually present in list.

```bash
cd /student_work/astew24
python3 market-db.pyz list
python3 market-db.pyz query EQUITIES::IEX_AAPL BBO 20250430140000 20250430140005
python3 market-db.pyz query EQUITIES::NASDAQ_AAPL BBO 20250430140000 20250430140005
python3 market-db.pyz query FUTURES::ESM5 T 20250430140000 20250430140001
python3 market-db.pyz query FUTURES::ESM5 CME_LEVELS 20250430140000 20250430140001
```

BBO returns native OneTick best bid and offer snapshots every second from PRL. T is trades. EQUITIES_LEVELS contains the original normalized equity updates, separate from native PRL. For equity PRL a reset starts each session, and a single price deletion becomes a zero-size replacement. The symbol key includes the exchange so independent books and message IDs never collide. FUTURES preserves CME outright rank updates in CME_LEVELS. Use the separate CME replay for observed quotes. No native full-depth futures book is claimed.

The private DEFAULT configuration lives at `/student_work/astew24/market-db/current/one_tick_config.txt`. Set ONE_TICK_CONFIG to this path in OneTick tools. The wrapper selects it for each query. Global configuration is unchanged. Query results are buffered in memory, so use short windows for busy streams. The lower-level tickdb_query.exe can stream results for larger ranges. List shows row counts per date and key. A date with data does not imply full-day coverage.

## Import

```bash
# Existing 5-day IEX AAPL set plus Apr 30 NASDAQ AAPL and CME sample
python3 market-db.pyz pilot
# Or add one or more verified source directories
python3 market-db.pyz add 20250430-AAPL-j211xmmo/verified-9yjsrxkt
# Recheck contents against all original sources
python3 market-db.pyz verify
```

Only add outputs from trusted local runs. The pilot reads verified IEX and NASDAQ sessions with SUCCESS.json and their matching compressed CSVs. The current CME adapter explicitly covers just ESM5 on April 30, 2025, ID 4916, channel 310IA. It reads the successful raw-run summary and normalized files. See CME_ES.md for assumptions. The pilot does not ingest new raw captures. Import additional stock sessions after running the existing market-lab pipeline. The existing strategy dashboards continue to use their original session archives.

The writer locks market-db/writer.lock, checks source identities and digests, and builds one new immutable OneTick archive per affected database and UTC date. Adding a new symbol on a populated date rebuilds that date with all of its symbols. Keep the original verified sources for extensions and rechecks. Identical input is skipped. Conflicting input for a previously published key/date is rejected. The active configuration references all days through date-bounded file locations. The catalog is a JSON manifest, while the trade and book data reside in OneTick. The system keeps prior versions so a reader with an old configuration can finish. No automatic garbage collection of published archives.

Verification uses the candidate combined locator, compares every normalized trade and update for each changed session and checks native equity best quotes over the first five minutes from 10 am ET. CME is checked against stored normalized fields and the observed quote count. After all checks pass the writer atomically replaces the current symlink. An unsuccessful staging attempt can leave unreferenced directories. Check every retained version and active writer before removing any archives. This deployment is private to astew24. Group access and global service registration require separate coordination.

## Build on Mac

From pipeline/ use python3 -m unittest test_persistent test_cme_es -v then python3 build_persistent.py. The build uses the same IE421_REPO setting as build_session.py. Output is output/market-db.pyz. Ask Asher before any future uploads.
