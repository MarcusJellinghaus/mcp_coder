# review-plan review log 1

## Round 1 — 2026-12-27

**Findings**:

`pr_info/steps/step_1.md:92` — medium — The TESTS section never checks the CSV, but the issue's "Done when" requires the fields "in JSONL and CSV". No existing test covers `CSV_COLUMNS` or `write_outputs`, so the `CSV_COLUMNS` edit could be dropped and every test would still pass. Add a test that `write_outputs` (or `CSV_COLUMNS`) includes `result_chars` and `result_format`, and that a headless-style event without them gets empty cells.
`pr_info/steps/step_1.md:113` — medium — `test_summary_result_size_table` does not require input values that tell the issue's index rule (`sorted[int(q*n)]`, capped) apart from other percentile methods such as interpolation or the lower median. An even-sized group, e.g. `[0, 10, 20, 30]` → median 20, is needed to pin the `_pct` decision. The test should also say explicitly that the `denied_by_user` call is counted in the asserted tool's calls and total.
`pr_info/steps/step_1.md:76` — low — The sort order for tools with equal totals is not specified, so the "tools ordered by total" assertion breaks if the test data has ties. Require distinct totals in the test, or a secondary sort key such as `tool_name`.

**Decisions**:

tasks

- In pr_info/steps/step_1.md TESTS section (around line 92), add a test that `CSV_COLUMNS` includes `result_chars` and `result_format` and that `write_outputs` writes them to the CSV, with a headless-style event that lacks both fields producing empty cells in those columns.
- In pr_info/steps/step_1.md (around line 113), have `test_summary_result_size_table` use an even-sized group such as result sizes `[0, 10, 20, 30]` and expect median 20. That value matches the issue's capped `sorted[int(q*n)]` rule and rules out interpolation or lower-median methods. Also state that the `denied_by_user` call counts in the asserted tool's call count and total.
- In pr_info/steps/step_1.md (around line 76), name `tool_name` as the secondary sort key for tools with equal totals, so the table sorts by total descending and then by `tool_name`. Make the test assert that order on data that includes a tie.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-27

**Findings**:

`pr_info/steps/step_1.md:78` — medium — The ALGORITHM never says which events `formats` comes from. Unless it is taken from `sized` (calls with a result), the `Formats:` line can print a `None` entry for calls without a result. The test at `step_1.md:119` only says "the `Formats:` line counts", so it does not check that the `result_chars=None` call is left out of the format counts. Define `formats = [e["result_format"] for e in sized]` and assert that no `None` entry appears.
`pr_info/steps/step_1.md:109` — low — The issue's "top 15" cap on the size table is in the ALGORITHM (line 76) but no test checks it. `test_summary_result_size_table` uses three tools, so dropping `[:15]` would not fail any test.

**Decisions**:

tasks

- In pr_info/steps/step_1.md ALGORITHM (around line 78), set `formats = [e["result_format"] for e in sized]` so that only calls with a result count toward the `Formats:` line. In the test at around line 119, include a call with `result_chars=None` and assert that the `Formats:` line has no `None` entry and does not count that call.
- In pr_info/steps/step_1.md TESTS (around line 109), add a check of the top-15 cap on the size table. Use test data with at least 16 distinct tools and assert that only the 15 with the largest totals appear.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-27

**Findings**:

The plan covers the issue's requirements and every step has matching tests.

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
