# Week 1 — Python documentation and query audit

Audit date: **2026-11-13 (America/Chicago)**  
Repository: `/Users/will/GitHub/OneTick-and-Strategy-Studio-Integration-IE421-Grp13`  
Branch: `main`  
Revision: `74d7293ca7fd753dd5076472a847bfb72d06a5a6`  
Baseline `git status --short`: **empty; clean working tree**. No pre-existing unrelated changes were found.

This is the documentation-only deliverable authorized by the supplied Week 1 specification. Existing code, documentation, configuration and credentials were left unchanged. No branch changes, staging, commits, pushes, PRs or project changes were made. The companion [Python query examples](PYTHON_QUERY_EXAMPLES.md) contains read-only illustrations, not successful test results.

## Scope and method

Inventory covers every checked-in Python source file, the query notebook, both bundled `.otq` files, all Markdown documents, and the PDF, presentation and HTML artifacts relevant to onboarding or queries. Supporting downloaders, loaders, parsers, tests and utilities are included so that prerequisites are not mistaken for query clients. Every baseline item has one primary status in the table and one standalone status line below.

- Enumerated the repository and traced imports, entry points, query calls, database/tick identifiers, dates, local references and configuration dependencies. No `AGENTS.md` was found in the repository or its ancestor directories. Existing documentation uses both the repository root and `docs/`; no conflicting convention requiring an alternate destination was found. The requested output directory did not exist.
- Inspected source without importing repository modules. Parsed all **19 `.py` files** with Python 3.9's `ast.parse`: **18 parsed; 1 syntax failure** (S14). Parsed notebook code cells separately without executing them. Syntax acceptance proves only parser acceptance under that interpreter.
- Verified calendar weekdays with Python's standard library; compared the two runner copies and the bundled `.otq` copies; checked referenced local filenames for existence.
- Inspected presentation slide text only. Identified the PDF file format/page count without validating its text or rendering. The HTML export is treated as generated evidence, not another executable query. Saved notebook/HTML results and historical benchmark claims were not accepted as fresh runtime evidence, and no market-data rows are included in these deliverables.
- Did not execute repository scripts, run tests that import them, start services, install software, change environment variables, open network connections, read `server/.env`, inspect credentials, or access data outside the checkout. Dependencies are described by module/variable name only.
- Initial system Git invocations emitted macOS developer-tool temporary-cache warnings while returning metadata. Subsequent repository checks used `/Library/Developer/CommandLineTools/usr/bin/git` directly; no environment change was needed.

