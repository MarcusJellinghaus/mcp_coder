# Step 3 — The recording builder decides the exit code

Read `pr_info/steps/summary.md` first (sections 1 and 2 of "Architectural / design changes", "Audit").
After steps 1–2 every printed `[ERR]` row is a failure that counts and every counted failure prints an `[ERR]`
row, except `langchain_core` missing (now counts, deliberate).

## LLM prompt

> Implement step 3 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_3.md`.
> Add `RecordingSectionBuilder`, make `execute_verify` return its exit code, delete `_compute_exit_code` and every
> `*_ok` flag in `_run_verify`, add the `run_verify` test helper with the invariant, and rewrite the exit-code tests
> as "this situation prints `[ERR]` in this section → exit 1". Patch targets stay as they are. The section printers
> keep their `bool` return in this step (unused; step 4 drops it). One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify_formatting.py` — add `RecordingSectionBuilder`
- `src/mcp_coder/cli/commands/verify.py` — `execute_verify`, `_run_verify`
- `src/mcp_coder/cli/commands/verify_exit_code.py` — delete `_compute_exit_code`; keep `_collect_install_hints`,
  `_install_instructions`; module docstring → install hints
- Tests: `tests/cli/commands/conftest.py` (helper), `test_verify_exit_codes.py`, `test_verify_exit_codes_git.py`,
  `test_verify_exit_codes_github.py`, `test_verify_exit_code_orchestration.py` (rewrite),
  `test_verify_project_section.py::TestExecuteVerifyProjectExit::test_project_result_drives_exit_code` (see below),
  `test_verify_orchestration.py` (`perm_workflows_read` gets `"severity": "warning"` in
  `test_github_section_renders_permission_probes`), `test_auth_error_display.py`.

## WHAT

```python
class RecordingSectionBuilder(SectionBuilder):
    """SectionBuilder that notes whether any [ERR] row was added."""
    def __init__(self) -> None: ...          # self.failed = False
    def add(self, *lines: Line) -> None: ...
    @property
    def exit_code(self) -> int: ...          # 1 if self.failed else 0

def execute_verify(args: argparse.Namespace) -> int: ...
def _run_verify(args: argparse.Namespace, out: SectionBuilder) -> None: ...
```

Test helper (`tests/cli/commands/conftest.py`):

```python
class _SpyBuilder(RecordingSectionBuilder):   # also keeps every Row
    rows: list[Row]

def run_verify(**arg_overrides: Any) -> int:  # step 7 adds `probes`
```

## HOW

- `execute_verify`: `out = RecordingSectionBuilder()`, then `with out: _run_verify(args, out)`; log and return
  `out.exit_code`. Not `with RecordingSectionBuilder() as out:` — upstream `SectionBuilder.__enter__` returns
  `SectionBuilder`, so mypy would type `out` without `exit_code`.
- `_run_verify`: drop `prompts_ok`, `project_ok`, `file_access_ok`, `jenkins_ok`, `claude_mcp_ok`,
  `test_prompt_ok`, `tools_exposed_ok` and the final `_compute_exit_code` call. `_print_project_section` /
  `_print_file_access_section` are called without using their result; `tools_rows, _ = _format_tools_exposed_section(...)`.
  Keep `mcp_config_ok` and `claude_env_blocked` (control flow). Keep `config_result` only for its entries. Keep
  `claude_result`, `langchain_result`, `github_result` for the install hints. Keep the MLflow `timestamp` before LLM TEST.
- Remove the dead `patch(f"{_VERIFY}.log_to_mlflow", create=True)` patches (conftest `_make_verify_mocks`,
  `test_auth_error_display.py`, `test_verify_exit_code_orchestration.py`, others found by search).
- Fixtures returning `{"overall_ok": False}` with no rows (git / GitHub exit-code tests) get a failed row,
  e.g. `{"token_configured": {"ok": False, "value": "missing"}, "overall_ok": False}`.
- `test_project_result_drives_exit_code` forces the exit code through `patch("…verify._print_project_section",
  return_value=project_ok)`, which no longer has an effect once `_compute_exit_code` is gone, so it is rewritten here:
  a `side_effect` that opens PROJECT and adds `Row("Toolkit", STATUS_SYMBOLS["failure"] if not project_ok else
  STATUS_SYMBOLS["success"], "x")`, then closes; exit asserted through `run_verify`. The other return-value tests
  stay green (the printers still return `bool`) and are rewritten in step 4.

## PR description

The audit table in `pr_info/steps/summary.md` is confirmed by this step's tests. Put the confirmed table
(corrected where a test disagreed) in this commit's message body and under `## Pull Request` in
`pr_info/TASK_TRACKER.md`, so it is copied into the PR description before `pr_info/` is deleted.

## ALGORITHM

```
RecordingSectionBuilder.add(*lines):
    if any(isinstance(l, Row) and l.marker == STATUS_SYMBOLS["failure"] for l in lines): self.failed = True
    super().add(*lines)

run_verify(**overrides):
    out = _SpyBuilder(); with out: _run_verify(_make_args(**overrides), out)
    failed = any(r.marker == STATUS_SYMBOLS["failure"] for r in out.rows)
    assert out.exit_code == (1 if failed else 0); return out.exit_code
```

## DATA

`RecordingSectionBuilder.failed: bool`, `.exit_code: int`. `_SpyBuilder.rows: list[Row]`.

## Tests (write first)

- `RecordingSectionBuilder`: `add(Row(.., "[ERR]", ..))` → `exit_code == 1`; `[WARN]`/`[OK]`/str lines → 0;
  `section()` with an `[ERR]` row → 1 (goes through `add`).
- `execute_verify` returns 1 when a section prints `[ERR]` and 0 otherwise (one test each).
- Rewrite the exit-code tests through `run_verify` (patches as today), one test per audit row in the summary:
  situation → `[ERR]` in that section → exit 1. Plus exit 0 for: MLflow not installed / disabled, a failed
  for-completeness section, ENVIRONMENT package missing, `available_models` failing, GitHub host unreachable
  (only `[WARN]`). Plus `langchain_core` missing → exit 1.
- Keep one or two `main()`-path tests in `test_verify_exit_code_orchestration.py` (CLI returns the exit code).
- If any audit row in `pr_info/steps/summary.md` turns out wrong, fix the code so the contract holds and
  correct that table row.
