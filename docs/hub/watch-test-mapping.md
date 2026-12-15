# Watch test mapping

Transitional: #1878 deletes this file together with the old watcher and its tests. It maps every `def test_` in `tests/jenkins_tools/test_watch*.py` to a scenario `WC-nn` of [watch-contract.md](watch-contract.md), or to a drop reason.

**Made from:** commit `9b49d48607b0bd8436b4f54ce946d0b9d8b2125e`; 315 test functions in 17 files (`def test_` matches; parametrized items count once).

## Rules

- **Loop test** — drives `watch()`, `main()` or `run()` of the old watcher: one row, `test name | WC-nn` or `dropped: <code>[ — note]`.
- **Helper tests** — tests of a pure helper: one grouped row per helper module, `<n> helper tests (<module>) | covered by WC-… / surviving test file`. A module whose tests split by reason gets one grouped row per reason, each with its own count.

## Reason codes

| Code | Meaning |
|---|---|
| `internal` | A timing, caching or download detail of the old loop with no output of its own |
| `option` | An option that was removed: `--job`, `--limit`, `--interval` (WX-25) |
| `logs-only` | A no-token, no-section or not-in-cache entry (issue decision 11; WX-12, WX-23, WX-33) |
| `kept` | `--list` / `--inspect`, which stay in `jenkins_tools` (#1876 decision 6; #1878 decides their place) |
| `hub` | The hub's own tests cover it; the row names the file |