**Runtime limitation:** no authorized OneTick runtime was established for this audit. Existing setup notes report the environment blocked ([D13, lines 17–25](../../docs/ONETICK_SS_SETUP_NOTES.md#L17)). Services, global installations, licenses and remote hosts were not probed. The mandated literal status `can't test yet (OneTick isn't running yet)` means runtime evidence is unavailable here; it is not the result of a service-health test. For supporting docs/scripts that do not themselves require OneTick, the same required taxonomy records that their documented workflow was not exercised; the inventory explains the actual reason.

**Classification:** `works` requires an authorized, reproducible successful execution; none qualifies. `broken` identifies a concrete source/document defect, including mixed cases, without implying a reproduced OneTick failure. `missing` identifies an absent expected document, feature or referenced artifact. An external artifact missing from the checkout may still exist in a licensed installation; optional examples are marked as optional. Recommendations beyond confirmed absence are listed separately.

### Relevant structure

```text
client/OMD/queries/                  3 Python query demos + README
client/OMD/client_data/              config, scripts, bundled pass.otq
server/src/                         runner, shared builders, 3 overlapping guides
server/parsers/notebooks/           query notebook + generated HTML
server/parsers/IEX/src/              Python download/parse/load prerequisites
server/parsers/CME/.../python/       4 legacy Python decoder variants
server/parsers/NASDAQ_ITCH/.../      legacy Python decoder
server/tests/, server/utils/        dependency tests and helper modules
strategystudio/OMD/queries/          runner copy and smoke query
strategystudio/OMD/client_data/      config and duplicate pass.otq
docs/, root documents               setup notes, report, issues, adapter map
```

**Boundary:** generated `__pycache__/*.pyc`, the tracked `main.exe`, raw/parsed CSVs, SQLite databases, images and non-Python C++ sources are not independent Python query scripts/docs. C++ emitter code is cited only to trace a loader-schema dependency. CME Python files are legacy prototype variants by source behavior; there is no explicit archive directory or provenance sufficient to call them verified vendor code. The two `pass.otq` files are byte-identical; the runner copies differ at installation-root/interpreter settings; the two `test.py` files differ in paths and dates. The current audit's two new Markdown outputs are excluded from the baseline inventory to avoid circular self-inventory.

## Complete inventory

### Scripts and query definitions — 22 items

| ID / item or path | Type | Purpose | Primary status | Source evidence | Test evidence / reason untested | Next action |
|---|---|---|---|---|---|---|
| S01 — `client/OMD/queries/test.py` | script | IEX single-symbol T passthrough; active AAPL call. | can't test yet (OneTick isn't running yet) | [client/OMD/queries/test.py:24-53](../../client/OMD/queries/test.py#L24) | AST parses; weekend window only. No query run. | Use a confirmed loaded session and explicit timezone; retain weekend as a negative control. |
| S02 — `client/OMD/queries/MergeDatabases.py` | script | Read-time branch merge, IEX/CME discovery and combined-symbol query. | can't test yet (OneTick isn't running yet) | [client/OMD/queries/MergeDatabases.py:35-72](../../client/OMD/queries/MergeDatabases.py#L35) | AST parses. July 16–31, 2023 coverage and installed API unverified. | Check IF/ELSE output routing, GraphQuery, symbol qualification and U25 truncation before a small two-symbol test. |
| S03 — `client/OMD/queries/VWAPDemo.py` | script | Vendor .otq VWAP for IEX AAPL and a CME instrument. | can't test yet (OneTick isn't running yet) | [client/OMD/queries/VWAPDemo.py:35-48](../../client/OMD/queries/VWAPDemo.py#L35) | AST parses; vendor file absent in checkout; no schema or data validation. | Obtain vendor query contract, actual trade tick type and July 2023 coverage. |
| S04 — `server/src/example.py` | script | Generic historical/streaming runner and result helpers. | broken | [server/src/example.py:36-41](../../server/src/example.py#L36); [server/src/example.py:71-77](../../server/src/example.py#L71); [server/src/example.py:228](../../server/src/example.py#L228) | AST confirms credentials import is a string literal; string-query branch references an unbound module. No runtime reproduction. | Repair optional auth handling later; reconcile database name and bound default dates. |
| S05 — `server/src/onetick_library_queries_common.py` | script | Shared builders: passthrough, filters, bars, symbol discovery, NBBO and order books. | can't test yet (OneTick isn't running yet) | [server/src/onetick_library_queries_common.py:4-107](../../server/src/onetick_library_queries_common.py#L4); [server/src/onetick_library_queries_common.py:110-361](../../server/src/onetick_library_queries_common.py#L110) | AST parses; only imports onetick.query; no IEX_DATA literal or executable query call. | Validate each builder with matching schema; document TRD/QTE/PRL_FULL assumptions. |
| S06 — `strategystudio/OMD/queries/test.py` | script | Strategy Studio client T passthrough smoke query. | can't test yet (OneTick isn't running yet) | [strategystudio/OMD/queries/test.py:7-51](../../strategystudio/OMD/queries/test.py#L7) | AST parses; 2023-10-02 session differs from S01. No run. | Confirm installation root and loaded date; compare with S01 on identical inputs. |
| S07 — `strategystudio/OMD/queries/example.py` | script | Near-copy of S04 for a different installation root. | broken | [strategystudio/OMD/queries/example.py:17-41](../../strategystudio/OMD/queries/example.py#L17); [strategystudio/OMD/queries/example.py:71-77](../../strategystudio/OMD/queries/example.py#L71); [strategystudio/OMD/queries/example.py:228](../../strategystudio/OMD/queries/example.py#L228) | Same unbound credentials reference as S04. Shared module is not a sibling; external import path unverified. | Fix auth later and document deployment of S05; consolidate copies only in a separately approved change. |
| S08 — `server/parsers/notebooks/explore_data.ipynb` | script | Notebook: PRL snapshots, IEX symbol queries and visualizations. | broken | [server/parsers/notebooks/explore_data.ipynb:61-91](../../server/parsers/notebooks/explore_data.ipynb#L61) (code cell 0, source lines 43–73) | All code cells parse separately. Timestamp filter is constructed but commented out; no kernel execution. | Restore or explicitly remove timestamp-filter behavior later; validate a short PRL interval before plots. |
| S09 — `server/parsers/IEX/src/download_iex_pcaps.py` | script | Upstream PCAP listing/downloading helper; not a OneTick query. | can't test yet (OneTick isn't running yet) | [server/parsers/IEX/src/download_iex_pcaps.py:46-80](../../server/parsers/IEX/src/download_iex_pcaps.py#L46); [server/parsers/IEX/src/download_iex_pcaps.py:108-149](../../server/parsers/IEX/src/download_iex_pcaps.py#L108) | AST parses. Network access and file writes intentionally not exercised. | Verify upstream availability and dependencies separately with approval. |
| S10 — `server/parsers/IEX/src/download_and_parse.py` | script | Download/parser orchestration, .env loading and logging. | can't test yet (OneTick isn't running yet) | [server/parsers/IEX/src/download_and_parse.py:4-17](../../server/parsers/IEX/src/download_and_parse.py#L4); [server/parsers/IEX/src/download_and_parse.py:30-97](../../server/parsers/IEX/src/download_and_parse.py#L30) | AST parses; subprocess and output writes not executed. | Document required variable names, CLI, parser exit handling and Linux tools. |
| S11 — `server/parsers/IEX/src/load.py` | script | Database-writing loader; inventoried only as a query prerequisite. | broken | [server/parsers/IEX/src/load.py:53-58](../../server/parsers/IEX/src/load.py#L53); [server/parsers/IEX/src/load.py:69-86](../../server/parsers/IEX/src/load.py#L69) | Child-shell exports cannot affect the later loader process. Source-level defect; impact depends on inherited environment. Not run. | Set loader environment in the actual child invocation later; handle loader failures before optional deletion. |
| S12 — `server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser.py` | script | Legacy CME PCAP/archive decoder; writes CSV. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser.py:192-258](../../server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser.py#L192); [server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser.py:393-414](../../server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser.py#L393) | AST parses; local Windows input/output paths and dependencies unverified. | Document as a legacy prototype; expose valid input/output configuration later. |
| S13 — `server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_new.py` | script | Related CME decoder variant with changed group handling. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_new.py:127-210](../../server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_new.py#L127); [server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_new.py:422-443](../../server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_new.py#L422) | AST parses; near-duplicate, not byte-identical; no fixture run. | Identify maintained variant and versioned schema before reuse. |
| S14 — `server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_custom.py` | script | Legacy SBE-schema decoder CLI. | broken | [server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_custom.py:29](../../server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_custom.py#L29); [server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_custom.py:45-79](../../server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_custom.py#L45) | Observed static parser failure: SyntaxError at line 29, `if ip. == dpkt.ip.IP_PROTO_UDP:`. File was never executed. | Repair invalid member expression later; then verify external decoder/schema dependencies. |
| S15 — `server/parsers/CME/CME_parser_manual/MKTData/python/sbe_mdp_parser.py` | script | Legacy SBE MBO decoder with local schema/capture paths. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/CME_parser_manual/MKTData/python/sbe_mdp_parser.py:107-147](../../server/parsers/CME/CME_parser_manual/MKTData/python/sbe_mdp_parser.py#L107) | AST parses; external schema, decoder and local paths unavailable in checkout. | Document external artifacts and choose maintained decoder. |
| S16 — `server/parsers/NASDAQ_ITCH/src/rishi-pcap-decoder/decode.py` | script | Legacy ITCH PCAP decoder; CSV writer. | can't test yet (OneTick isn't running yet) | [server/parsers/NASDAQ_ITCH/src/rishi-pcap-decoder/decode.py:56-97](../../server/parsers/NASDAQ_ITCH/src/rishi-pcap-decoder/decode.py#L56) | AST parses; file-writing debug parser, not a query client; no fixture run. | Identify a non-sensitive fixture and validate decoder separately. |
| S17 — `server/tests/vagrant_install_test.py` | script | VM dependency checks, including pandas and dotenv. | can't test yet (OneTick isn't running yet) | [server/tests/vagrant_install_test.py:1-42](../../server/tests/vagrant_install_test.py#L1) | AST parses; tests not run. Does not test pyomd, onetick.query or any tick-server response. | Add authorized OneTick acceptance coverage later; keep dependency checks distinct. |
| S18 — `server/utils/logger.py` | script | Python logger used by IEX orchestration. | can't test yet (OneTick isn't running yet) | [server/utils/logger.py:4-25](../../server/utils/logger.py#L4) | AST parses; imports dotenv and appends files; deliberately not imported or run. | Document LOG_FILE_PATH and Python default; keep out of read-only examples. |
| S19 — `server/utils/which_bash.py` | script | Finds bash and appends BASH_PATH to an environment file. | can't test yet (OneTick isn't running yet) | [server/utils/which_bash.py:14-38](../../server/utils/which_bash.py#L14) | AST parses; would mutate .env, so not run. | Label as setup mutation; never use as a query smoke test. |
| S20 — `server/utils/__init__.py` | script | Empty Python package marker. | can't test yet (OneTick isn't running yet) | `server/utils/__init__.py`: zero lines, confirmed by direct static read. | AST accepts empty module; no package import or runtime test. | No code fix identified; verify package import only in the approved environment. |
| S21 — `client/OMD/client_data/otqs/pass.otq` | script | Bundled query definitions: pass, show_hidden, text export and count. | can't test yet (OneTick isn't running yet) | [client/OMD/client_data/otqs/pass.otq:2-101](../../client/OMD/client_data/otqs/pass.otq#L2) | Static read only; legacy demo symbols and 2006 dates. Contains WRITE_TEXT branches. | Use only read-only ::pass after verifying parameter/date overrides; exclude export branches. |
| S22 — `strategystudio/OMD/client_data/otqs/pass.otq` | script | Byte-identical copy of S21. | can't test yet (OneTick isn't running yet) | [strategystudio/OMD/client_data/otqs/pass.otq:2-101](../../strategystudio/OMD/client_data/otqs/pass.otq#L2) | cmp confirmed equality to S21; no OneTick execution. | Use one documented read-only contract; retain both existing files unchanged. |

### Documents and documentation artifacts — 30 items

| ID / item or path | Type | Purpose | Primary status | Source evidence | Test evidence / reason untested | Next action |
|---|---|---|---|---|---|---|
| D01 — `README.md` | doc | Historical project report and Python/OTQ motivation. | can't test yet (OneTick isn't running yet) | [README.md:212-232](../../README.md#L212) | Historical claims were not reproduced; external images/links not fetched. | Add navigation to a verified Python onboarding runbook later. |
| D02 — `ADAPTER_MAP.md` | doc | CSV → IEX → Strategy Studio dependency map. | can't test yet (OneTick isn't running yet) | [ADAPTER_MAP.md:3-34](../../ADAPTER_MAP.md#L3) | Explicitly says end-to-end flow has not run; field mapping still needs loader validation. | Separate intended schema from actual current parser output. |
| D03 — `ADAPTER_MAP.pdf` | doc | One-page PDF companion artifact. | can't test yet (OneTick isn't running yet) | `ADAPTER_MAP.pdf`: PDF 1.4, one page (file identification); [ADAPTER_MAP.md:1-34](../../ADAPTER_MAP.md#L1) is the readable map. | PDF text/parity not verified; not treated as fresh runtime evidence. | Check rendered PDF against Markdown when reviewing exported artifacts. |
| D04 — `SETUP_NOTES.md` | doc | Build/setup notes and environment variable list. | broken | [SETUP_NOTES.md:82-100](../../SETUP_NOTES.md#L82) versus [server/utils/logger.py:10](../../server/utils/logger.py#L10) | Python logger default is documented as ./logfile.log but source defaults to /vagrant/logfile.log. No flow rerun. | Correct the Python-specific default later; retain historical benchmark attribution. |
| D05 — `KNOWN_ISSUES.md` | doc | Team handoff, including prior Python findings. | can't test yet (OneTick isn't running yet) | [KNOWN_ISSUES.md:64-74](../../KNOWN_ISSUES.md#L64) | Weekend dates and runner defects corroborated; 'will return nothing' is stronger than evidence. No replay. | Use conditional empty-result language and link reproducible evidence when available. |
| D06 — `client/Readme.md` | doc | Client installation and query verification guide. | broken | [client/Readme.md:5](../../client/Readme.md#L5); [client/Readme.md:22](../../client/Readme.md#L22) | Both query links target a Group 03 Windows-style path absent from this repo; no install run. | Replace stale paths in a future docs change and supply confirmed environment details. |
| D07 — `client/OMD/queries/README.md` | doc | Descriptions of the three client demos. | broken | [client/OMD/queries/README.md:2-6](../../client/OMD/queries/README.md#L2) versus [client/OMD/queries/test.py:33](../../client/OMD/queries/test.py#L33) | Calls test.py a PRL query, but executable code selects T. Vendor VWAP default claim unverified. | Correct tick-type description and document actual vendor .otq parameters. |
| D08 — `server/readme.md` | doc | VM/server deployment and IEX/CME locator templates. | broken | [server/readme.md:14-33](../../server/readme.md#L14); [server/readme.md:64-88](../../server/readme.md#L64) | Clone/slide links and working paths point at Group 03; parser/IEX path is also singular. No VM run. | Update repo/local paths later; verify external dependency links separately. |
| D09 — `server/src/README_example.md` | doc | Standalone runner guide. | broken | [server/src/README_example.md:19-24](../../server/src/README_example.md#L19) versus [server/src/example.py:36-73](../../server/src/example.py#L36) | Advertises .otq execution without the import required by that branch; final bash fence is unfinished. No runner execution. | Document auth preconditions and complete the fenced example after the runner is fixed. |
| D10 — `server/src/README_OneTick_library_queries.md` | doc | Common-library passthrough/filter/bar examples. | can't test yet (OneTick isn't running yet) | [server/src/README_OneTick_library_queries.md:16-40](../../server/src/README_OneTick_library_queries.md#L16) versus [server/src/onetick_library_queries_common.py:7-50](../../server/src/onetick_library_queries_common.py#L7) | Function names and parameters match source; no installed API or data-schema check. | Explain dataset-specific T versus TRD and add one bounded invocation/result example. |
| D11 — `server/src/Readme.md` | doc | Combined runner/library guide overlapping D09 and D10. | broken | [server/src/Readme.md:18-65](../../server/src/Readme.md#L18); [server/src/example.py:36-73](../../server/src/example.py#L36) | Repeats the .otq execution claim despite S04's unbound credentials reference; mixed guide also contains source-matching builder snippets. No runner execution. | Document the .otq auth dependency after the runner is repaired; choose a canonical guide later. |
| D12 — `docs/Readme.md` | doc | IEX PCAP background for Python-facing ingestion context. | can't test yet (OneTick isn't running yet) | [docs/Readme.md:3-38](../../docs/Readme.md#L3); [docs/Readme.md:91-99](../../docs/Readme.md#L91) | Background reference; packet decoding and linked external specifications not revalidated. | Keep as ingestion background, separate from query acceptance. |
| D13 — `docs/ONETICK_SS_SETUP_NOTES.md` | doc | Recent setup/load/query/replay plan. | broken | [docs/ONETICK_SS_SETUP_NOTES.md:13](../../docs/ONETICK_SS_SETUP_NOTES.md#L13); [docs/ONETICK_SS_SETUP_NOTES.md:17-25](../../docs/ONETICK_SS_SETUP_NOTES.md#L17); [docs/ONETICK_SS_SETUP_NOTES.md:190-204](../../docs/ONETICK_SS_SETUP_NOTES.md#L190) | Relative KNOWN_ISSUES.md link resolves to missing docs/KNOWN_ISSUES.md. Historical parse claims not rerun. | Fix relative link later and reconcile historical output/schema assumptions before loading. |
| D14 — `docs/vagrant_setup.pptx` | doc | General VM onboarding slide deck referenced by server guide. | can't test yet (OneTick isn't running yet) | `docs/vagrant_setup.pptx`, slides 1–6 and 12–14 (embedded slide text); [server/readme.md:17](../../server/readme.md#L17) | Slide text inspected without running VM commands; screenshot-only slides not visually verified. | Validate course VM instructions in the approved x86 environment. |
| D15 — `strategystudio/README.md` | doc | Client-query smoke test and external OneTickSSTest setup. | can't test yet (OneTick isn't running yet) | [strategystudio/README.md:25-59](../../strategystudio/README.md#L25) | Query command resolves to S06; Group 03 URL at line 45 may intentionally identify upstream test strategy. Link not fetched. | Confirm upstream access and loaded symbol/date before replay. |
| D16 — `server/dataloaders/README.md` | doc | Loader setup and example-data/query instructions. | broken | [server/dataloaders/README.md:30-34](../../server/dataloaders/README.md#L30) | Command names nonexistent IEX_20231002_trd.csv; checkout has 20231002_trd.csv. Also stale src link; loader not run. | Correct filename and src path later; reconcile schema and query database. |
| D17 — `server/parsers/IEX/README.md` | doc | Ingestion workflow and T/PRL output descriptions. | broken | [server/parsers/IEX/README.md:19](../../server/parsers/IEX/README.md#L19) versus [server/parsers/IEX/download_parse_load.sh:22](../../server/parsers/IEX/download_parse_load.sh#L22) and [server/parsers/IEX/src/download_and_parse.py:31-35](../../server/parsers/IEX/src/download_and_parse.py#L31) | Suggests --symbols ALL, while actual CLI accepts --symbol. Historical row format differs from current emitter. | Correct flag later; reconcile documented layout with current parser and loader indices. |
| D18 — `server/parsers/IEX/src/README.md` | doc | Python download/parse CLI, downloader helper and C++ setup. | broken | [server/parsers/IEX/src/README.md:36](../../server/parsers/IEX/src/README.md#L36); [server/parsers/IEX/src/README.md:41-59](../../server/parsers/IEX/src/README.md#L41) versus [server/parsers/IEX/src/download_and_parse.py:90-94](../../server/parsers/IEX/src/download_and_parse.py#L90) | Stale Group 03 link and claim of PCAP removal despite commented-out removal code. No orchestration run. | Correct link/cleanup statement and document dotenv/logger dependencies later. |
| D19 — `server/parsers/IEX/data/iex_downloads/DEEP/readme.md` | doc | Placeholder for downloaded raw data. | can't test yet (OneTick isn't running yet) | [server/parsers/IEX/data/iex_downloads/DEEP/readme.md:1](../../server/parsers/IEX/data/iex_downloads/DEEP/readme.md#L1) | Placeholder only; no download performed. | Document storage/retention separately if this workflow is retained. |
| D20 — `server/parsers/IEX/data/one_tick_parsed/readme.md` | doc | Placeholder for parsed data. | can't test yet (OneTick isn't running yet) | [server/parsers/IEX/data/one_tick_parsed/readme.md:1](../../server/parsers/IEX/data/one_tick_parsed/readme.md#L1) | Placeholder only; no generated/private rows inspected for this item. | Add a schema/manifest reference after loader agreement. |
| D21 — `server/parsers/CME/README.md` | doc | CME parser/native loader and SBE artifact setup. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/README.md:1-12](../../server/parsers/CME/README.md#L1) | Provides context for S02/S03 CME dependency; no decoder/loader execution. | Confirm loaded CME contract/date and maintained parser. |
| D22 — `server/parsers/CME/Data/README.md` | doc | CME raw-data placeholder. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/Data/README.md:1](../../server/parsers/CME/Data/README.md#L1) | No data access or parser run. | Link to dataset manifest when one exists. |
| D23 — `server/parsers/CME/CME_parser_with_headers/README.md` | doc | Generated-header decoder notes. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/CME_parser_with_headers/README.md:1-8](../../server/parsers/CME/CME_parser_with_headers/README.md#L1) | External SBE setup not fetched or executed. | Pin schema/tool versions before ingestion testing. |
| D24 — `server/parsers/CME/CME_parser_manual/MKTData/README.MD` | doc | Legacy market-data dependency placeholder. | can't test yet (OneTick isn't running yet) | [server/parsers/CME/CME_parser_manual/MKTData/README.MD:1](../../server/parsers/CME/CME_parser_manual/MKTData/README.MD#L1) | No Python prototype setup instructions or runtime evidence. | Document which prototype remains relevant and its external dependencies. |
| D25 — `server/parsers/NYSE/Data/README.MD` | doc | NYSE raw-data placeholder. | can't test yet (OneTick isn't running yet) | [server/parsers/NYSE/Data/README.MD:1](../../server/parsers/NYSE/Data/README.MD#L1) | Background only; no parsing/loading run. | Link to dataset manifest if NYSE enters Python query scope. |
| D26 — `server/parsers/universal/src/exchanges/cme/README.md` | doc | Labels universal CME work unfinished and points to alternative. | can't test yet (OneTick isn't running yet) | [server/parsers/universal/src/exchanges/cme/README.md:1-2](../../server/parsers/universal/src/exchanges/cme/README.md#L1) | Static disclaimer only; not evidence alternative decoder works. | Keep prototype/maintained-path distinction explicit. |
| D27 — `server/parsers/universal/src/exchanges/nyse/README.md` | doc | Labels universal NYSE work unfinished and points to alternative. | can't test yet (OneTick isn't running yet) | [server/parsers/universal/src/exchanges/nyse/README.md:1-2](../../server/parsers/universal/src/exchanges/nyse/README.md#L1) | Static disclaimer only; no parser run. | Confirm supported ingestion path before query examples for NYSE. |
| D28 — `server/utils/Readme.md` | doc | Python/C++/shell logger usage. | can't test yet (OneTick isn't running yet) | [server/utils/Readme.md:9-22](../../server/utils/Readme.md#L9) versus [server/utils/logger.py:8-18](../../server/utils/logger.py#L8) | Python snippet assumes sys and a constructed logger; incomplete as standalone copy/paste. No logger run. | Show imports and Log() construction explicitly in a future documentation fix. |
| D29 — `server/benchmarks/BASELINE.md` | doc | Historical parser baseline and input-format caveats. | can't test yet (OneTick isn't running yet) | [server/benchmarks/BASELINE.md:3-6](../../server/benchmarks/BASELINE.md#L3); [server/benchmarks/BASELINE.md:110-113](../../server/benchmarks/BASELINE.md#L110) | Prior measurements are attributed historical evidence, not an audit test of Python/OneTick. | Keep parser performance evidence separate from query acceptance. |
| D30 — `server/parsers/notebooks/explore_onetick_data_jupyter_preview.html` | doc | Generated HTML notebook preview with embedded outputs. | can't test yet (OneTick isn't running yet) | [server/parsers/notebooks/explore_onetick_data_jupyter_preview.html:13237](../../server/parsers/notebooks/explore_onetick_data_jupyter_preview.html#L13237); source notebook S08. | Export/API marker inspected; saved output does not establish reproducibility. Full rendering not validated. | Regenerate only after authorized notebook validation; do not treat preview as a separate query. |

### Absent expected items — 10 items

These are distinct gaps at the audited revision, not invented existing files. M04–M06 are external distribution dependencies; M05 and M06 belong to inactive optional demonstrations. M10 is an external utility referenced by a document. None implies that a licensed installation or a teammate's machine lacks the artifact.

| ID / item or path | Type | Purpose | Primary status | Source evidence | Test evidence / reason untested | Next action |
|---|---|---|---|---|---|---|
| M01 — `Expected: reproducible Python/OneTick environment runbook` | missing expected item | Verified interpreter/API ABI, dependency versions and per-entry-point import paths. | missing | [client/Readme.md:7-22](../../client/Readme.md#L7); [server/src/README_example.md:6-16](../../server/src/README_example.md#L6); [server/src/example.py:17-35](../../server/src/example.py#L17) | Only partial/hardcoded setup exists; no complete verified version matrix found. | Will + Asher: publish verified environment contract at first runtime milestone. |
| M02 — `Expected: deployed database/symbol/date/tick-type manifest` | missing expected item | Authoritative available data and timezone/schema contract. | missing | [server/readme.md:64-82](../../server/readme.md#L64); [client/OMD/queries/test.py:33-46](../../client/OMD/queries/test.py#L33); [client/OMD/queries/VWAPDemo.py:40-48](../../client/OMD/queries/VWAPDemo.py#L40) | Locator templates and historical query dates do not prove deployed coverage. | Asher: record actual database aliases, symbols, dates, tick types and timestamp basis. |
| M03 — `Expected: safe auth provisioning and optional-auth contract` | missing expected item | Explain protected credentials module and authenticate-versus-query usernames. | missing | [server/src/example.py:36-39](../../server/src/example.py#L36); [server/src/example.py:71-73](../../server/src/example.py#L71) | No credentials module or provisioning guide found; no secrets accessed. Module may be supplied privately. | Asher + Will: define protected provisioning and optional auth behavior; never commit values. |
| M04 — `Expected external artifact: AGGREGATION_EXAMPLES.otq` | missing expected item | Vendor VWAP query and verified parameter/schema contract. | missing | [client/OMD/queries/VWAPDemo.py:40-47](../../client/OMD/queries/VWAPDemo.py#L40) | Not present in checkout; may be supplied by licensed installation. Runtime availability unverified. | Asher supplies vendor artifact; Will documents actual query parameters after inspection. |
| M05 — `Expected external artifact: util/onetick_util.otq` | missing expected item | Optional commented passthrough demo dependency. | missing | [server/src/example.py:230](../../server/src/example.py#L230) | No such .otq in checkout; optional example is inactive. | Locate licensed distribution asset or retire optional example later. |
| M06 — `Expected external artifact: read_BARS_1MIN.otq` | missing expected item | Optional commented getBARS demo dependency. | missing | [server/src/example.py:232-235](../../server/src/example.py#L232) | No such .otq in checkout; commented parameters are not a verified deployed contract. | Obtain actual asset/contract before offering a runnable bars example. |
| M07 — `Expected: Strategy Studio shared-library deployment instructions` | missing expected item | Make S05 resolvable for S07 without relying on undocumented paths. | missing | [strategystudio/OMD/queries/example.py:41](../../strategystudio/OMD/queries/example.py#L41); actual module [server/src/onetick_library_queries_common.py:1-4](../../server/src/onetick_library_queries_common.py#L1) | No sibling module or documented cross-directory import setup found. External PYTHONPATH remains unknown. | Will: document approved module packaging/import location at onboarding milestone. |
| M08 — `Expected: active PRL loader schema` | missing expected item | Required ingestion mapping for price-level/order-book demos. | missing | [server/dataloaders/generic:3-20](../../server/dataloaders/generic#L3); [server/dataloaders/format.cfg:1-7](../../server/dataloaders/format.cfg#L1) | Only T mapping is active; PRL is commented out. No claim about data already on any server. | Asher: agree PRL schema and parser column alignment before loading. |
| M09 — `Expected: authorized query acceptance evidence and regression checks` | missing expected item | Reproducible query success, empty-result controls and named failure evidence. | missing | [server/tests/vagrant_install_test.py:1-42](../../server/tests/vagrant_install_test.py#L1); [docs/ONETICK_SS_SETUP_NOTES.md:17-25](../../docs/ONETICK_SS_SETUP_NOTES.md#L17) | Existing tests only check setup packages; no fresh OneTick response evidence collected. | Will + Xinning: record small approved queries and negative controls at first runtime milestone. |
| M10 — `Expected external artifact: check_parsed.py or reproducible validation instructions` | missing expected item | Validation utility referenced by the setup notes. | missing | [docs/ONETICK_SS_SETUP_NOTES.md:128](../../docs/ONETICK_SS_SETUP_NOTES.md#L128); [docs/ONETICK_SS_SETUP_NOTES.md:146](../../docs/ONETICK_SS_SETUP_NOTES.md#L146) | Referenced external tools/check_parsed.py is absent in repo. Its prior run was not reproduced. | Asher: preserve a safe, reviewable validator or document equivalent checks later. |

## What's there

There are **seven OneTick-facing Python files**: three client demos, two server query modules and two Strategy Studio copies (S01–S07). The notebook (S08) adds PRL snapshot/visualization code. Twelve other Python files support ingestion, setup and logging (S09–S20). The two bundled `.otq` files (S21–S22) contain several named queries, including file-writing branches that are unsuitable for this audit's read-only examples.

The common library's documented passthrough/filter/bar function names and signatures match source (D10, D11, S05). Client result conversion through `result.output(symbol).data` is directly evidenced (S01, S03, S06). Configuration templates name `IEX`, and ingestion schemas name active `T` ticks; these are source facts, not proof that a server has that data. Setup notes and a parser benchmark exist, but their historical results are not current OneTick query acceptance.

### Configuration and import dependencies

| Area | Evidence and implication |
|---|---|
| Client bootstrap | [client test:7–30](../../client/OMD/queries/test.py#L7) sets installation/config/library paths before importing `onetick.query`; pandas and numpy are also imported. Running it would mutate its process environment and query immediately. |
| Server bootstrap | [runner:17–41](../../server/src/example.py#L17) imports `pyomd`, `onetick.query`, pandas and pytz, creates a singleton library object and imports S05. Do not import this runner just to reuse helpers in a read-only setup check. |
| Strategy Studio runner | [copy:17–41](../../strategystudio/OMD/queries/example.py#L17) uses a different root. S05 exists only under `server/src/`; a successful import from the copy requires an additional documented module path or deployment. A failure at that import was not observed. |
| Database definition | [server guide:67–82](../../server/readme.md#L67), [locator template:4–10](../../server/dataloaders/example_locator.server#L4) and [wrapper:30](../../server/parsers/IEX/download_parse_load.sh#L30) identify `IEX`; the guide also defines `CME`. Templates are not a deployed database manifest. |
| Ingestion schema | [format.cfg:1–7](../../server/dataloaders/format.cfg#L1) selects symbol column 5, time column 0 and UTC. [generic:3–20](../../server/dataloaders/generic#L3) defines active `T` and only commented PRL mapping. |
| Parser layout drift | [iex_parser.cpp:117–118](../../server/parsers/IEX/src/iex_parser.cpp#L117) writes headers including Message ID; [lines 290–329](../../server/parsers/IEX/src/iex_parser.cpp#L290) prepend capture/send times to decoder strings without that ID. [decode_messages.cpp:86–87](../../server/parsers/IEX/src/decode_messages.cpp#L86) and [125–131](../../server/parsers/IEX/src/decode_messages.cpp#L125) place tick type then symbol after event time. Current emitter rows therefore shift the symbol relative to the template. No private CSV was used to infer this. |
| Environment modules | [download/parse:9–17](../../server/parsers/IEX/src/download_and_parse.py#L9), [loader:9–16](../../server/parsers/IEX/src/load.py#L9) and [logger:4–10](../../server/utils/logger.py#L4) load dotenv. Variable names include `UTILS_DIR_PATH`, `IEX_PARSER`, `IEX_PARSER_SPLIT`, `ONE_TICK_PARSED`, `INSTALL_DIR`, `ASCII_LOADER`, `ONE_TICK_CONFIG` and `LOG_FILE_PATH`; values were not read from `.env`. |

## What's broken

There are **15 affected inventory items: 5 scripts/query notebooks and 10 documents**. A single defect may affect several copied documents/scripts; this is an item count, not a count of independent bugs.

### Reported weekend-date behavior — confirmed dates; runtime outcome unverified

S01 [line 36](../../client/OMD/queries/test.py#L36) requests `2024-10-05 05:30` through `2024-10-06 16:00`. Standard-library weekday calculation confirms Saturday/Sunday. Its active call uses `IEX::AAPL` and `T` ticks. Empty ordinary equity-session results may be expected; an empty frame alone would not diagnose failure. No query was run, and no claim is made about actual stored weekend records or server timezone. S06 instead requests `2023-10-02`, a Monday, at [line 36](../../strategystudio/OMD/queries/test.py#L36). Dates must match an actual loaded manifest before either can test a load. The categorical “will return nothing” statement in D05 is not adopted as a test result.

### Database naming — confirmed source mismatch; live mapping unverified

S04 and S07 each use `IEX_DATA::AAPL` at line 228. `IEX_DATA` is the database portion of that full identifier; `AAPL` is the symbol portion. The source templates and loader wrapper use database `IEX`, and S01/S06 construct `IEX::AAPL`. This is a confirmed disagreement among source files; whether `IEX_DATA` exists as a separate database or configured alias on a live server remains unverified.

The actual common-library file is `server/src/onetick_library_queries_common.py` (S05). It contains **no `IEX_DATA::AAPL` reference**; its only import is `onetick.query`, and it accepts database arguments in its symbol builder. The reported attribution of the identifier to that library is **not supported by this revision**. Do not blindly replace identifiers until the deployed locator/symbology and entitlements are confirmed. S04/S07 are classified broken independently because of their credentials branch.

### Credentials inside a triple-quoted string — confirmed conditional failure

In both runners, lines 36–40 put the credentials import and authentication setters inside a standalone triple-quoted string. It is not executable import code (and is not a module docstring in Python's strict sense because it is not the first statement). AST inspection confirms no executable `onetick_security_credentials` import in either file; S05 does not supply that binding via the wildcard import.

After normal dependencies/imports succeed, a call with a **string** `query` takes `if isinstance(query, str)` at line 71. At line 73, evaluating `onetick_security_credentials.username_query` would raise `NameError` before `otq.run` is invoked, absent an externally injected global binding. This was **not reproduced by running the branch**. The graph-query branch does not execute that expression; its corresponding username line is commented out. Authentication setters name `username_authentication` and `password_authentication`; the query branch names `username_query`. No values or credentials files were inspected.

The string branch also uses times/symbols stored in the `.otq` rather than forwarding the wrapper's `symbols`, `query_start_time` and `query_end_time` arguments. Those omitted overrides are branch behavior visible at line 73, not an invented vendor API rule. The graph branch accepts `print_head_flag` but calls `print_query_result(query_result)` without forwarding it at [line 113](../../server/src/example.py#L111); the documented “head” option therefore needs branch-specific review.

### Outdated Group 03 references — precise local evidence

No external destination was contacted, so “stale” means wrong repository/path attribution in these onboarding instructions, not an observed HTTP/SSH failure.

| Source | Exact stale reference |
|---|---|
| `client/Readme.md:5,22` | `\group_03_project\client\OMD\queries` |
| `server/readme.md:14` | `git@gitlab.engr.illinois.edu:ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project.git` |
| `server/readme.md:17` | `https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/docs/vagrant_setup.pptx?ref_type=heads` |
| `server/readme.md:19,31,33` | `group_03_project/server/` |
| `server/dataloaders/README.md:34` | `\group_03_project\server\src` |
| `server/parsers/IEX/src/README.md:36` | `/group_03_project/server/parsers/IEX/README.md` |

The external OneTickSSTest URL in `strategystudio/README.md:45` also contains Group 03, but it is presented as a separate upstream strategy dependency. Its intended ownership/access is **unverified**, so Group 03 in that URL alone is not classified as a broken link.

### MergeDatabases.py — inspected, no proven API failure

S02 performs read-time merges, not database writes. Its initial graph filters price/size branches, then it discovers IEX/CME PRL symbols and runs a combined graph. Dates span July 16–31, 2023. The source does not establish that those databases/dates are loaded. Concerns to validate are `GraphQuery` availability, IF/ELSE branch-label semantics, whether returned symbol names are fully qualified, and the fixed-width `astype('U25')` conversion at line 55, which can truncate strings longer than 25 characters. None was observed failing; the primary status remains untested. A Sunday start in a multi-day CME/equity query is not itself proof of failure.

### VWAPDemo.py — inspected, vendor contract unavailable

S03 calls `AGGREGATION_EXAMPLES.otq::VWAP_and_Running_VWAP` for IEX and CME. That file is absent from the checkout and is expected from the licensed distribution. D07 claims a default `TRD` tick type and says IEX has PRL; neither the vendor default nor deployed tick availability can be confirmed from the missing asset. The active loader mapping here uses `T`. This is an unresolved contract/tick-type issue, **not a confirmed vendor-query defect**. Do not invent a parameter to change tick type, and do not treat price-level sizes as trade volume without an agreed definition.

### Additional confirmed source/document defects

- S08 computes a `where_clause` from `timestamps_to_match`, but its `WhereClause` is commented out at raw notebook line 77 (code cell 0, source line 59). The helper therefore ignores that filter when constructing the graph. Saved plots/results do not test the claimed timestamp-selection behavior.
- S11's two `subprocess.run("export ...", shell=True)` calls at lines 57–58 each run in their own shell; neither can update the later loader process's environment. If `ONE_TICK_CONFIG` is already inherited correctly, that may mask the issue. Loader exit status is not checked before optional deletion at lines 78–86. No loader or deletion was run.
- S14 fails `ast.parse` with `SyntaxError` at line 29: `if ip. == dpkt.ip.IP_PROTO_UDP:`. This is observed syntax-analysis evidence, not a OneTick/runtime test.
- D04 gives a Python logger default inconsistent with S18. D06–D08 have the stale paths/tick-type mismatch above; D08 additionally points to `parser/IEX` rather than `parsers/IEX`.
- D09 and D11 advertise the runner's `.otq` support without the required credentials-binding condition; D09 ends with an unfinished bash fence.
- D13's `[KNOWN_ISSUES.md](KNOWN_ISSUES.md)` at line 13 resolves relative to `docs/`, where that target is absent. Historical “validated output” assertions at lines 128–144 do not establish the schema of current source; the external validation tool is M10.
- D16's example load command names `IEX_20231002_trd.csv`; only `20231002_trd.csv` exists under its referenced directory. D17 recommends `--symbols` but the actual Python CLI and wrapper use singular `--symbol`.
- D18 claims original PCAPs are removed after parsing; S10's removal lines 90–94 are comments. This is a documentation/source disagreement, not an observed deletion.

### Standalone status lines — broken items

### S04 — server/src/example.py

Status: broken

### S07 — strategystudio/OMD/queries/example.py

Status: broken

### S08 — server/parsers/notebooks/explore_data.ipynb

Status: broken

### S11 — server/parsers/IEX/src/load.py

Status: broken

### S14 — server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_custom.py

Status: broken

### D04 — SETUP_NOTES.md

Status: broken

### D06 — client/Readme.md

Status: broken

### D07 — client/OMD/queries/README.md

Status: broken

### D08 — server/readme.md

Status: broken

### D09 — server/src/README_example.md

Status: broken

### D11 — server/src/Readme.md

Status: broken

### D13 — docs/ONETICK_SS_SETUP_NOTES.md

Status: broken

### D16 — server/dataloaders/README.md

Status: broken

### D17 — server/parsers/IEX/README.md

Status: broken

### D18 — server/parsers/IEX/src/README.md

Status: broken

## What's missing

M01–M10 are the separate absence entries in the inventory. The immediate gaps are a verified Python/API setup contract, an actual loaded dataset manifest, safe authentication provisioning, vendor-query contracts, a documented cross-directory shared-module deployment, active PRL loading, and reproducible query acceptance evidence. These are not closed by writing illustrative snippets.

The repository already supplies basic examples; the gap is **verified applicability to this environment and data**. [PYTHON_QUERY_EXAMPLES.md](PYTHON_QUERY_EXAMPLES.md) supplies small source-derived illustrations for a bounded single-symbol query, result inspection and filtering, plus an honest `.otq` outline. No unverified signatures or guessed PRL/VWAP parameters were added.

**Recommendations, distinct from confirmed absence:** choose a canonical runner/guide; reduce duplicate bootstrap code; parameterize dates/database names; document empty results versus missing symbol outputs; add bounded schema-aware smoke checks; document timezone, exclusive end time and nanosecond handling; label writing/export utilities clearly. These are proposed future improvements, not implementations in this audit.

### Standalone status lines — missing expected items

### M01 — Expected: reproducible Python/OneTick environment runbook

Status: missing

### M02 — Expected: deployed database/symbol/date/tick-type manifest

Status: missing

### M03 — Expected: safe auth provisioning and optional-auth contract

Status: missing

### M04 — Expected external artifact: AGGREGATION_EXAMPLES.otq

Status: missing

### M05 — Expected external artifact: util/onetick_util.otq

Status: missing

### M06 — Expected external artifact: read_BARS_1MIN.otq

Status: missing

### M07 — Expected: Strategy Studio shared-library deployment instructions

Status: missing

### M08 — Expected: active PRL loader schema

Status: missing

### M09 — Expected: authorized query acceptance evidence and regression checks

Status: missing

### M10 — Expected external artifact: check_parsed.py or reproducible validation instructions

Status: missing

## Can't test yet

All live-query behavior is blocked: client `T` passthrough, each runner's graph and string branches, common-library builders, IEX/CME discovery/merge, vendor VWAP, PRL notebook/order books, streaming callbacks and Strategy Studio replay. Even scripts marked broken have remaining runtime behavior that was not exercised. No claim is made that all the untested items would work after installing OneTick.

Supporting parsers/downloaders/loaders/utilities, the VM dependency tests, binary document rendering and all documented setup flows were also not executed. They were included for traceability, not permission to mutate files or load databases. Existing `.otq` text-export branches and Python CSV writers must stay out of the read-only query run.

### Standalone status lines — existing untested items

### S01 — client/OMD/queries/test.py

Status: can't test yet (OneTick isn't running yet)

### S02 — client/OMD/queries/MergeDatabases.py

Status: can't test yet (OneTick isn't running yet)

### S03 — client/OMD/queries/VWAPDemo.py

Status: can't test yet (OneTick isn't running yet)

### S05 — server/src/onetick_library_queries_common.py

Status: can't test yet (OneTick isn't running yet)

### S06 — strategystudio/OMD/queries/test.py

Status: can't test yet (OneTick isn't running yet)

### S09 — server/parsers/IEX/src/download_iex_pcaps.py

Status: can't test yet (OneTick isn't running yet)

### S10 — server/parsers/IEX/src/download_and_parse.py

Status: can't test yet (OneTick isn't running yet)

### S12 — server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser.py

Status: can't test yet (OneTick isn't running yet)

### S13 — server/parsers/CME/CME_parser_manual/MKTData/python/mdp_parser_new.py

Status: can't test yet (OneTick isn't running yet)

### S15 — server/parsers/CME/CME_parser_manual/MKTData/python/sbe_mdp_parser.py

Status: can't test yet (OneTick isn't running yet)

### S16 — server/parsers/NASDAQ_ITCH/src/rishi-pcap-decoder/decode.py

Status: can't test yet (OneTick isn't running yet)

### S17 — server/tests/vagrant_install_test.py

Status: can't test yet (OneTick isn't running yet)

### S18 — server/utils/logger.py

Status: can't test yet (OneTick isn't running yet)

### S19 — server/utils/which_bash.py

Status: can't test yet (OneTick isn't running yet)

### S20 — server/utils/__init__.py

Status: can't test yet (OneTick isn't running yet)

### S21 — client/OMD/client_data/otqs/pass.otq

Status: can't test yet (OneTick isn't running yet)

### S22 — strategystudio/OMD/client_data/otqs/pass.otq

Status: can't test yet (OneTick isn't running yet)

### D01 — README.md

Status: can't test yet (OneTick isn't running yet)

### D02 — ADAPTER_MAP.md

Status: can't test yet (OneTick isn't running yet)

### D03 — ADAPTER_MAP.pdf

Status: can't test yet (OneTick isn't running yet)

### D05 — KNOWN_ISSUES.md

Status: can't test yet (OneTick isn't running yet)

### D10 — server/src/README_OneTick_library_queries.md

Status: can't test yet (OneTick isn't running yet)

### D12 — docs/Readme.md

Status: can't test yet (OneTick isn't running yet)

### D14 — docs/vagrant_setup.pptx

Status: can't test yet (OneTick isn't running yet)

### D15 — strategystudio/README.md

Status: can't test yet (OneTick isn't running yet)

### D19 — server/parsers/IEX/data/iex_downloads/DEEP/readme.md

Status: can't test yet (OneTick isn't running yet)

### D20 — server/parsers/IEX/data/one_tick_parsed/readme.md

Status: can't test yet (OneTick isn't running yet)

### D21 — server/parsers/CME/README.md

Status: can't test yet (OneTick isn't running yet)

### D22 — server/parsers/CME/Data/README.md

Status: can't test yet (OneTick isn't running yet)

### D23 — server/parsers/CME/CME_parser_with_headers/README.md

Status: can't test yet (OneTick isn't running yet)

### D24 — server/parsers/CME/CME_parser_manual/MKTData/README.MD

Status: can't test yet (OneTick isn't running yet)

### D25 — server/parsers/NYSE/Data/README.MD

Status: can't test yet (OneTick isn't running yet)

### D26 — server/parsers/universal/src/exchanges/cme/README.md

Status: can't test yet (OneTick isn't running yet)

### D27 — server/parsers/universal/src/exchanges/nyse/README.md

Status: can't test yet (OneTick isn't running yet)

### D28 — server/utils/Readme.md

Status: can't test yet (OneTick isn't running yet)

