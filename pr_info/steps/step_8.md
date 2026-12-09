# Step 8 — create-pr workflow phases

## LLM prompt

> Read `pr_info/steps/summary.md` (per-workflow phases, wrapping rule) and
> implement `pr_info/steps/step_8.md`. Tests first, then the decorators. Use the
> MCP tools only. Run mypy, ruff, the targeted pytest for
> `tests/workflows/create_pr/` (unit filter from CLAUDE.md), `check_file_size`
> and the formatter. This step is one commit.

## Precondition

`src/mcp_coder/workflows/create_pr/core.py` is 720 lines and must stay ≤ 750
(this step adds 8). If `check_file_size` reports it above 750 after
formatting, extract code into a new module as the issue's 750-line constraint
names: move decorated helpers (e.g. `_add_pr_assignee_best_effort`,
`_resolve_issue_from_pr`) into `create_pr/pre_creation.py`, keeping their
decorators. Do not add an allowlist entry. Tests that patch names on `core`
must then patch them where the moved helpers look them up.

## WHERE

- `src/mcp_coder/workflows/create_pr/core.py`
- `src/mcp_coder/workflows/create_pr/pre_creation.py`
- New: `tests/workflows/create_pr/test_phase_lines.py`

## WHAT / HOW

Decorators only (status from exceptions only): a failing return value —
`check_prerequisites` → `False`, `create_pull_request` → `(None, err)`,
`validate_branch_issue_linkage` → `None` — still logs `status=ok`; only a
raise logs `error`. This differs from implement's `prerequisites` (a `with`
block calling `phase.fail()`, logs `error`) and is documented in the README's
"Phase lines" section (step 11).

```python
# core.py
@log_phase("prerequisites")
def check_prerequisites(project_dir: Path) -> bool: ...
@log_phase("pr_summary")          # contains the LLM call; raises on LLM failure → error
def generate_pr_summary(...) -> tuple[str, str]: ...
@log_phase("pr_create")
def create_pull_request(...): ...
@log_phase("branch_linkage")
def validate_branch_issue_linkage(project_dir: Path) -> int | None: ...
@log_phase("pr_assignee")
def _add_pr_assignee_best_effort(project_dir: Path, pr_number: int) -> None: ...
@log_phase("cleanup")
def _cleanup_commit_push(project_dir: Path) -> tuple[str, str] | None: ...
@log_phase("closing_refs_fallback")
def _resolve_issue_from_pr(project_dir: Path, pr_number: int) -> int | None: ...

# pre_creation.py
@log_phase("pr_resume_lookup")
def _find_open_pr(project_dir: Path) -> PullRequestData | None: ...
@log_phase("rebase_precheck")
def _rebase_if_needed(project_dir: Path) -> None: ...
```

Do not wrap `run_create_pr_workflow`, `phase_a`, `phase_b` or any call site.
Phase B (`post_creation.py`) is covered by the shared `mergeable_wait`,
`ci_wait`, `auto_merge`, `label` phases. Commits/pushes inside
`_cleanup_commit_push` count as its self-time (no extra wrap).

## ALGORITHM

None.

## DATA

Unchanged.

## Tests (`tests/workflows/create_pr/test_phase_lines.py`) — write first

Use `phase_lines`; reuse the mocks of the existing create-pr tests. Run the
decorated helpers for real with their externals patched.

1. `check_prerequisites` (externals patched to pass) → one `prerequisites`
   pair, `ok`.
2. `generate_pr_summary` with `prompt_llm` (in `create_pr.core`) raising →
   `pr_summary` `error`, exception propagates.
3. `_find_open_pr` with `PullRequestManager` patched to return `[]` → one
   `pr_resume_lookup` pair.
4. `_add_pr_assignee_best_effort` with `PullRequestManager` raising → `ok`
   (helper swallows), one `pr_assignee` pair.
5. `_resolve_issue_from_pr` with closing issues `[7]` → one
   `closing_refs_fallback` pair, returns 7.
6. `validate_branch_issue_linkage` → one `branch_linkage` pair.
7. `create_pull_request` (real) with `PullRequestManager` patched → exactly
   one `pr_create` start/end pair.
8. `_cleanup_commit_push` (real) with its cleanup, commit and push externals
   patched → exactly one `cleanup` start/end pair.
9. `_rebase_if_needed` (real, in `pre_creation`) with its rebase externals
   patched → exactly one `rebase_precheck` start/end pair.

## Checks

mypy, ruff, pytest `tests/workflows/create_pr/` (unit filter),
`check_file_size` (`core.py` ≤ 750), formatter.
