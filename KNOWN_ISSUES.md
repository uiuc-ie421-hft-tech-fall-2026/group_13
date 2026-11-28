# Known Issues

Problems found while getting Group 13's first IEX run working (2026-11-03, AAPL).

All of this code comes from the **Fall 2024 Group 02** project. Nobody on Group 13 has changed or verified it yet, so none of these are anyone's mistakes. Each item is listed under the person who owns **future changes** to that area. Apart from the two minimal unblocking fixes marked **[LOCAL FIX APPLIED]** (details in `docs/ONETICK_SS_SETUP_NOTES.md`), nothing here has been fixed.

Status key: **BLOCKER** stopped Asher's run · **HIGH** wrong data, or will hurt later · **LOW** cosmetic or rare.

Last updated: 2026-11-28 (Evan: E1 fixed; E6 kept by decision).

---

## Parser (station one; future changes: Evan)

### E1. IEX parser output is missing the `Message ID` column. **✅ FIXED (2026-11-28, Evan, branch `evan/week2-mt-parser`)**
- **Fix:** `iex_parser.cpp`, `iex_parser_split.cpp` and the new multithreaded `iex_parser_mt.cpp` all write `Message ID` after `Send Time`.
  - The value is the 1-based running count of IEX messages in the input file, counting every message type.
  - It's **the same value and position as the local fix below and the 2023 example data**, so loads that worked with the local fix see identical output.
  - Every row now has the header's field count, and `format.cfg` (`symbol_index=5`) is correct unchanged.
  - Verified on the 1 GB Nov 3 slice. Details: SETUP_NOTES §8.
- **Caveat:** IDs restart at 1 in every input file. If two files from one day are loaded, IDs repeat across them.
- *(Original report:)* **Local fix:** `to_string(message_id)` was added back to the three `message_string` lines in `iex_parser.cpp` only. `iex_parser_split.cpp` still has the bug. Evan should decide how to fix it properly in both.
- **Where:** `server/parsers/IEX/src/iex_parser.cpp`, lines ~302, ~316 and ~329 (same in `iex_parser_split.cpp`). The variable `message_id` is computed but never written. The compiler warns `unused variable 'message_id'`.
- **What you see:** the CSV header has 10 columns (trades) and 11 columns (PRL), but each data row has one fewer. Everything after `Send Time` shifts one column left:
  ```
  header: Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,...
  row:    1793711378530599936,1793711341530581295,1793711341530404735,T,AAPL,67,325.33,544,EXTENDED_HOURS
  ```
  The 2023 sample in `server/dataloaders/example_data/` *does* have the column (e.g. `...,60091,...`), so this is a regression.
- **Why it blocks Asher:** the OneTick format file (`server/dataloaders/format.cfg` + `generic`) finds the tick type at column 4 and the symbol at column 5. With the shift, column 4 is `AAPL`, so no ticks match and nothing loads.

### E2. Parser only builds inside the Vagrant VM. **BLOCKER on the Mac [LOCAL FIX APPLIED for the include]**
- **Local fix:** `#include "/vagrant/utils/logger.h"` was changed to `#include "../../../utils/logger.h"` in `iex_parser.cpp` and `decode_messages.cpp`. It's the same file inside the VM, so it still builds there. `iex_parser_split.cpp` was not changed. The logger path and the missing Makefile were left alone.
- `iex_parser.cpp`, `iex_parser_split.cpp` and `decode_messages.cpp` use `#include "/vagrant/utils/logger.h"`, an absolute path. Anywhere else (macOS, CI, Docker) it fails with `'/vagrant/utils/logger.h' file not found`.
- `server/utils/logger.cpp` always writes to `/vagrant/logfile.log`. Outside the VM it prints `Unable to open file` (not fatal).
- There is no Makefile or CMake. The only build instructions are the `g++` line in `server/parsers/IEX/src/README.md`.
- **Suggested fix:** use a relative include (`../../../utils/logger.h`), make the log path configurable, and add a Makefile.

### E3. Parser needs classic pcap, but IEX ships pcapng, and macOS `tcpdump` keeps it pcapng. **HIGH**
- The 2026-11-03 file starts with bytes `0a 0d 0d 0a` (pcapng). The parser skips a 24-byte classic-pcap header and then reads 16-byte packet headers, which is wrong for pcapng.
- The documented pipeline (`... | tcpdump -r - -w - | iex_parser.out ...`) converts pcapng to pcap **on Linux only**. macOS `/usr/sbin/tcpdump` (Apple version 161) writes pcapng again. The parser then dies with:
  `std::runtime_error: Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header`
- **Workaround in use:** Homebrew `tcpdump` (`/opt/homebrew/bin/tcpdump`, 4.99.7) writes classic pcap.
- **Suggested fix:** check the magic number at start-up and print a clear error, or read pcapng directly.

### E4. Any bad packet aborts the whole day. **HIGH**
- `parse_iex_payload` throws `runtime_error` on a length mismatch, and nothing catches it, so the process exits. On a 46 GB day, one odd packet loses everything parsed so far that hasn't been flushed (output is flushed only every 10M packets).
- **Suggested fix:** catch per packet, log it and continue, or at least flush before exiting.

