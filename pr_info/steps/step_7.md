# Step 7 — create-plan workflow phases

## LLM prompt

> Read `pr_info/steps/summary.md` (per-workflow phases, wrapping rule) and
> implement `pr_info/steps/step_7.md`. Tests first, then the wraps. Use the MCP
> tools only. Run mypy, ruff, the targeted pytest for `tests/workflows/create_plan/`
> (unit filter from CLAUDE.md), `check_file_size` and the formatter. This step
> is one commit.

## Precondition

`src/mcp_coder/workflows/create_plan/core.py` is 738 lines and must stay
≤ 750 (this step adds 7: one import, two 3-line `with` blocks). If
`check_file_size` reports it above 750 after formatting, extract code into a
new module as the issue's 750-line constraint names: move the commit/push
block (both `with log_phase(...)` blocks and their failure handling) into a
helper in `create_plan/prerequisites.py` that `core.py` calls. Do not add an
allowlist entry. Tests that patch `commit_all_changes` / `git_push` on `core`
must then patch them where the helper looks them up.

## WHERE

- `src/mcp_coder/workflows/create_plan/prerequisites.py`
- `src/mcp_coder/workflows/create_plan/core.py`
- New: `tests/workflows/create_plan/test_phase_lines.py`

## WHAT / HOW

Decorators in `prerequisites.py` (zero lines in `core.py`):

```python
@log_phase("prerequisites")
def check_prerequisites(project_dir: Path, issue_number: int) -> tuple[bool, IssueData]: ...
@log_phase("branch")
def manage_branch(...) -> str | None: ...
@log_phase("output_validation")
def validate_output_files(project_dir: Path) -> bool: ...
@log_phase("pr_info_setup")
def create_pr_info_structure(project_dir: Path) -> bool: ...
```

`core.py` — the direct git calls get `with` blocks (no helper exists):

```python
with log_phase("plan_commit") as phase:
    commit_result = commit_all_changes(commit_message, project_dir)
    if not commit_result["success"]:
        phase.fail()
...
with log_phase("plan_push") as phase:
    push_result = git_push(project_dir)
    if not push_result["success"]:
        phase.fail()
```

Everything else stays: `format_best_effort` (→ shared `formatter`),
`check_formatter_config` (→ `formatter_config`), the failure handling
(→ `failure_comment` / `label`). The three planning prompts are LLM calls and
stay unwrapped (their CLI start-up shows as unexplained time — accepted by the
issue).

## ALGORITHM

None beyond the wraps.

## DATA

Exit codes and failure comments unchanged.

## Tests (`tests/workflows/create_plan/test_phase_lines.py`) — write first

Use `phase_lines`; reuse the mocks of the existing create-plan workflow tests,
but leave the four decorated helpers **real** where a test asserts their
phase (patch their externals instead, e.g. `IssueManager`, `checkout_branch`,
the file system via `tmp_path`).

1. `check_prerequisites` with `IssueManager` patched to return an issue → one
   `prerequisites` pair.
2. `create_pr_info_structure(tmp_path)` → one `pr_info_setup` pair;
   `validate_output_files(tmp_path)` (files missing) → one
   `output_validation` pair, `ok`, returns False.
3. `run_create_plan_workflow` with the earlier steps patched to succeed,
   `commit_all_changes` returning `success=False` → `plan_commit` `error`, no
   `plan_push` line, return 1.
4. Same with a successful commit and `git_push` returning `success=False` →
   `plan_commit` `ok`, `plan_push` `error`.
5. Successful run → `plan_commit` and `plan_push` `ok`, each exactly once.
6. `manage_branch` (real) with `checkout_branch` and the GitHub externals
   (e.g. `IssueBranchManager` / `IssueManager` as used in `prerequisites.py`)
   patched → exactly one `branch` start/end pair.

## Checks

mypy, ruff, pytest `tests/workflows/create_plan/` (unit filter),
`check_file_size` (`core.py` ≤ 750), formatter.
