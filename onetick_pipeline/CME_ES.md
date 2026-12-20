# CME ES pilot on FIN556

Run in the VM as astew24 with OneTick access.

```bash
python3 /student_work/astew24/cme-es310.pyz
```

The fixed test reads the first 8 million packets from the April 30, 2025 14:00 UTC Globex A capture. It streams decompression and saves only 310IA traffic (224.0.31.1 port 14310) to a new private session in /student_work/$USER. The multicast endpoint comes from the supplied production config.xml dated December 18, 2026. The April capture was checked for traffic and sequence continuity. An existing uncompressed sample from the same interval can be supplied with --sample PATH.

The parser selects numeric SecurityID 4916. The mapping to ESM5 is based on [Databento's GLBX.MDP3 example](https://www.databento.tech/docs/examples/symbology/parent-symbology). The pilot assumes a 0.01 display factor, quarter-point ticks and $50 per point. No daily security master is loaded. Verify mappings and units separately before extending to other dates or products.

OneTick stores T trades and CME_LEVELS outright updates for CME::ESM5. MESSAGE_ID is a synthetic unique row key. WIRE_ID preserves Evan's message number and RPT_SEQ is the instrument report sequence. The adapter compares every normalized field with PASSTHROUGH query results. The session folder includes parser.log, load.log, the archive, configuration, native and normalized CSVs, summary.json and replay.html. Open the printed file URL in Firefox on the VM.

The replay reconstructs observed outright ranks in Python after querying OneTick. No starting snapshot is available. Unseen ranks remain unknown. The replay uses completed event flags with known positive sizes and an uncrossed spread. It can skip quotes and does not independently validate the full order book. It excludes implied depth. The sample strategy buys one contract at the first available ask and sells at the first observed bid at or after the selected hold. Fees default to zero. Fills assume immediate execution. This tests the pipeline only.

## Local build

From pipeline/ run python3 build_cme.py /path/to/config.xml with IE421_REPO pointing to the checkout containing server/dataloaders. Run python3 -m unittest test_cme_es -v for the synthetic C++ parser and depth tests. Building creates output/cme-es310.pyz locally and transfers nothing.
