# Summary — #1862: own "Work saved" line for the rescue commit, Category "Check Error"

## Goal

When the implement workflow aborts in a check stage, the failure comment
should read cleanly:

```
## ❌ Implementation Failed
**Category:** Check Error
**Stage:** Final checks
**Error:** check@standard: …; pylint timed out after 300 s (…)
**Work saved:** nothing uncommitted
**Branch:** … @ d2cc6b2
…
```

Today the rescue result is glued onto the error
(`<error> — rescue commit: nothing to commit`), and a check `error` (tool
timeout, missing tool, toolkit config error) shows `Category: General`.

## Architectural / design changes

1. **New comment field `Work saved`.**
   - `FIELD_ORDER` (`workflow_utils/failure_handling.py`) gets `"Work saved"`
     right after `"Error"`.
   - `_fail` (`workflows/implement/failure_reporting.py`) gets an optional
     keyword `work_saved: str | None = None`, passed on as the field
     `("Work saved", work_saved)`. `build_failure_comment` already drops
     `None` fields, so every other failure path is unchanged.
   - `abort_checks` (`workflows/implement/core.py`) passes the rescue result
     as `work_saved=` instead of appending it to `message`. So the
     `WORKFLOW FAILED` banner's `Error:` line no longer carries the rescue
     result; `rescue_commit`'s own log lines still record it.
   - The `run_guarded` crash net never calls `rescue_commit` and gets no
     `Work saved` field.

2. **`rescue_commit` returns reader-facing text** (its only caller is
   `abort_checks`; log lines stay as they are):

   | Outcome | Return value |
   |---|---|
   | clean tree (`success=True`, no sha) or git's `error_category="nothing_to_commit"` | `nothing uncommitted` |
   | committed and pushed | `pushed <sha>` |
   | committed, push failed | `committed <sha>, push failed — the commit is only in this checkout, not on the remote` |
   | any other failure | `commit failed: <error>` |

   The two "nothing to commit" signals share one branch.

3. **New failure reason `check_error`.**
   - `FAILURE_LABELS["check_error"] = "implementing_failed"`: it shares the
     general label (like `checks_exhausted` and `auth`), so the label set and
     the coordinator are unchanged.
   - `CATEGORY_DISPLAY["check_error"] = "Check Error"`.
   - `_final_check_failure`: status `error` → `check_error` (also covers
     toolkit config errors, which `check_and_fix` returns as `error`).
   - Per-task branch in `core.py`: reason `error` with `checks_failed=True` →
     `check_error`; reason `error` without it (task LLM step, unreadable
     tracker) stays `general`.
   - Side effect: the rescue commit message becomes
     `wip(implement): checks failed (check_error)`. Nothing parses it.

No new modules, classes or dependencies. Nothing parses the comment fields
(the hub's `parse_failure_comment` reads only `Error`, `Reason` and `Build`).

## Files modified

| File | Change |
|---|---|
| `src/mcp_coder/workflow_utils/failure_handling.py` | `"Work saved"` in `FIELD_ORDER` |
| `src/mcp_coder/workflows/implement/failure_reporting.py` | `check_error` in both maps; `_fail(work_saved=...)` |
| `src/mcp_coder/workflows/implement/core.py` | `_final_check_failure` and per-task `error` → `check_error`; `abort_checks` passes `work_saved` |
| `src/mcp_coder/workflows/implement/check_loop.py` | `rescue_commit` return values |
| `tests/workflows/implement/test_failure_reporting.py` | `check_error` mapping / category; `Work saved` rendering |
| `tests/workflows/implement/test_core_check_abort.py` | `check_error` reasons; `work_saved` instead of `_SUFFIX` |
| `tests/workflows/implement/test_core_final_check.py` | `check_error`; `work_saved` instead of `_SUFFIX` |
| `tests/workflows/implement/test_core_auth.py` | `work_saved` instead of the `— rescue commit:` suffix |
| `tests/workflows/implement/test_check_loop_rescue.py` | new return values; git's `nothing_to_commit` case |
| `docs/migration/multi-language.md` | `error` result → Category `Check Error` |
| `docs/processes-prompts/processes/failure-handling.md` | step 1 mentions `Work saved` |

No files are created (besides these plan files).

## Steps

1. `check_error` reason and Category (both check stages) — one commit.
2. `rescue_commit` reader-facing return values — one commit.
3. `Work saved` comment field, wired from `abort_checks` — one commit.
