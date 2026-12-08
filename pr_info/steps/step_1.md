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
- Extend: `tests/workflow_utils/test_final_label.py` (URL case of `apply_final_label`)
- Extend: `tests/workflow_utils/test_failure_handling.py` (URL cases of
  `build_failure_comment`, `post_issue_comment`)
- Extend: `tests/workflow_steps/test_rebase_poll_mergeable.py` (one URL case)

## WHAT

```python
# workflow_utils/github_target.py
Target = Path | str
"""A project directory (local checkout) or a GitHub repo URL."""

class ManagerKwargs(TypedDict, total=False):
    """Constructor keywords of the GitHub managers (one of the two is set)."""

    project_dir: Path
    repo_url: str

def manager_kwargs(target: Target) -> ManagerKwargs:
    """Return the manager constructor keywords for ``target``."""
```

The managers take `project_dir: Path | None, repo_url: str | None, …`, so
`Manager(**manager_kwargs(target))` type-checks: mypy matches each
`TypedDict` key to its own parameter.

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
  - rebase: `PullRequestManager(**manager_kwargs(target))` (no test asserts the
    constructor arguments of the Path form)
  - label_transitions: `IssueManager(**manager_kwargs(target))` (a Path gives
    `IssueManager(project_dir=…)`, as asserted in `test_final_label.py:44`)
  - failure_handling `post_issue_comment`: `IssueManager(target)` for a `Path`
    (keeps `IssueManager(Path("/fake"))` asserted in `test_failure_handling.py:476`),
    `IssueManager(**manager_kwargs(target))` for a URL
- `apply_final_label`: the branch-name fallback for the error message runs only
  when `isinstance(target, Path)`.
- `build_failure_comment`: `_branch_head(target)` only for a `Path`; a URL target
  adds no `Branch` field itself (the caller passes Branch / PR fields).

## ALGORITHM

```
manager_kwargs(target):
    if isinstance(target, Path):
        return ManagerKwargs(project_dir=target)
    return ManagerKwargs(repo_url=RepoIdentifier.from_repo_url(target).https_url)
```

## DATA

- `manager_kwargs` → `ManagerKwargs` with exactly one key: `project_dir` (the
  `Path`) or `repo_url` (the normalised `https_url`).

## Tests (write first)

`tests/workflow_utils/test_github_target.py`:
- path → `{"project_dir": path}`.
- `"https://github.com/o/r.git"` and `"git@github.com:o/r.git"` → `{"repo_url": "https://github.com/o/r"}`
  (check the exact `https_url` form in the installed `RepoIdentifier` first).

`tests/workflow_utils/test_final_label.py`:
- `apply_final_label("https://github.com/o/r", "pr_created", "merged", None)` with
  `IssueManager` / `update_workflow_label` / `get_current_branch_name` patched in
  `label_transitions` and `update_workflow_label` returning False: `IssueManager`
  called with `repo_url=…`; returns 1; `get_current_branch_name` is not called
  (the branch-name fallback is Path-only); patch `time.sleep`.

`tests/workflow_utils/test_failure_handling.py`:
- `build_failure_comment("https://github.com/o/r", title="Auto-merge", kind="Failed",
  fields=[("Branch", "b @ 1234567"), ("PR", "#7")])` — `_branch_head` /
  `get_current_branch_name` not called; body contains `**Branch:** b @ 1234567`
  exactly once and `**PR:** #7`.
- `post_issue_comment("https://github.com/o/r", 5, "x")` → `IssueManager(repo_url=…)`
  and `add_comment(5, "x")`.

`tests/workflow_steps/test_rebase_poll_mergeable.py`: one case calling
`_poll_mergeable_state("https://github.com/o/r", "1-b")` asserting
`PullRequestManager` was called with `repo_url="https://github.com/o/r"`.
