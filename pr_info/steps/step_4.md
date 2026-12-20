# Step 4 — Real toolkit: entry-point smoke test replaces the two real-toolkit unit tests

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Add one `toolkit_integration` smoke test that loads mcp-tools-py through the
> real `mcp_coder.toolkits` entry-point registry and runs `test@quick`; delete
> the two unit tests that run the real `PythonToolkit`; run the smoke test in
> `.github/workflows/upstream-compat-check.yml`. Step 1 already registered the
> marker. One commit.

## WHERE / WHAT

### 1. New `tests/utils/test_toolkit_entry_points.py` (test first)

```python
"""Smoke test: the real toolkit registry loads and runs mcp-tools-py."""

pytestmark = [pytest.mark.toolkit_integration, pytest.mark.real_toolkit_config]

def test_mcp_tools_py_loads_and_runs_through_entry_point(tmp_path: Path) -> None: ...
```

- `real_toolkit_config` turns off the autouse `_resolvable_formatter`
  registry and toolkit-table patches (`tests/conftest.py`), so the test runs
  the real path: entry point → load → describe → run. It also loses the
  injected toolkit table, so the tmp project names the toolkit itself (there
  is no default toolkit).
- Imports: `load_toolkit`, `run_request` from `mcp_coder.utils.toolkit_runner`.

**ALGORITHM**
```
write tmp_path/pyproject.toml: '[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n'
write tmp_path/tests/test_sample.py: one passing test, one failing test
loaded = load_toolkit(tmp_path)
assert loaded.name == "mcp-tools-py"
result = run_request(loaded, tmp_path, "test@quick")
assert result.status == "findings", result.summary
assert result.findings
```

No assertion on finding keys or shape — that is the accepted gap until
mcp-coder-utils#101 lands.

**Precondition:** the test must pass unpatched when run with
`-m toolkit_integration`. It depends on the installed entry-point metadata of
mcp_coder and mcp-tools-py. If it fails because the toolkit is not registered
or does not load (stale install, missing `pytest-json-report`), write one line
to `pr_info/.blocked.txt` and stop.

### 2. `tests/utils/test_toolkit_runner.py`

Delete `test_real_toolkit_test_unattended` (end of file). All imports stay in
use (`_loaded` helper and the runner tests use them).

### 3. `tests/workflow_steps/rebase/test_checks.py`

- Delete `test_real_toolkit_failing_test`.
- Remove the line
  `from mcp_coder.utils.toolkit_runner import LoadedToolkit, load_toolkit_config`;
  the deleted test was its only user.
- Module docstring: drop ", except for one test that runs the real
  ``PythonToolkit``" so it reads that `load_toolkit` and `run_request` are
  patched to return `ActionResult`s directly.

### 4. `.github/workflows/upstream-compat-check.yml`

- Append a step after "Import every mcp_coder module (strict)":
  ```yaml
  - name: Toolkit entry-point smoke test
    if: ${{ !cancelled() && steps.install.outcome == 'success' }}
    run: pytest tests/utils/test_toolkit_entry_points.py -m toolkit_integration -n 0
  ```
  (By path: without it pytest would collect the whole suite.)
- Header comment: mention the toolkit entry-point smoke test alongside mypy
  and the import check.

## HOW

No production change; `load_toolkit` / `run_request` are used as-is.

## DATA

`run_request` returns `ActionResult` with `status == "findings"` and a
non-empty `findings` list for the failing sample test.

## Done when

- The smoke test passes unpatched under `-m toolkit_integration` and is
  excluded by the unit filter.
- No unit test runs the real toolkit any more.
- Project checks pass.
