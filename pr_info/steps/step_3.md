# Step 3 — implement failure comment carries the exception text

## LLM prompt

> Read `pr_info/steps/summary.md` (section 5) and this file. Implement step 3 only: add
> the test to `tests/workflows/implement/test_task_processing.py` first, then the change
> in `process_single_task`. Run pylint, mypy and the fast unit tests (`-n auto`,
> integration markers excluded); all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/implement/task_processing.py` — `process_single_task`
- `tests/workflows/implement/test_task_processing.py`

## WHAT / HOW

In the generic handler around `prompt_llm`:

```python
except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
    logger.error(f"Error calling LLM: {e}")
    llm_error = "error"
    llm_detail = str(e)
```

and the final generic return becomes:

```python
if llm_error:
    return TaskOutcome(False, llm_error, llm_detail)
```

- `blocked` still wins (its branch comes first) — unchanged.
- The empty-response path leaves `llm_detail = ""` → `core.py` falls back to
  "Task processing failed" as today.
- No new reason string; `llm_failure_reason` unchanged. `core.py` already posts
  `outcome.detail or "Task processing failed"` with reason `general` →
  `implementing_failed`.
- Update the `detail:` paragraph of the docstring: `'error'` from the LLM call carries the
  exception text.

## DATA

`TaskOutcome(False, "error", "<exception text>")`.

## Tests (first)

- `prompt_llm` patched to raise `ClaudeSettingsEnvError("~/.claude/settings.json: env.VIRTUAL_ENV ...")`
  → outcome `reason == "error"` and the message in `detail`.
- If an existing core test covers the `error` → `general` mapping, add one assertion
  there that the failure message contains the detail; otherwise the task_processing test
  is enough.
