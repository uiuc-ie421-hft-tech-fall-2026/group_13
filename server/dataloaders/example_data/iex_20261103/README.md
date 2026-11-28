# Sample parser output: IEX DEEP, 2026-11-03

Small samples of the current parser output, for building and testing validation scripts and loaders without the 41 GB capture.

All files come from `iex_parser_mt`. Its output is byte-identical to the single-threaded `iex_parser`, with the `Message ID` column (KNOWN_ISSUES E1, fixed Nov 28). Each one passes `server/tests/validate_output.py`.

| Files | Source capture | Symbols | Rows |
|---|---|---|---|
| `slice10k_all_trd.csv`, `slice10k_all_prl.csv` | first 10,000 packets from 10:00 ET (`slice_10k.pcap`) | all | 215 trades, 10,958 price levels |
| `aapl_1000_1005_trd.csv`, `aapl_1000_1005_prl.csv` | 10:00:00–10:04:58 ET (`slice_1gb.pcap`) | AAPL | 576 trades, 865 price levels |

How they were made (from `server/parsers/IEX/src`):
```
iex_parser_mt slice_10k.pcap slice10k_all ALL
iex_parser_mt slice_1gb.pcap aapl_1000_1005 aapl.txt      # aapl.txt contains one line: AAPL
```

## Columns
Trades (`*_trd.csv`), 10 columns:

| # | Column | Meaning |
|---|---|---|
| 0 | Packet Capture Time | When the capture host received the packet, in Unix ns. Microsecond precision, then rounded to a multiple of 256 ns by the parser's double arithmetic (KNOWN_ISSUES E5). About 37 s ahead of IEX time on this capture (TAI vs UTC; SETUP_NOTES §8). |
| 1 | Send Time | IEX-TP packet send time, Unix ns |
| 2 | Message ID | 1-based running count of IEX messages in the input file, all message types. Unique and increasing across both files, so sorting the two files together by Message ID gives the original feed order. Restarts at 1 in every input file. |
| 3 | Raw Timestamp | The IEX event time for this message, Unix ns |
| 4 | Tick Type | `T` |
| 5 | Symbol | Ticker, e.g. `AAPL`, `BRK.B` |
| 6 | Size | Shares |
| 7 | Price | Dollars, 6 decimals (IEX prices have 4) |
| 8 | Trade ID | IEX trade ID |
| 9 | Sale Condition | `|`-separated flags: `INTERMARKET_SWEEP`, `EXTENDED_HOURS` or `REGULAR_HOURS`, `ODD_LOT`, `TRADE_THROUGH_EXEMPT`, `SINGLE_PRICE_CROSS` |

Price levels (`*_prl.csv`), 11 columns. Columns 0–5 are the same as for trades, then:

| # | Column | Meaning |
|---|---|---|
| 4 | Tick Type | `PRL` |
| 6 | Price | Dollars, 6 decimals. Read from 4 of the field's 8 bytes, which is correct below $214,748.3648 (KNOWN_ISSUES E6). |
| 7 | Size | Total shares now displayed at this price (replaces the previous size) |
| 8 | Record Type | `R` = set/replace this level; `Z` = delete it (Size is 0) |
| 9 | Flag | IEX event flag: `1` = this row completes an atomic update; `0` = more rows of the same update follow. Apply all rows up to `Flag=1` before reading the book. |
| 10 | ASK | `0` = bid side, `1` = ask side |

## Checking any parser output
```
python server/tests/validate_output.py <prefix> [--expect-trd N --expect-prl N]
```
- **What it checks:** headers, field counts, Message IDs unique and increasing across both files, capture time never going backwards, and valid field values. A negative price is an error.
- **Warnings:** prices of $100,000 or more. On the full Nov 3 day there are 12, all BH.A at $214,748.36. That's real data (a far-out sell order), not a parser error.

## Reference counts for the full day (for checking your own runs)
The full 2026-11-03 capture (41.3 GB, 303,317,033 packets, 360,812,837 IEX messages) produces these row counts:

| Run | Trades | Price levels |
|---|---|---|
| All symbols | 7,109,948 | 352,481,792 |
| `sym.txt` (AAPL, MSFT, NVDA, META, GOOGL) | 126,770 | 3,518,230 |
| AAPL only | 37,651 | 75,546 |
