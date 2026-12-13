# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:31 — low — `_parse_ts` (in `inspect_mlflow_run`) and the timestamp parsing that `tool_timings` needs (in `_mlflow_trace`, step_3.md:56) are written twice, and neither rejects naive datetimes. Define one parser in `_mlflow_trace`, have `inspect_mlflow_run` import it, and return `None` for naive values. Otherwise subtracting a naive time from an aware one raises `TypeError`, which goes against the issue's mixed-time-format rule.
pr_info/steps/step_3.md:83 — low — No test shows the `Time:` line for a step that has a params file but no conversation artifact (a failed step). This is the main case for failed-step times, and `_print_step` returns early when it hits `conversation_error`. Add a `test_inspect_mlflow_run.py` case using `write_step(..., params=...)` with the conversation missing.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around lines 31 and 56): specify a single timestamp parser defined in `_mlflow_trace`, used by `tool_timings` and imported by `inspect_mlflow_run` in place of a separate `_parse_ts`. It must return `None` for naive (timezone-less) datetimes, so that subtracting naive from aware times never raises `TypeError`. Add a test step for the naive-input case.
- In pr_info/steps/step_3.md (around line 83): add a `test_inspect_mlflow_run.py` test case that calls `write_step(..., params=...)` with no conversation artifact, which is the failed-step case. It must assert that the `Time:` line is still printed. Make sure the plan places the `Time:` output before `_print_step` returns early on `conversation_error`.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

`pr_info/steps/step_1.md:51` — medium — The algorithm uses `metadata.setdefault("started_at", utc_timestamp())`, but `setdefault` always evaluates its default argument, so `utc_timestamp()` runs even when the caller already passed `started_at`. That breaks the new test at `step_1.md:89` ("only one `utc_timestamp` call, for `ended_at`"): with `side_effect=["T0","T1"]` the default consumes "T0" and `ended_at` becomes "T1", so the call-count assertion fails. Pick one fix: compute the value only when it is missing (`if "started_at" not in metadata:`), or drop the call-count assertion and check only that the caller's value is kept and `ended_at` comes from the last patched value. `pr_info/steps/summary.md:19` has the same wording and needs the same fix.

**Decisions**:

tasks

- In pr_info/steps/step_1.md:51 and pr_info/steps/summary.md:19, replace `metadata.setdefault("started_at", utc_timestamp())` with a conditional: `if "started_at" not in metadata: metadata["started_at"] = utc_timestamp()`. This calls `utc_timestamp()` only when `started_at` is missing, so the test at step_1.md:89 (caller's `started_at` kept, exactly one `utc_timestamp` call, which sets `ended_at`) stays valid.

**Changes**:

applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