### E5. Capture timestamps are rounded to 256 ns. **LOW/HIGH (depends on use)**
- `iex_parser.cpp:210`: `(ts_sec * 1e9) + (ts_usec * 1e3)` is computed in `double`, so every value is a multiple of 256 ns (confirmed on the sample data). Order is kept, but nearby ticks get identical timestamps.
- **Suggested fix:** integer math: `uint64_t(ts_sec) * 1000000000ULL + uint64_t(ts_usec) * 1000ULL`.

### E6. Price-level price reads 4 of its 8 bytes. **LOW, KEPT BY DECISION (2026-11-28, Evan)**
- **Decision:** leave the 4-byte read, because it causes no errors in our data.
  - An 8-byte fix was written and tested (commit `c1f6049` on `evan/week3-validation`), then reverted.
  - The 8-byte fix changed no output from 2026-11-03, so reapplying it later is safe if a high-priced symbol ever matters.
- **Checked on the full 2026-11-03 day** (352M price-level rows): no price level reaches $214,748.3648.
  - BRK.A isn't on the IEX DEEP feed.
  - The highest price that day is a BH.A sell order at $214,748.36, just under the limit. It looks like a "stub" order at the maximum price IEX accepts. It's real data, so expect it as an outlier.
- **What would go wrong:** a price level of $214,748.3648 or more gets a wrong price. A $751,234.5678 level comes out as `-107758.891400`.
- **Safety net:** `server/tests/validate_output.py` treats a negative price as an error.
  - Some prices above the limit wrap to a positive but wrong value instead; the validator only warns on prices of $100,000 and up.
  - Trades read all 8 bytes and aren't affected.
- *(Original report:)*
- `decode_messages.cpp` (price level update): `memcpy(&price_raw, &payload[22], sizeof(uint32_t))` into an `int32_t`. The IEX DEEP price field is 8 bytes. This is correct only for prices below about $214,748. Trades read all 8 bytes correctly.

### E7. Hard cap of 1,000,000,000 packets. **LOW**
- `iex_parser.cpp` `main`: `max_packets_to_parse = 1000000000`. Larger files would be cut off silently.

### E8. Universal parser (from the earlier code review). **HIGH, not blocking the IEX run**
- `CMEParser` and `CBOEParser` don't implement the pure-virtual `parse_multimessage_payload`, so they can't be instantiated (compile error).
- `process_packets_with_thread_pool` writes each thread's results when that thread finishes, so **output is out of packet order**.
- `process_packets_with_priority_queue` can also write out of order, and calls `pool.~ThreadPool()` explicitly (destroyed twice: undefined behaviour).
- `add_to_prl` / `add_to_trd` write to shared files without a lock.
- `format_timestamp` drops the date and wraps at midnight. NYSE PRL rows use `sourceTimeNS` (nanoseconds within the second only) as every timestamp, with symbol hardcoded to `"AAPL"` and the ASK flag inverted.
- `main.cpp` hardcodes Windows `C:/data/dev/...` paths.

---

## Will: Python docs and query tools

### W1. `client/OMD/queries/test.py` queries a weekend. **HIGH (for testing the load)**
- Line 36 uses 2024-10-05 → 2024-10-06 (Saturday and Sunday), so it will return nothing. The copy in `strategystudio/OMD/queries/test.py` uses 2023-10-02. Asher may make a one-line date change to test the 2026-11-03 load. If he does, it will be noted in `docs/ONETICK_SS_SETUP_NOTES.md`.

### W2. `server/src/example.py`: wrong database name, and a crash path. **LOW**
- The only active example (line 228) queries `IEX_DATA::AAPL`; the database is named `IEX` everywhere else.
- `import onetick_security_credentials` is inside a docstring, so the `.otq`-file branch (line 73) raises `NameError`.

### W3. Docs point at Group 03's repo and paths. **LOW**
- `server/readme.md` and `client/Readme.md` reference `group_03_project` and gitlab URLs.

---

## Xinning: testing, validation, strategy

### X1. `strategystudio/OrderBookDepthAnalysis` is a non-working draft. **HIGH**
- It's missing the `extern "C"` exports Strategy Studio needs to load a strategy library (`CreateStrategy`, `GetType`, etc.), and it has no Makefile.
- It assumes the first half of the depth levels are bids and the second half asks. It sends an order on every depth update, with no inventory check. It routes to `MARKET_CENTER_ID_NASDAQ` on IEX data. `OnQuote` and `OnTrade` are empty.
- To test replay, Asher plans to use the course's OneTickSSTest strategy (which just prints ticks), not this one.

### X2. No automated tests of the pipeline. **HIGH**
- `server/tests/logger_test.cpp` needs gtest (not installed anywhere in the repo setup). `server/tests/vagrant_install_test.py` only checks that tools are installed.

---

## Whole team / repo hygiene

### T1. Secrets and binaries committed. **HIGH**
- `server/.env` is committed. Its contents weren't reviewed (the tooling blocked reading it as a possible credentials file), so someone should check it.
- `strategystudio/backup_files/cmd_config.txt` contains a username and password.
- `server/utils/main.exe` is a committed Windows binary.
