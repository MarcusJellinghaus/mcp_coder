# Step 1 — Stronger clean check in vscodeclaude

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) of issue #1661, §4. Write the tests first, then the code. Run `run_format_code`, `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check`, and pytest with the unit filter on the test files listed below. Make one commit.

## Precondition
Write a scratch probe `.scratch/test_probe_1661_git_flags.py` and run it with `run_pytest_check(extra_args=["-p", "no:cacheprovider", ".scratch/test_probe_1661_git_flags.py"])`. It calls:
- `git_status(Path.cwd(), ["--porcelain=v2", "--branch", "--show-stash"])`
- `git_branch(Path.cwd(), ["-r", "--contains", "HEAD"])`

Both come from `mcp_workspace.git_operations.read_operations`. Assert that neither raises `ValueError` (the upstream flag allowlist). Delete the probe afterwards. If either raises, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/mcp_workspace_git.py`
- `src/mcp_coder/workflows/vscodeclaude/status.py`
- `src/mcp_coder/workflows/vscodeclaude/types.py`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- Tests:
  - new: `tests/workflows/vscodeclaude/test_folder_git_state.py`
  - update: `test_folder_git_status.py`, `test_status_display.py`, `test_assessment_orchestration.py`, `test_assessment_unknown.py`, `test_session_reopen.py` (all in `tests/workflows/vscodeclaude/`)

## WHAT

`mcp_workspace_git.py`: add `git_branch` and `git_status` to the existing `from mcp_workspace.git_operations.read_operations import (...)` block and to `__all__`.

`status.py`:
```python
DirtyReason = Literal["uncommitted", "unpushed", "stash"]

DIRTY_REASON_TEXT: dict[str, str] = {
    "uncommitted": "uncommitted changes",
    "unpushed": "unpushed commits",
    "stash": "stashed changes",
}

def get_folder_git_state(folder_path: Path) -> tuple[str, DirtyReason | None]: ...
def _local_work(folder_path: Path) -> DirtyReason | None: ...  # may raise
def get_folder_git_status(folder_path: Path) -> str:  # now: return get_folder_git_state(folder_path)[0]
```

`types.py`, on `SessionAssessment`, after `git_status`:
```python
dirty_reason: str | None = None  # "uncommitted" | "unpushed" | "stash" when git_status == "Dirty"
```
Do not add it to `_flatten`. The audit and explain formats stay unchanged.

`assessment.py`:
- `assess_session(..., dirty_reason: str | None = None)` passes `dirty_reason` into `SessionAssessment`.
- `build_assessments` calls `git_status, dirty_reason = get_folder_git_state(Path(session["folder"]))` in place of `get_folder_git_status`, and passes both on.
- Update the import from `.status`.

`session_reopen.py`:
```python
def dirty_reopen_message(reason: str | None) -> str:
    """'opened as is (<reason text>) — session files not updated'; None reads as uncommitted."""

DIRTY_REOPEN_MESSAGE = dirty_reopen_message("uncommitted")  # kept until step 2 moves the hub over
```
In `reopen_closed_session`, the dirty path returns `ReopenResult(True, dirty_reopen_message(assessment.dirty_reason))`.

## ALGORITHM
```
get_folder_git_state:
  missing → ("Missing", None); not a repo → ("No Git", None)
  wt = get_working_tree_status(path); not success → ("Error", None); not clean → ("Dirty", "uncommitted")
  try reason = _local_work(path) except Exception (log debug) → ("Error", None)   # GitPython errors are not importable
  return ("Dirty", reason) if reason else ("Clean", None)

_local_work:
  lines = git_status(path, ["--porcelain=v2", "--branch", "--show-stash"]).splitlines()
  ab = line starting "# branch.ab "; upstream = any line starting "# branch.upstream "
  if ab and its "+N" field != "+0" → "unpushed"            # ahead of upstream
  if not upstream and git_branch(path, ["-r", "--contains", "HEAD"]) == "No branches found." → "unpushed"
  if any line starting "# stash " → "stash"
  return None                                             # upstream set but no ab line = gone upstream = pushed
```

## DATA
- `get_folder_git_state` → `(status, reason)`. `status` is one of `"Clean" | "Dirty" | "Missing" | "No Git" | "Error"`. `reason` is set only when the status is `"Dirty"`.
- `get_folder_git_status` → `str`, the same contract as before.

## Tests
`test_folder_git_state.py` patches `status.is_git_repository`, `status.get_working_tree_status`, `status.git_status` and `status.git_branch`. Cases:
- clean, with an upstream and `# branch.ab +0 -0` → `("Clean", None)`
- ahead: `# branch.ab +2 -0` → `("Dirty", "unpushed")`
- no upstream, `git_branch` returns `"No branches found."` → `("Dirty", "unpushed")`
- no upstream, `git_branch` returns `"  origin/main"` → `("Clean", None)`
- gone upstream (`# branch.upstream` but no `# branch.ab`) → `("Clean", None)`, and `git_branch` is not called
- `# stash 1` → `("Dirty", "stash")`
- uncommitted → `("Dirty", "uncommitted")`, and `git_status` is not called
- `git_status` raises `RuntimeError` → `("Error", None)`
- `get_folder_git_status` returns the first element.

Updates:
- In `test_folder_git_status.py`, the "Clean" test also patches `git_status` to return a clean header.
- In `test_status_display.py`, `test_check_folder_dirty_clean` also patches `status.git_status` (a clean header with `# branch.upstream` and `# branch.ab +0 -0`) and `status.git_branch`. Otherwise the new wrapper runs real git on the non-repo `tmp_path`, gets `"Error"` and the test fails.
- In `test_assessment_orchestration.py` and `test_assessment_unknown.py`, `_GIT_STATUS` now points at `assessment.get_folder_git_state`, with `return_value=("Clean", None)`.
- Add a test that `build_assessments` copies `dirty_reason` into the assessment.
- In `test_session_reopen.py`, the dirty reopen expects `dirty_reopen_message(...)` for the assessment's reason. Add one case for `"unpushed"`.
