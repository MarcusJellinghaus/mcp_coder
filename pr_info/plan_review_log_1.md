# review-plan review log 1

## Round 1 — 2026-12-27

**Findings**:

`pr_info/steps/step_1.md:89` — high — Step 1 removes `_map_stream_message_to_event`, but `tests/icoder/test_app_core_token_usage.py` imports it (its Claude result → mapper → AppCore cache regression test). That test is not in TESTS or in the `summary.md` test list, so it breaks with ImportError. Add it to TESTS and switch it to `ClaudeEventTranslator().translate`.
`pr_info/steps/step_5.md:13` — high — Step 5 keeps `conversation_error` set for a failed step read from `stream_file`. `inspect_mlflow_run._print_step` returns early on `conversation_error`, so the single-run lookup still prints no tool trace for exactly these steps, and "tools/mlflow opens the stream of such a step" is only half met. Add `tools/mlflow/inspect_mlflow_run.py` to WHERE: stop early only when there are no messages. Add a TESTS item in `tests/tools/mlflow/test_inspect_mlflow_run.py`: a failed step with params `stream_file` shows its calls and results.
`pr_info/steps/step_1.md:1` — medium — Step 1 does several things at once: new translator, stream wiring, assembler fields, removal of the old duration metrics with a new `read_duration_ms`, logger change, docs, and changes in 7 test files. The duration-metric part (`mlflow_metrics.py`, `mlflow_logger.log_conversation`, `test_mlflow_metrics.py`, `test_mlflow_logger*.py`) depends only on the assembler storing `duration_ms`. Splitting it into its own step would keep each step reviewable and the right size for one LLM run.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add tests/icoder/test_app_core_token_usage.py to TESTS: its Claude result -> mapper -> AppCore cache regression test imports the removed _map_stream_message_to_event and must switch to ClaudeEventTranslator().translate. Add the same file to the test list in pr_info/summary.md.
- In pr_info/steps/step_5.md, add tools/mlflow/inspect_mlflow_run.py to WHERE. Change _print_step so it returns early on conversation_error only when the step has no messages, so a failed step read from stream_file still prints its tool trace. Add a TESTS item in tests/tools/mlflow/test_inspect_mlflow_run.py: a failed step with a stream_file param shows its tool calls and results.
- Split pr_info/steps/step_1.md: move the duration-metric work into its own new step that runs after the assembler stores duration_ms. That work is removing the old duration metrics, adding read_duration_ms in mlflow_metrics.py, the mlflow_logger.log_conversation change, and the updates to test_mlflow_metrics.py and test_mlflow_logger*.py. Renumber the later steps and update the step list in pr_info/summary.md.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-27

**Findings**:

`pr_info/steps/step_6.md:52` — medium — The issue says failed steps must keep their permission denials, which come from the `result` message in their stream file. Step 6 is the step that makes those stream files readable, but no test checks that `extract_run_events` returns denials for a failed step read through the `stream_file` param (no conversation file, so `raw_response` is `{}`). Add that case to `tests/tools/mlflow/test_source_mlflow_reader.py`.
`pr_info/steps/step_5.md:36` — low — `ask_claude_code_cli` already carries a `# noqa: C901` complexity baseline, and adding `if on_stream_file is not None:` inside its drain loop makes it more complex. Default the parameter to a no-op callable, or call it once outside the loop, so the baselined function doesn't grow.

**Decisions**:

tasks

- In pr_info/steps/step_6.md, add a TESTS item for tests/tools/mlflow/test_source_mlflow_reader.py. The case is a failed step that has a stream_file param and no conversation file, so raw_response is {}. The test checks that extract_run_events still returns the permission denials from the stream's result message.

**Changes**:

applied
applied

## Round 3 — 2026-12-27

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