### D29 — server/benchmarks/BASELINE.md

Status: can't test yet (OneTick isn't running yet)

### D30 — server/parsers/notebooks/explore_onetick_data_jupyter_preview.html

Status: can't test yet (OneTick isn't running yet)

## Prioritized gap backlog — recommended work only

| Priority / severity | Gap or affected items | Recommended fix | Dependencies | Suggested owner / next milestone |
|---|---|---|---|---|
| P0 / blocker | M01, M02, M09: environment, manifest, acceptance evidence | Establish the approved licensed environment; record exact Python/OneTick versions, config context, database/symbol/tick/date coverage and one short successful read. | Course artifacts/access, compatible x86 runtime, approved test target. | Asher (environment/data), Will (Python), Xinning (acceptance); before any runtime claim. |
| P0 / blocker for order books | M08, S08, D02/D17: PRL and column contract | Reconcile emitter/header/loader indices; implement and verify active PRL mapping; agree capture/event-time basis; repair ignored notebook filter. | Authoritative vendor PRL schema and controlled loader validation, separately authorized. | Asher with parser owner Evan; before PRL examples or replay. |
| P1 / high | S04, S07, M03, M07, D09/D11 | Make optional authentication explicit and bind credentials safely; document shared-module deployment; verify string-query branch without exposing values. | Approved protected auth provisioning and source-change authorization. | Will + Asher; first Python repair milestone. |
| P1 / high for smoke testing | S01, S06, D05/D07, M02 | Use manifest-backed symbol/date/tick inputs; document weekend negative control and correct T/PRL labels. | A confirmed loaded dataset and timezone. | Will + Xinning; first runtime acceptance pass. |
| P1 / medium | D06/D08/D13/D16/D17/D18 | Correct repository links, relative issue link, example filename, CLI flag and cleanup statements; finish D09 fence. | Separate authorization to edit existing files; no network lookup needed for local-path fixes. | Will; next docs-fix review. |
| P1 / medium | S11 | Pass environment to the actual loader subprocess; check exit status before optional deletion. | Asher's ingestion test environment and explicit write/load authorization. | Asher; before next database load. |
| P2 / medium | S02/S03, M04–M06 | Inspect actual installed API/vendor queries; confirm symbol routing/qualification and variable-width symbols; document valid VWAP trade schema. | Small IEX/CME dataset, vendor assets and entitlements. | Will + Asher; after basic query acceptance. |
| P2 / medium | S14 and legacy CME variants | Repair syntax only if prototype is retained; select maintained decoder and pin schema/dependencies. | Decoder ownership decision and approved fixtures. | CME/parser owner; before reusing legacy ingestion. |
| P2 / low | D04/D28, M10, duplicate docs, generated artifacts | Correct logger setup/defaults; preserve validator; choose canonical documents and refresh exports after validation. | Owner review and non-sensitive reproducible inputs. | Will + Asher; documentation consolidation milestone. |

