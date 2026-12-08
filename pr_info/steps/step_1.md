# Step 1 — `target` helper and `target` in rebase / label_transitions / failure_handling

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`
> exactly. TDD: write the tests first, then the code. Existing callers and
> their tests must stay unchanged and green. Run format, pylint, mypy, pytest
> (fast marker set, `-n auto`), lint-imports and tach; commit once when all pass.

## WHERE

- New: `src/mcp_coder/workflow_utils/github_target.py`
- Modify: `src/mcp_coder/workflow_steps/rebase.py` (`_poll_mergeable_state` only)
- Modify: `src/mcp_coder/workflow_utils/label_transitions.py` (`apply_final_label` only)
- Modify: `src/mcp_coder/workflow_utils/failure_handling.py` (`build_failure_comment`, `post_issue_comment`)
- New tests: `tests/workflow_utils/test_github_target.py`
- Extend: `tests/workflow_steps/test_rebase_poll_mergeable.py` (one URL case)

## WHAT

```python
# workflow_utils/github_target.py
Target = Path | str
"""A project directory (local checkout) or a GitHub repo URL."""

def manager_args(
    target: Target, *, keyword: bool = False
) -> tuple[tuple[Path, ...], dict[str, Path | str]]:
    """Return (args, kwargs) to build a GitHub manager for ``target``."""
```

Signature changes (first parameter renamed and widened; positional use unchanged):

```python
def _poll_mergeable_state(target: Target, branch_name: str) -> str | None
def apply_final_label(target: Target, from_label_id: str, to_label_id: str,
                      issue_number: int | None = None) -> int
def build_failure_comment(target: Target, *, title, kind, fields=(), elapsed=None,
                          extra_section=None) -> str
def post_issue_comment(target: Target, issue_number: int, body: str) -> None
```

## HOW

- `github_target` imports `RepoIdentifier` from `mcp_coder.mcp_workspace_github`
  (no new shim export). Layer `workflow_utils`; imported by `rebase.py`
  (workflow_steps) and the two workflow_utils modules.
- Each site keeps building its own manager from its own module namespace:
  - rebase: `args, kwargs = manager_args(target)`; `PullRequestManager(*args, **kwargs)`
  - label_transitions: `IssueManager(*a, **kw)` with `manager_args(target, keyword=True)`
    (keeps `IssueManager(project_dir=tmp_path)` asserted in `test_final_label.py:44`)
  - failure_handling `post_issue_comment`: `manager_args(target)` positional
    (keeps `IssueManager(Path("/fake"))` asserted in `test_failure_handling.py:476`)
- `apply_final_label`: the branch-name fallback for the error message runs only
  when `isinstance(target, Path)`.
- `build_failure_comment`: `_branch_head(target)` only for a `Path`; a URL target
  adds no `Branch` field itself (the caller passes Branch / PR fields).

## ALGORITHM

```
manager_args(target, keyword):
    if isinstance(target, Path):
        return ((), {"project_dir": target}) if keyword else ((target,), {})
    return ((), {"repo_url": RepoIdentifier.from_repo_url(target).https_url})
```

## DATA

- `manager_args` → `(args, kwargs)`; URL kwargs key is `repo_url`, value the
  normalised `https_url`.

## Tests (write first)

`tests/workflow_utils/test_github_target.py`:
- path → `((path,), {})`; path + `keyword=True` → `((), {"project_dir": path})`.
- `"https://github.com/o/r.git"` and `"git@github.com:o/r.git"` → `{"repo_url": "https://github.com/o/r"}`
  (check the exact `https_url` form in the installed `RepoIdentifier` first).
- `apply_final_label("https://github.com/o/r", "pr_created", "merged", 5)` with
  `IssueManager` / `update_workflow_label` patched in `label_transitions`:
  `IssueManager` called with `repo_url=…`; on both attempts failing,
  `get_current_branch_name` is not called (patch `time.sleep`).
- `build_failure_comment("https://github.com/o/r", title="Auto-merge", kind="Failed",
  fields=[("Branch", "b @ 1234567"), ("PR", "#7")])` — `_branch_head` /
  `get_current_branch_name` not called; body contains `**Branch:** b @ 1234567`
  exactly once and `**PR:** #7`.
- `post_issue_comment("https://github.com/o/r", 5, "x")` → `IssueManager(repo_url=…)`
  and `add_comment(5, "x")`.

`tests/workflow_steps/test_rebase_poll_mergeable.py`: one case calling
`_poll_mergeable_state("https://github.com/o/r", "1-b")` asserting
`PullRequestManager` was called with `repo_url="https://github.com/o/r"`.
