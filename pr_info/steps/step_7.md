# Step 7 — fix-conflict end lines, plain reasons in the banner, output-line tests

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement step 7 only, test
> first, in `src/mcp_coder/workflows/fix_conflict/core.py`: remove `Rebase result: <reason>`,
> measure the run's duration, print exactly one `Fix conflict: …` end line per non-failing verdict
> path (OUTPUT for ok, WARNING when the rebase did not complete), put the plain reason into the
> failure banner's `Error:` and reword the "mergeable_state still unknown" line. Rewrite
> `tests/workflows/fix_conflict/test_output_lines.py` to pin the six line sets (mocking below
> `rebase_with_llm_fallback`) and adapt `tests/workflows/fix_conflict/test_core.py`. Run mypy,
> ruff, the unit tests of the changed modules, then the full unit suite once. One commit:
> `feat(fix-conflict): one end line per verdict path`.

## WHERE

- `src/mcp_coder/workflows/fix_conflict/core.py`
- `tests/workflows/fix_conflict/test_output_lines.py`, `tests/workflows/fix_conflict/test_core.py`

## WHAT

```python
_PLAIN_REASONS: dict[str, str] = {
    "dirty_tree": "uncommitted changes in the working tree",
    "no_base": "no base branch detected",
    "base_missing": "base branch not found on origin",
    "conflict": "rebase stopped on conflicts",
    "rebase_failed": "git rebase failed",
    "push_failed": "push failed",
    "branch_moved": "origin/{branch} has commits this checkout does not have",
}

def _plain_reason(outcome: RebaseOutcome, branch: str) -> str
def _ok_facts(outcome: RebaseOutcome) -> str
```

## HOW

- `import time`; import `format_elapsed_time` from `mcp_coder.workflow_utils.failure_handling`.
- `body()` starts with `started = time.monotonic()`; `total()` = `format_elapsed_time(time.monotonic() - started)`.
- Delete `logger.log(OUTPUT, "Rebase result: %s", outcome.reason)`.
- `_fail` gains a `branch: str` parameter (passed from `body()`):
  `WorkflowFailure(message=verdict if outcome.ok else f"{verdict} - {_plain_reason(outcome, branch)}")`.
  The comment's `Verdict` field keeps the bare verdict. No extra ERROR line.
- Reword the unknown-state line (OUTPUT, same place):
  `"GitHub has not computed the merge state yet; the rebase completed, so this is not a conflict"`.
- End line: after `_post_branch_moved_comment` and the unknown-state line, before `run_auto_merge`
  / `apply_final_label`. `extra = ", auto-merge next" if auto_merge else ""`.

## ALGORITHM

```
def _plain_reason(outcome, branch):
    text = _PLAIN_REASONS.get(outcome.reason, outcome.reason).format(branch=branch)
    return f"{text} - {outcome.llm_detail}" if outcome.llm_detail else text

def _ok_facts(outcome):
    s = outcome.llm_stats
    if s is None: return "git-only rebase"
    fixes = f"{s.regressions_fixed} regression(s) fixed" if s.regressions_fixed else "no regressions"
    return f"LLM rebase, {s.files_resolved} file(s) resolved, {fixes}"

# in body(), on the non-failing path:
if outcome.ok:
    checks = f", checks {format_elapsed_time(s.checks_seconds)}" if (s := outcome.llm_stats) else ""
    logger.log(OUTPUT, "Fix conflict: ok - %s%s (%s%s)", _ok_facts(outcome), extra, total(), checks)
else:
    logger.warning("Fix conflict: ok - rebase did not complete (%s), but GitHub reports no conflict%s (%s)",
                   _plain_reason(outcome, branch), extra, total())
```

## DATA

Exact end lines:
- `Fix conflict: ok - git-only rebase (<t>)`
- `Fix conflict: ok - LLM rebase, 2 file(s) resolved, no regressions (<t>, checks <t>)`
- `Fix conflict: ok - LLM rebase, 2 file(s) resolved, 1 regression(s) fixed (<t>, checks <t>)`
- WARNING `Fix conflict: ok - rebase did not complete (<plain reason>), but GitHub reports no conflict (<t>)`
- with auto-merge: `…, auto-merge next (<t>)` (inserted before the parenthesis)

## Tests (write first)

`test_output_lines.py` — compare OUTPUT/WARNING messages after normalising durations with
`re.sub(r"(\d+h )?(\d+m )?\d+s", "<t>", msg)`. Keep `_label_line()` and the
`SECTION_PATTERN` "no start line" assertions (neither `Rebase n/m:` nor `Fix conflict:` match it).

Mock below `rebase_with_llm_fallback`:
- git-only part: run the real `_attempt_rebase_and_push`; patch in `mcp_coder.workflow_steps.rebase`:
  `get_full_status` (clean), `detect_base_branch` ("main"), `check_base_branch_on_origin` (None),
  `get_latest_commit_sha`, `rebase_onto_branch`, `probe_rebase_conflicts`, `is_rebase_in_progress`,
  `get_remote_branch_commit_sha`, `get_current_branch_name`, `git_merge_base` ("true"),
  `push_changes`.
