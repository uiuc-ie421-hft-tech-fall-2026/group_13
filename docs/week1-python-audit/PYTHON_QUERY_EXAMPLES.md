# Week 1 — repository-grounded Python query examples

These examples accompany the [audit inventory and gap list](PYTHON_DOCS_GAP_LIST.md) at revision `74d7293ca7fd753dd5076472a847bfb72d06a5a6`, audited **2026-11-13 (America/Chicago)**.

Every example is **Illustrative — not runtime-tested**. No query, import of a repository module, service startup, package installation, configuration change or data load was performed. Examples are Markdown blocks only. They contain no credentials, network endpoints, database writes or file mutation.

## Before adapting an example

Use an authorized OneTick environment whose client/configuration and licensed server have already been prepared by the environment owner. There is no evidence here of a usable local runtime. The audit's setup/manifest/auth/acceptance gaps (M01–M03, M07–M09) remain open.

The source demonstrates:

- `import onetick.query as otq` and `otq.OneTickLib(None)` in [S01, client test:24–30](../../client/OMD/queries/test.py#L24). Keep the library object alive and create only one instance in a Python process, as [S04, runner:35](../../server/src/example.py#L35) instructs.
- Configuration through `ONE_TICK_CONFIG`, library search paths and installation-specific bootstrap code in [client test:7–21](../../client/OMD/queries/test.py#L7) and [runner:17–34](../../server/src/example.py#L17). Those paths differ among entry points and are not copied here as a supposedly portable setup. Do not run or import the existing scripts merely to establish an environment: they change their process environment and some invoke queries immediately.
- pandas conversion from `result.output(symbol).data` in [S06, Strategy Studio test:32–37](../../strategystudio/OMD/queries/test.py#L32).
- The `timezone` keyword for `otq.run` in [runner:94–108](../../server/src/example.py#L94). Existing client demos omit it, leaving their time interpretation dependent on the runtime/configuration. Set it deliberately for a verified dataset.
- The local format template's `T` tick type in [generic:3–8](../../server/dataloaders/generic#L3). `T`, the common library's default `TRD`, and order-book `PRL`/`PRL_FULL` are distinct strings. Do not substitute among them without checking the actual schema.

Confirm the installed Python/OneTick API compatibility, required dependencies, configuration context, access permissions, available symbols, tick types and loaded dates before adapting these blocks. The repository does not establish a validated package/version lock. Authentication may need additional protected provisioning (see below); the examples assume that prerequisite has already been satisfied.

## Database identifier finding: IEX and IEX_DATA::AAPL

`IEX` is a database identifier in the [locator template:4](../../server/dataloaders/example_locator.server#L4). Client scripts combine database and symbol into identifiers such as `IEX::AAPL` ([S01:42–46](../../client/OMD/queries/test.py#L42)). In `IEX_DATA::AAPL`, `IEX_DATA` is the database portion and `AAPL` is the symbol portion.

Both runner copies use `IEX_DATA::AAPL` ([S04:228](../../server/src/example.py#L228), [S07:228](../../strategystudio/OMD/queries/example.py#L228)), while the templates and basic client scripts use `IEX`. The actual shared library, `server/src/onetick_library_queries_common.py`, has no such hardcoded `IEX_DATA` reference.

This is a finding to verify against the deployed locator/symbology. The examples below derive `IEX::AAPL` from the client scripts; they do not implement or prescribe a blanket rename of the runner identifier. A live `IEX_DATA` database or alias has neither been confirmed nor ruled out.

## Example 1 — bounded single-symbol query and result inspection

**Illustrative — not runtime-tested**

Inventory: **S01, S06, S04; D16; M01, M02, M09**.

Sources: [client test:32–37,42–46](../../client/OMD/queries/test.py#L32), [Strategy Studio test:32–37](../../strategystudio/OMD/queries/test.py#L32), [runner:94–108](../../server/src/example.py#L94), [loader guide:30–32](../../server/dataloaders/README.md#L30).

The repository's sample-data/loading guide and S06 both use **2023-10-02**, a Monday. The short interval below is inside that example day; it is a candidate market-data window, not proof that any ticks were loaded. S01's original October 5–6, 2024 weekend interval is unsuitable as the sole positive smoke test. Confirm the actual loaded day and timezone first, then adapt `start`/`end` to a small interval in that day. For the current Group 13 dataset, setup notes identify 2026-11-03 as an intended load day, but [D13:17–25](../../docs/ONETICK_SS_SETUP_NOTES.md#L17) says loading/query-back was not started; no query success on that date is claimed.

```python
from datetime import datetime
import onetick.query as otq
import pandas as pd

# Assumes an already configured and authorized OneTick client process.
lib = otq.OneTickLib(None)  # Keep alive; one instance per Python process.
database = "IEX"           # Confirm against the deployed database manifest.
symbol = database + "::AAPL"
start = datetime(2023, 10, 2, 9, 30)
end = datetime(2023, 10, 2, 9, 31)
timezone = "America/New_York"

query = otq.Graph(otq.Passthrough().tick_type("T"))
result = otq.run(
    query,
    symbols=symbol,
    start=start,
    end=end,
    timezone=timezone,
)
frame = pd.DataFrame(result.output(symbol).data)
print("Rows:", len(frame))
print("Columns:", list(frame.columns))
print("Empty:", frame.empty)
```

The `otq.run` call uses the already configured client to query; no separate fabricated “connect” function is required. Keep the library object alive while querying and inspecting the response.

**Interpretation and limits:**

- A returned frame's row count and column names are observations from that query. The example specifies no expected count or fabricated result. Confirm field names against the actual result/schema before reading price, size or timestamps.
- `frame.empty` means that converted frame has no rows; it does not establish why. A quiet interval, date mismatch, wrong tick type or missing data can be relevant. Errors such as authentication failure, connection failure or missing symbol output must be recorded separately.
- `result.output(symbol)` can only be interpreted after the installed API's output-key behavior is verified. If that lookup fails, preserve the actual error class and inspect the API's documented result contract; do not silently replace the error with an empty frame.
- The runner describes end time as “(almost) always exclusive” ([S04:52–55](../../server/src/example.py#L52)). Verify boundary handling in the installed version before concatenating intervals. Do not assume that printing only a frame's head limits the amount queried.
- The basic client uses the selected symbol's `.output(...).data` interface. The server runner additionally iterates keys with a `.name` attribute ([S04:162–175](../../server/src/example.py#L162)); that is a separate source pattern whose result-object/version compatibility remains untested.

## Example 2 — reuse the source-defined filter builder

**Illustrative — not runtime-tested**

Inventory: **S05, D10, D11; M01, M02, M07, M09**.

Source: [common library:20–32](../../server/src/onetick_library_queries_common.py#L20) defines the exact function name, `tick_type` argument and `tick_filter` argument; [library guide:25–28](../../server/src/README_OneTick_library_queries.md#L25) demonstrates the call.

This block continues Example 1 in the same process and reuses its one library object, symbol, interval and timezone. It also requires the environment owner to make `server/src/onetick_library_queries_common.py` importable by its existing module name. That module is not alongside the Strategy Studio runner (M07); no unsupported package path is invented here.

```python
from onetick_library_queries_common import build_query_passthrough_with_filter

filtered_query = build_query_passthrough_with_filter(
    tick_type="T",
    tick_filter="PRICE > 0 and SIZE > 1",
)
filtered_result = otq.run(
    filtered_query,
    symbols=symbol,
    start=start,
    end=end,
    timezone=timezone,
)
filtered_frame = pd.DataFrame(filtered_result.output(symbol).data)
print("Filtered rows:", len(filtered_frame))
print("Filtered columns:", list(filtered_frame.columns))
```

The source builder's default is `TRD`; this illustration explicitly chooses `T` to match the basic client and active local loader template. The template defines `PRICE` and `SIZE`, but the deployed tick schema and other fields the builder drops/adds remain unverified. Empty filtered results may simply mean no ticks passed the filter. Compare against Example 1 on the same frozen data before diagnosing a defect.

The source also defines `build_query_bars_with_filter(tick_type, tick_filter, bucket_interval, bucket_interval_units)` at [S05:35–50](../../server/src/onetick_library_queries_common.py#L35). That signature is supported by source; accurate bar/VWAP interpretation additionally needs a verified trade schema and volume definition. No PRL-to-trade-volume conversion or unverified aggregation parameter is supplied.

## Example 3 — .otq selection and credentials prerequisites

**Illustrative — not runtime-tested**

This is a **pseudocode outline**, deliberately not a runnable Python call. Inventory: **S03, S04, S07, S21, S22; M03–M07, M09**.

An `.otq` file contains named queries. Source calls identify them with `<file>.otq::<query name>`; graph queries are built in Python instead. Repository evidence supports these assets:

| Asset / named query | What source actually establishes | What still needs confirmation |
|---|---|---|
| `client/OMD/client_data/otqs/pass.otq::pass` | Present. [Lines 2–15](../../client/OMD/client_data/otqs/pass.otq#L2) declare `TICK_TYPE` (default `TRD`) and `SYMBOL` (default `FULL_DEMO_L1::IBM`), and a passthrough root. | Installed API's parameter/date override precedence, configuration and valid target symbol/tick type. File metadata dates are in 2006 at [lines 94–101](../../client/OMD/client_data/otqs/pass.otq#L94). |
| `strategystudio/OMD/client_data/otqs/pass.otq::pass` | Byte-identical copy of the first file. | Same runtime checks; no separate success evidence. |
| `AGGREGATION_EXAMPLES.otq::VWAP_and_Running_VWAP` | S03 references this licensed-distribution file at [lines 40–47](../../client/OMD/queries/VWAPDemo.py#L40). | File is absent in checkout; parameter names, tick defaults, schema and loaded date coverage are not confirmed. |
| `util/onetick_util.otq::passthrough` | Commented optional runner example at [S04:230](../../server/src/example.py#L230). | File absent in checkout; actual query contract unavailable. |
| `read_BARS_1MIN.otq::getBARS` | Commented optional runner example at [S04:232–235](../../server/src/example.py#L232). | File absent in checkout. Commented parameters alone do not establish the installed asset's contract. |

Only the bundled `::pass` query is a proposed read-only candidate here. Its neighboring `pass_2_text` and `show_hidden_2_text` queries use `WRITE_TEXT` ([S21:32–68](../../client/OMD/client_data/otqs/pass.otq#L32)) and are excluded from these examples.

The runner's `otq.run(query, username=..., context=..., query_params=...)` pattern is visible at [S04:71–77](../../server/src/example.py#L71). As committed, that string-query branch has an unbound credentials-module reference: it is broken independently of whether a user actually needs authentication. It also does not forward the wrapper's external symbols/date arguments; do not assume that changing those wrapper arguments bounds a file-based query.

The source names a protected module `onetick_security_credentials` and attributes `username_authentication`, `password_authentication` and `username_query` ([S04:36–39](../../server/src/example.py#L36), [73](../../server/src/example.py#L73)). Authentication and query authorization usernames may serve different purposes. The import/setters are inside a non-executable triple-quoted string. The repository supplies neither that private module nor a verified optional-auth provisioning contract. Obtain the required setup privately from the environment owner; no credential values are needed for this document.

```text
PSEUDOCODE — .otq execution flow requiring a verified installed contract

1. Select a reviewed, read-only .otq file and its exact declared query name.
2. Inspect that actual file's parameters, symbol selection, dates and timezone.
3. Confirm how the installed Python API overrides each of those values.
4. Establish optional/required authentication through approved private setup.
5. Use a verified direct API call or a separately repaired runner branch.
6. Execute one authorized, short, manifest-backed query.
7. Inspect output presence, row count and columns; record errors separately.
```

Until those checks are possible, a fabricated vendor VWAP parameter or an apparently runnable call through the broken string-query wrapper would be misleading.

## Remaining limits and later acceptance

No example claims that the database is reachable, that a symbol/date is loaded, or that results match a particular schema/count. A valid market-session date alone does not guarantee available data. The database naming disagreement, credentials branch, active PRL mapping, vendor assets and shared-module deployment remain findings to resolve, as detailed in the audit.

After an approved runtime becomes available, validate Example 1 first, then Example 2. Inspect `.otq` contracts before adapting Example 3. Capture revision, environment version, approved inputs, observed output metadata/error and reproducible steps before any item can be labeled `works`. None of the snippets authorizes a database load, file export or streaming query.
