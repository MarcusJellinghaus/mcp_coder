# Step 1: close the PR's issues after a merge into a non-default branch

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
test-first: write `tests/workflow_steps/test_merge_close.py`, see it fail, then add
`_close_merged_issues` to `src/mcp_coder/workflow_steps/merge_check.py`, call it from
`squash_merge`, update the three docstrings / help text and the vulture whitelist named
below. Keep it to one commit.

## WHERE

- `src/mcp_coder/workflow_steps/merge_check.py` (helper + call + module docstring)
- `src/mcp_coder/cli/commands/merge_pr.py` (module docstring, `configure_merge_pr` description)
- `src/mcp_coder/hub/core/actions/merge.py` (module docstring, `_run_pr` docstring)
- `vulture_whitelist.py` (remove the line `_.close_issue`)
- `tests/workflow_steps/test_merge_close.py` (new)

## WHAT

```python
# merge_check.py
from mcp_coder.mcp_workspace_github import IssueManager  # add to the existing import
from mcp_coder.workflow_steps.pr_description import closing_issue_numbers

_CLOSE_BY_HAND = "close it by hand"
"""Fixed phrase of the failed-close warning; /epic_run's operator matches it."""

def _close_merged_issues(target: Target, pr: PullRequestData) -> None:
    """Close the issues a PR merged into a non-default branch names. Never raises."""
```

`squash_merge`: after the existing `"Auto-merge: PR #%d merged"` log line, inside the
`if result["outcome"] == "merged":` block, call `_close_merged_issues(target, pr)`.
Return value of `squash_merge` unchanged.

## HOW

- One `IssueManager(**manager_kwargs(target))` serves the default-branch lookup
  (`get_default_branch()`, inherited from `BaseGitHubManager`), `get_issue_or_raise`,
  `close_issue` and `add_comment`.
- Failure reasons: `exception_summary(exc)` (already imported).
- No caller changes. The bot, hub (`MERGE`, `MERGE_PR`) and `merge-pr` get the close
  through `squash_merge`.

## ALGORITHM

```
numbers = closing_issue_numbers(pr.get("body") or ""); base = pr["base_branch"]
if not numbers: logger.info("PR #%d names no issue with a closing keyword - nothing to close"); return
try: manager = IssueManager(**manager_kwargs(target)); default = manager.get_default_branch()
except Exception as exc: warn each n with exception_summary(exc); return
if base == default: return                      # GitHub closes these itself
for n in numbers: read issue (try) -> skip "/pull/" in url (info), skip state "closed" (info);
    close_issue(n); result not (number == n and state == "closed") -> warn; else OUTPUT log, add_comment (id 0 or exception -> plain warning)
```

Per-issue `try/except Exception` wraps read + close; any exception → the failed-close
warning, then the next issue. The comment has its own `try`; its failure logs a warning
that does not contain the fixed phrase (the issue is closed).

## DATA

- Returns `None`; results are log lines only.
- Closed: `logger.log(OUTPUT, "Closed issue #%d: PR #%d merged into %s", n, pr_number, base)`.
- Failed close (also for a failed default-branch lookup, once per issue):
  `logger.warning("Issue #%d not closed after merging PR #%d into %s: %s - close it by hand", n, pr_number, base, reason)`
  — built with `_CLOSE_BY_HAND`. No line starts with `merged PR #` or `refused: `.
- Comment body:
  ``"Closed by mcp-coder: PR #<pr> was merged into `<base>`, not into the default branch `<default>`. The work is not on `<default>` yet."``

## Docstring / help changes

- `merge_check.py` module docstring: replace "no labels, no comments" with: no labels;
  after a merge into a non-default branch, `squash_merge` closes the issues the PR body
  names with a closing keyword and comments on each.
- `squash_merge` docstring ("Squash-merge ``pr`` with the SHA guard and log the
  attempt"): add that after a successful merge into a non-default branch it closes the
  issues the PR body names with a closing keyword and comments on each, on GitHub
  (through `_close_merged_issues`, never raising). The module docstring alone is not enough.
- `merge_pr.py` module docstring ("writes nothing besides the merge itself") and the
  parser description ("Writes nothing else."): besides the merge, it only closes and
  comments on the PR's issues after a merge into a non-default branch; still no labels,
  rebase or push. Output line and exit codes unchanged.
- `hub/core/actions/merge.py` module docstring, first paragraph ("Only ``merged`` /
  ``merge_failed`` write a label (and, for ``merge_failed``, a comment)"): add that after
  a merge into a non-default branch `MERGE` also closes the PR's issues and comments on
  each, through `squash_merge`; the label rule stays.
- `hub/core/actions/merge.py` module docstring (`merge_pr` paragraph) and `_run_pr`
  docstring ("no label, no comment"): `MERGE_PR` writes no label and no issue fact; the
  close and comment after a merge into a non-default branch come from the shared
  `squash_merge`.

## TESTS

`tests/workflow_steps/test_merge_close.py`, all through `squash_merge`, patching
`mcp_coder.workflow_steps.merge_check.PullRequestManager` (merge result) and
`mcp_coder.workflow_steps.merge_check.IssueManager` (`get_default_branch`,
`get_issue_or_raise`, `close_issue`, `add_comment`). PR dict with `number`, `title`,
`base_branch`, `body`.

1. Default base (`base_branch == default`) → no `close_issue`, no `add_comment`.
2. Non-default base, `Closes #12` → `close_issue(12)`, then `add_comment(12, body)` naming
   the PR number and the base; OUTPUT line logged; attempt kind `merged`.
3. No closing keyword (and a PR dict without `body`) → `IssueManager` never constructed; info log.
4. Issue already closed → no `close_issue`, no comment.
5. Close fails: `close_issue` returns an issue with `number == 0` → warning containing
   `close it by hand` and `#12`, no comment; `close_issue` raises a 403
   `GithubException` / a rate-limit error → same warning, `squash_merge` still returns `merged`.
6. PR already merged (merge result `outcome="merged"`, `status=405`) → issue closed.
7. Default-branch lookup raises → one warning per named issue with the phrase; no close.
8. Closing keyword names a PR (`url` contains `/pull/`) → skipped, no close.
9. Two issues, the first close raises → the second is still closed.
10. Merge not merged (`refused`) → `IssueManager` never constructed.
11. No new log message starts with `merged PR #` or `refused: `.
12. Close succeeds, comment fails: `add_comment` returns a comment with `id == 0`, and
    `add_comment` raises → issue closed (OUTPUT line logged), a plain warning naming `#12`
    that does NOT contain `close it by hand`; `squash_merge` still returns `merged`.

Slow / integration tests exercising this step: none. Existing merge tests in
`tests/workflow_steps/`, `tests/hub/core/actions/` and
`tests/cli/commands/test_gh_tool_merge_pr.py` must still pass unchanged.
