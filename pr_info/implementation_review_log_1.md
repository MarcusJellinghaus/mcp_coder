# review-implementation review log 1

## Round 1 — 2026-12-03

**Findings**:

`src/mcp_coder/llm/mlflow_logger.py:19` — low — The `try/except ImportError` guard around `ConversationMetrics` can no longer fail, because line 17 now imports `read_cost`/`read_usage` from the same `mlflow_metrics` module unconditionally. The guard and the `if ConversationMetrics is not None` branch at line 438 are now dead code and can be removed.
`src/mcp_coder/llm/mlflow_metrics.py:58` — low — `read_cost` writes out its own `isinstance(cost, bool) or not isinstance(cost, (int, float))` check, duplicating the new `_is_number` helper in the same module. It should call `_is_number(cost)`.
`tools/mlflow/get_latest_mlflow_db_entries.py:187` — low — The line is labelled "Prompt (step 0)" but prints `records[0]["prompt"]`. When a run has no step-0 files, `records[0]` is a later step, so the label is wrong. Use `records[0]['step']` in the label.
`tools/mlflow/get_latest_mlflow_db_entries.py:192` — low — Per-step source statuses are printed only when no step in the run found a source. If one step finds a source and another finds none, the empty step shows only "no source found" and never names the sources it checked. That falls short of the issue's rule that a script names the sources it checked when it finds nothing.

**Decisions**:

tasks

- In src/mcp_coder/llm/mlflow_logger.py, remove the try/except ImportError guard around the ConversationMetrics import (line ~19) and import it unconditionally alongside read_cost/read_usage from mlflow_metrics; remove the now-dead `if ConversationMetrics is not None` check around line 438, keeping its body.
- In src/mcp_coder/llm/mlflow_metrics.py read_cost (line ~58), replace the inline `isinstance(cost, bool) or not isinstance(cost, (int, float))` check with a call to the existing `_is_number(cost)` helper.
- In tools/mlflow/get_latest_mlflow_db_entries.py line ~187, label the prompt with the step of the record actually printed (records[0]['step']), not a hard-coded 'step 0'; add or adjust a test for a run that has no step-0 files.
- In tools/mlflow/get_latest_mlflow_db_entries.py line ~192, print the checked-source statuses for every step that found no source, even when other steps in the run did find one, so each empty step names the sources it checked; add a test for a run where one step has a source and another has none.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-03

**Findings**:

`tools/mlflow/_permission_common.py:126` — low — `load_json` is now dead code. Its only caller was `_source_mlflow.py`, and this PR moved that file onto `_mlflow_reader`. Remove it (Boy Scout: dead code the change itself created).
`tools/mlflow/_mlflow_trace.py:113` — low — `_pop_open` should pair by `tool_use_id` only when both events carry one. If a result's `tool_use_id` matches no open call, it falls through to oldest-call-by-name and can pair with a call that has a different `tool_use_id`. It should only fall through when the candidate call has no `tool_use_id`. No producer emits `tool_use_id` today, which is why this is low.
`tools/mlflow/inspect_mlflow_run.py:133` — low — `if tr:` treats a stored `""` result as no result. A langchain call whose result is `""` shows a CALL line but no RESULT line, so the trace looks like the call never got an answer. The issue says to keep `""` results as stored. Use `"tool_use_result" in msg` instead.

**Decisions**:

tasks

- Remove the now-unused `load_json` function from tools/mlflow/_permission_common.py (around line 126), along with any imports only it used; confirm no remaining callers.
- In tools/mlflow/inspect_mlflow_run.py around line 133, replace `if tr:` with a key-presence check (`"tool_use_result" in msg`) so a stored empty-string result still prints a RESULT line; add a test where a langchain tool call has result `""` and assert the RESULT line is shown.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-03

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