- LLM part: import the `patched` fixture and the helpers `_STOPPED`, `_blob_info`, `_REGRESSION`,
  `_checked` from `tests.workflows.rebase.conftest` (fixture import needs `# noqa: F401` /
  `F811` as ruff requires). Patch in `mcp_coder.workflows.rebase_automated`:
  `_mcp_coder_dir_problem` → None, `rebase_settings_file` → `nullcontext(None)`,
  `push_changes` → True. Use `tmp_path` as project dir for these tests.
- Verdict / labels: patch `_poll_mergeable_state` as today; label patches as in `_run_patches`;
  for the failure path also patch `mcp_coder.workflow_utils.failure_handling.IssueManager` and
  `_branch_head` (see `test_core.py`), so the real banner is logged.

Line sets to pin:
1. **git-only ok** (`rebase_onto_branch` True, state `clean`):
   `["Rebase 1/2: git-only rebase onto origin/main", "Fix conflict: ok - git-only rebase (<t>)", <label line>]`.
2. **conflict → LLM ok** (`rebase_onto_branch` False, probe conflict on `a.py, b.py`,
   `is_rebase_in_progress` False; `patched.rebase_start` → `_STOPPED`, `blob_info` → `a.py, b.py`,
   `patched.mid_rebase` left False so the `finally` net does nothing; state `clean`): the 8 lines of the summary's
   example with this test's names (`a.py, b.py`, branch `feature`), and no WARNING / ERROR record
   from `mcp_coder.*`.
3. **conflict → LLM failed** (as 2, but `patched.all_checks.side_effect =
   [_checked(), _checked(*_REGRESSION), _checked(*_REGRESSION)]` (baseline, verify, re-check);
   also `monkeypatch.setattr(mcp_coder.workflows.rebase, "_marker_filter_text",
   MagicMock(return_value="FILTER"))`, as `tests/workflows/rebase/test_workflow_regression.py:53`
   does — `rebase_with_llm_fallback` always runs `automated=True`, and the unpatched function
   would call the real `llm_permissions` / `load_toolkit(tmp_path)` in the fix loop, ending in
   `ERROR: Rebase failed: …`; state `dirty`). OUTPUT lines, in order:
   `Rebase 1/2: git-only rebase onto origin/main`,
   `Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py) - aborted, branch unchanged`,
   `Rebase 2/2: LLM rebase onto origin/main`, `Resolving 2 conflicted file(s) via LLM: a.py, b.py`,
   `Conflicts resolved (<t>)`, `Fixing 1 regression(s) (attempt 1/2)...` (only one attempt: the
   identical re-check result trips the stall guard),
   `LLM rebase failed: 1 unfixed regression(s); pre-rebase state restored`; the ERROR records contain
   `WORKFLOW FAILED` and `Error: still conflicting - rebase stopped on conflicts - 1 unfixed regression(s); pre-rebase state restored`;
   no `Fix conflict:` line; no `Fix conflict failed` ERROR.
4. **WARNING: rebase did not complete, PR clean** (`rebase_with_llm_fallback` may be patched to
   return `RebaseOutcome("push_failed", "main", "abc1234")` here — this path is about the verdict,
   not the rebase lines): one WARNING
   `Fix conflict: ok - rebase did not complete (push failed), but GitHub reports no conflict (<t>)`, label line.
5. **WARNING: `branch_moved`** (patched outcome `RebaseOutcome("branch_moved", "main", "abc1234")`,
   `post_issue_comment` patched): WARNING end line containing
   `origin/123-fix-something has commits this checkout does not have` (the real branch, `_BRANCH`)
   and not containing `<branch>`.
6. **conflict → LLM path, no-op exit 0** (as 2, but `patched.needs.return_value = (False, "up to date")`
   so `run_rebase_workflow` returns `Already current with origin/main; nothing to do` with
   `stats=None`; state `clean`): the end line is
   `Fix conflict: ok - LLM rebase, 0 file(s) resolved, no regressions (<t>, checks <t>)` — it
   reports the LLM rebase and does not contain `git-only rebase`.

Also:
- Every path ends with exactly one `Fix conflict:` line or the banner, never both, before the
  label line; `Rebase result:` never appears.
- Unknown state + ok: reworded line, then the end line.
- `auto_merge=True` + ok: end line contains `, auto-merge next` and precedes the `run_auto_merge`
  call (patch `run_auto_merge` / `finish_auto_merge` / `resolve_merge_issue_number`).
- A parametrised test over every `RebaseReason` except `ok`: `_plain_reason` returns a non-empty
  text different from the raw reason.

`test_core.py`: keep comment assertions; where the failure message is checked, expect
`<verdict> - <plain reason>` for not-ok outcomes.
