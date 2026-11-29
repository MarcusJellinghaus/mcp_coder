# Step 4: Generic `exc_info` messages name the exception

## LLM prompt

Read `pr_info/steps/summary.md` (section "Constraints kept verbatim"), then
implement `pr_info/steps/step_4.md`. At OUTPUT the console formatter prints only
the message, not the traceback, so each generic message gets the exception
text appended. Do not change the formatter and do not put a traceback into a
message. Tests first, then the code. Run the checks listed in the summary; one
commit.

## WHERE / WHAT

Each site keeps `exc_info=True` and its level; bind the exception
(`except Exception as exc:`) where it is not bound yet, and append `: %s`:

| File | Site | New message |
|------|------|-------------|
| `workflow_utils/failure_handling.py` `run_guarded` | `Unexpected exception in workflow` | `"Unexpected exception in workflow: %s", exc` |
| `workflow_utils/failure_handling.py` `_safe_net` | `Safety net failure handling also failed` | `"… also failed: %s", exc` |
| `workflows/rebase_automated.py` | `LLM rebase crashed` | `"LLM rebase crashed: %s", exc` |
| `workflows/review/steps.py` `_after_steps` | `CI gate raised; failing the review` | `"…; failing the review: %s", exc` |
| `workflows/implement/task_tracker_prep.py` `_restore_formatted` | `Discarding the formatter's changes failed` | `"… failed: %s", exc` |
| `workflow_steps/rebase.py` | `Could not clear line-ending dirt` | `"Could not clear line-ending dirt: %s", exc` |
| `workflow_steps/rebase.py` | `logger.warning(_COULD_NOT_VERIFY, exc_info=True)` (the one call with `exc_info`) | `logger.warning("%s: %s", _COULD_NOT_VERIFY, exc, exc_info=True)` — the constant itself and its two other uses stay |
| `workflow_steps/rebase.py` | `"git reset --hard %s failed", sha, exc_info=True` | `"git reset --hard %s failed: %s", sha, exc` |
| `utils/crash_logging.py` | `Failed to enable crash logging` | `"… crash logging: %s", exc` |
| `llm/mlflow_conversation_logger.py` | `Phase 2 MLflow logging failed` | `"… failed: %s", exc` |

## HOW

Pure message changes; no control flow change.

## ALGORITHM

None.

## DATA

None.

## Tests

- Add a test (in the existing `failure_handling` / `run_guarded` test module or
  a new `tests/workflow_utils/test_run_guarded_message.py`): `run_guarded` with a
  body raising `RuntimeError("boom")` logs an ERROR record whose
  `getMessage()` is `Unexpected exception in workflow: boom`.
- Update existing tests that assert any of the old exact messages
  (search the tests for each old string).
