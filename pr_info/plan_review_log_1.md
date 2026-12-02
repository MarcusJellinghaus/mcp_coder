# review-plan review log 1

## Round 1 — 2026-12-02

**Findings**:

`pr_info/steps/step_9.md:29` — high — In the `print_runs` algorithm, the `problem` branch prints `Conversation: {problem}` and then falls through to `len(records)`, `records[0]` and `records[-1]`. `read_run_steps` returns `[]` with every problem (`artifact directory missing`, `unsupported artifact URI`, `no conversation artifacts`), so the listing crashes with an IndexError on the first such run. Add an explicit skip after printing the problem.
`pr_info/steps/step_9.md:60` — medium — None of the step-9 tests covers a run that comes back with a problem (missing artifact directory or `s3://` URI) in the multi-run listing. A test like that would catch the crash above, and the issue's Done-when ("names the sources it checked when it finds none") needs it for `get_latest_mlflow_db_entries.py`.
`pr_info/steps/step_9.md:48` — medium — The README text "Show the most recent runs per run/experiment" keeps the "run/experiment" wording the issue calls stale. The script lists the latest runs, optionally filtered with `--experiment`, and has no `--run`. Describe it as recent runs (optionally per experiment) and leave single-run lookup to `inspect_mlflow_run.py`.
`pr_info/steps/step_3.md:14` — low — The step says to use a bare `import _mlflow_trace` after the `sys.path` insert. Under strict mypy that is `import-not-found`: the `tests.*` override's `ignore_missing_imports` only applies to the imported module's name. Existing tool tests use `importlib.import_module`, and step 6 already does; steps 3 and 4 should name that pattern too.
`pr_info/steps/step_4.md:80` — low — A `tool_trace` holding only `tool_result` events (all unpaired) produces no messages and is reported as `unsupported shape (unknown)`. That status drops the unpaired count the issue requires in the source line. Report it as `found` with N unpaired results instead.

**Decisions**:

tasks

- In pr_info/steps/step_9.md (around line 29), update the `print_runs` algorithm: after printing `Conversation: {problem}`, add an explicit skip/continue so the code never reaches `len(records)`, `records[0]` or `records[-1]` when `read_run_steps` returned a problem and an empty list.
- In pr_info/steps/step_9.md (around line 60), add a test for the multi-run listing in which one run comes back with a problem (for example a missing artifact directory or an `s3://` URI). Assert that the listing does not crash, prints the problem line naming the sources it checked, and goes on to the next run.
- In pr_info/steps/step_9.md (around line 48), replace the README text "Show the most recent runs per run/experiment" with wording that describes the script as listing the most recent runs, optionally filtered with `--experiment`. Point single-run lookup to `inspect_mlflow_run.py`.
- In pr_info/steps/step_3.md (around line 14) and pr_info/steps/step_4.md, replace the bare `import _mlflow_trace` after the `sys.path` insert with the `importlib.import_module("_mlflow_trace")` pattern that the existing tool tests and step 6 use, so strict mypy does not report `import-not-found`.
- In pr_info/steps/step_4.md (around line 80), specify that a `tool_trace` holding only unpaired `tool_result` events is reported as `found` with N unpaired results in the source line, not as `unsupported shape (unknown)`. Add a test case for that input.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-02

**Findings**:

`pr_info/steps/step_5.md:35` — medium — The `extract_run` / `extract_unique` algorithm never handles the `problem` that `read_run_steps` returns (`artifact directory missing`, `unsupported artifact URI (<scheme>)`, `no conversation artifacts`). In `extract_run`, `records` is `[]` in that case, so a run whose artifacts are missing prints "No tool calls found." without a reason. That is the silent-empty result the issue forbids. `extract_unique` uses `run_problems` but the step never says where it is filled. Fix: in `extract_run`, print the problem and return. In `extract_unique`, append it to `run_problems`. Add a step-5 test for `--run` on a run with a missing artifact directory that asserts the problem line is printed.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 35), update the `extract_run` / `extract_unique` algorithm to handle the `problem` value that `read_run_steps` returns. In `extract_run`, when `problem` is set, print it (for example `Conversation: {problem}`) and return before reaching the 'No tool calls found.' path. In `extract_unique`, say explicitly that the per-run `problem` is appended to `run_problems`, and that `run_problems` is printed when nothing is found. Add a step-5 test for `--run` on a run whose artifact directory is missing, and assert that the problem line is printed instead of a bare 'No tool calls found.'.

**Changes**:

applied
applied

## Round 3 — 2026-12-02

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
