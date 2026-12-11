# Step 1 — Shared plain-words helpers in `workflow_steps/rebase.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (design section 1) and this file, `pr_info/steps/step_1.md`.
> Implement step 1 only: move the plain-words map for rebase reasons into
> `src/mcp_coder/workflow_steps/rebase.py`, add `rebase_outcome_line`, `comment_reason` and
> `WARN_REASONS`, make fix-conflict import the moved helpers, and replace `_stop_line` by a direct
> `rebase_outcome_line` call.
> Write the tests first (TDD), then the code. Run mypy, ruff and the targeted unit tests listed below,
> format, and commit once.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py` — new public names next to `BRANCH_MOVED_REASON`
- `src/mcp_coder/workflows/fix_conflict/core.py` — delete `_PLAIN_REASONS` / `_plain_reason`, import `plain_reason`
- `src/mcp_coder/workflows/rebase_automated.py` — delete `_stop_line`; its call site calls `rebase_outcome_line`
- `tests/workflow_steps/test_rebase_outcome_text.py` — new
- `tests/workflows/fix_conflict/test_output_lines.py` — import change, move the two `test_plain_reason_*` tests to the new file
- `tests/workflows/rebase/test_rebase_automated.py` — repoint `test_stop_line` at `rebase_outcome_line`

## WHAT

```python
PLAIN_REASONS: dict[str, str]          # moved from fix_conflict, see DATA
WARN_REASONS: frozenset[str]           # D3 WARNING column for implement / create_pr

def plain_reason(outcome: RebaseOutcome, branch: str | None) -> str: ...
def rebase_outcome_line(outcome: RebaseOutcome, branch: str | None, prefix: str) -> str: ...
def comment_reason(outcome: RebaseOutcome) -> str: ...
```

## HOW

- `fix_conflict/core.py`: `from mcp_coder.workflow_steps.rebase import ..., plain_reason`; replace both
  `_plain_reason(outcome, branch)` calls with `plain_reason(outcome, branch)` (`_fail`'s `Reason` field
  is step 7). Intended output change: the `rebase_failed` map entry is renamed from
  `"git rebase failed"` to `"rebase failed"`, so fix-conflict's WorkflowFailure message, its end line and
  its `ok … (…)` WARNING now read `rebase failed`. No existing test pins the old text.
- `rebase_automated.py`: delete `_stop_line` (no stub, no wrapper). Its single call site in
  `rebase_with_llm_fallback` becomes
  `logger.log(OUTPUT, "%s", rebase_outcome_line(outcome, None, "Git-only "))`; import
  `rebase_outcome_line` from `mcp_coder.workflow_steps.rebase`.
- `tests/workflows/rebase/test_rebase_automated.py`: repoint `test_stop_line` at `rebase_outcome_line`
  (rename it, e.g. `test_git_only_stop_line`, and update its docstring/comments). It already checks the
  line through `rebase_with_llm_fallback` and imports no `_stop_line`, so its four expected strings stay
  byte-identical.
- `tests/workflows/fix_conflict/test_output_lines.py`: remove `_plain_reason` from its import; move
  `test_plain_reason_rewords_every_failure_reason` and `test_plain_reason_appends_llm_detail` into the new
  file, calling `plain_reason`.

## ALGORITHM

```
plain_reason:        text = PLAIN_REASONS.get(reason, reason).format(branch=branch or "<branch>")
                     return f"{text} - {llm_detail}" if llm_detail else text
rebase_outcome_line: text = map text (formatted as above, no llm_detail)
                     conflict and files -> += f" (likely in {n} file(s): {', '.join(files)})"
                     push_failed        -> += f" - check origin/{branch or '<branch>'} before re-running"
                     branch_unchanged   -> += " - aborted, branch unchanged"
                     return prefix + text
comment_reason:      BRANCH_MOVED_REASON if reason == "branch_moved" else PLAIN_REASONS.get(reason, reason)
```

## DATA

```python
PLAIN_REASONS = {
    "dirty_tree": "uncommitted changes in the working tree",
    "no_base": "no base branch detected",
    "base_missing": "base branch not found on origin",
    "conflict": "rebase stopped on conflicts",
    "rebase_failed": "rebase failed",          # was "git rebase failed"
    "push_failed": "push failed",
    "branch_moved": "origin/{branch} has commits this checkout does not have",
}
WARN_REASONS = frozenset({"dirty_tree", "base_missing", "branch_moved", "push_failed"})
```

All three functions return `str`. Docstrings say what each returns and why comments use
`comment_reason` (separate `LLM rebase` / files fields).

## Tests (write first) — `tests/workflow_steps/test_rebase_outcome_text.py`

- moved: every non-ok `RebaseReason` → `plain_reason` text non-empty, `!= reason`, no `{branch}`;
  `llm_detail` appended (`"rebase stopped on conflicts - binary conflict in x.png"`).
- `plain_reason(RebaseOutcome("branch_moved"), None)` contains `origin/<branch>`; with `"feat"` contains `origin/feat`.
- `rebase_outcome_line`, parametrized:
  - conflict, files `("a.py", "b.py")`, `branch_unchanged=True`, prefix `"Auto-merge: "` →
    `"Auto-merge: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py) - aborted, branch unchanged"`
  - conflict without files → `"X: rebase stopped on conflicts"`
  - rebase_failed with prefix `"Git-only "` → `"Git-only rebase failed"`
  - push_failed, branch `"feat"` → `"X: push failed - check origin/feat before re-running"`
  - push_failed, branch None → contains `origin/<branch>`
  - `llm_detail` set → not in the line
- `comment_reason`: conflict → `"rebase stopped on conflicts"` (no files, no `llm_detail`);
  branch_moved → `BRANCH_MOVED_REASON`; dirty_tree with files → `"uncommitted changes in the working tree"`.
- every non-ok reason: `comment_reason(...) != reason`.

Existing tests that must still pass with unchanged expected strings:
`tests/workflows/rebase/test_rebase_automated.py` (the repointed `test_stop_line`,
`test_llm_fallback_line_at_output`), `tests/workflows/fix_conflict/`.

## Checks

Unit filter from the summary; test paths:
`tests/workflow_steps/test_rebase_outcome_text.py`, `tests/workflows/rebase/test_rebase_automated.py`,
`tests/workflows/fix_conflict`. Then mypy, ruff, format, commit.