## Later verification plan — not executed

The following are instructions for a future approved session, not commands run by this audit.

1. Obtain permission for runtime reads, identify the approved test environment and confirm that no production target is selected. Record commit, Python/API versions and the loaded manifest (M01/M02). Do not collect environment dumps or credentials.
2. Follow approved installation documentation to establish `onetick.query`/`pyomd`, the configuration context and required pandas/numpy/pytz dependencies. Keep one `OneTickLib(None)` alive per process. Provision auth privately if required; do not import the existing runner merely as a bootstrap.
3. Use Example 1 in the companion file for a short, manifest-backed `IEX::AAPL` `T` interval. Record resolved symbol, requested timezone/interval, output presence, row count, column names and any error class. Do not promise a specific row count. Keep returned tick data out of this report.
4. Repeat an equivalent read via S06 and an approved adaptation of S01, with matching inputs and installation paths. Only then compare the original weekend interval as a negative control; distinguish “no ticks” from “no symbol output”, entitlement errors and connection errors.
5. After source fixes are separately approved, verify both runners' graph and string branches, auth-required/auth-optional behavior, head-printing behavior, date forwarding and result-key behavior. Check the approved shared-module import path for S07 before attributing later failures to credentials.
6. For S02, first test known IEX and CME symbols individually over tiny matching windows; confirm actual `FindDbSymbols` results and branch API semantics; avoid truncation before testing combined read-time merges.
7. For S03, inspect the actual licensed vendor query, named query and parameter declarations before invoking it. Confirm valid trade fields/tick type and date coverage, and compare a tiny case to the agreed VWAP definition. Do not guess parameters from D07.
8. For S08/S05 order-book builders, first confirm the active PRL schema and timestamp convention. Check that returned snapshot timestamps meet the requested filter. Full notebook replay and plots follow only after a bounded query succeeds. Streaming requires separate explicit approval and a time limit.
9. Record command/snippet, revision, inputs, return/error evidence and reproducible outcome per item. Change a primary status to `works` only for the specific item actually exercised successfully. Keep dependency-test success separate from live-query success.

No loader, download, VM provisioning, file-export query or cleanup operation is authorized by that read-only plan.

## Coverage and output validation

| Inventory category | works | broken | missing | can't test yet (OneTick isn't running yet) | Total |
|---|---:|---:|---:|---:|---:|
| Scripts/query definitions (19 .py + 1 notebook + 2 .otq) | 0 | 5 | 0 | 17 | 22 |
| Documents (27 Markdown + 1 PDF + 1 PPTX + 1 HTML export) | 0 | 10 | 0 | 20 | 30 |
| Absent expected items | 0 | 0 | 10 | 0 | 10 |
| **Total** | **0** | **15** | **10** | **37** | **62** |

Validation checks cover all baseline Python/Markdown/query-definition paths, exactly one inventory row and standalone primary status per item, existing citation targets and source-line bounds, Markdown fence balance in the two outputs, and syntax parsing of the illustrative Python blocks without executing them. New output paths are limited to:

- `docs/week1-python-audit/PYTHON_DOCS_GAP_LIST.md`
- `docs/week1-python-audit/PYTHON_QUERY_EXAMPLES.md`

Final repository status/diff checks are used to confirm only those two new files appear and existing tracked files remain unchanged. Nothing is staged. The audit stops here; it does not begin Spec 2.
