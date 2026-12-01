# Step 4 — `tach_docs.py`: insert tach's real diagram, fail on tach errors

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly.
> TDD: add the three tests to `tests/tools/test_tach_docs.py` first, then change
> `tools/tach_docs.py`. Do not run tach (not available). Run the checks, produce one commit.

## WHERE
- Modify: `tests/tools/test_tach_docs.py`
- Modify: `tools/tach_docs.py`
- Reference: mcp-tools-py `tools/tach_docs.py` (`reference_name="mcp-tools-py"`) for the
  f-string template and the Commands list.

## WHAT

### Tests first — `tests/tools/test_tach_docs.py`
Add a fixture and use it in the existing CRLF test too:
```python
@pytest.fixture(name="out_dir")
def fixture_out_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the script's repo root at tmp_path; return its output directory."""
    monkeypatch.setattr(tach_docs, "__file__", str(tmp_path / "tools" / "tach_docs.py"))
    return tmp_path / "docs" / "architecture" / "dependencies"
```
New tests:
1. `test_main_fails_on_empty_diagram(out_dir, monkeypatch)` — `get_mermaid_diagram` returns
   `"  "` → `main() == 1`, `dependency_graph.html` not written.
2. `test_main_fails_on_tach_error_and_shows_output(out_dir, monkeypatch, capsys)` —
   `get_mermaid_diagram` raises
   `subprocess.CalledProcessError(1, ["tach", "show"], output="tach stdout msg", stderr="tach stderr msg")`
   → `main() == 1`; captured output contains both messages; graph file not written.
3. `test_generate_graph_html_inserts_diagram()` —
   `html = tach_docs.generate_graph_html("graph TD\n    a --> b")`; assert the diagram text is
   in `html`, `"{{"` is not (f-string braces rendered), and `"tach_check"` is not.

### Implementation — `tools/tach_docs.py`
- `run_command`: `check=True`.
- `generate_graph_html(mermaid_content: str) -> str`:
  - f-string; double every CSS/JS brace (as mcp-tools-py's copy).
  - Replace the hard-coded `graph TD ... style ...` block with `{mermaid_content}`.
  - Remove the legend `<div class="legend">…</div>`, its CSS (`.legend`, `.legend-item`,
    `.legend-color`), and the "Architecture Layers" `<h2>` + `<ul>`.
  - Commands list = mcp-tools-py's wording:
    ```html
    <li><code>tach check</code> - Verify architectural boundaries</li>
    <li><code>tools/tach_docs.bat</code> or <code>tools/tach_docs.sh</code> - Regenerate this documentation</li>
    <li><code>tools/pydeps_graph.bat</code> or <code>tools/pydeps_graph.sh</code> - Generate pydeps visualization</li>
    ```
  - Keep title, subtitle with the `dependency_report.html` link, `.info`, `code`, `a` CSS.
- `main() -> int`: one `try` around all tach calls; write files only after all succeed.
  Keep `_write_lf` and the module list. Do not adopt mcp-workspace's `.rstrip(".py")`.

## ALGORITHM (`main`)
```
try:
    mermaid = get_mermaid_diagram()
    if not mermaid.strip(): print("ERROR: tach show --mermaid returned no diagram"); return 1
    reports = {module_name: get_dependency_report(module) for module in modules}
except CalledProcessError as exc: print error line, exc.stdout, exc.stderr; return 1
except FileNotFoundError as exc: print(f"ERROR: {exc} (is tach installed?)"); return 1
_write_lf(graph_path, generate_graph_html(mermaid)); _write_lf(report_path, generate_report_html(reports)); return 0
```
Print `exc.stdout`/`exc.stderr` to stdout (tach reports some failures on stdout); guard
`None` with `or ""`.

## DATA
`main` returns `0` on success, `1` on empty diagram or tach failure.

## Verification
- `search_files` for `tach_check` in `tools/` → no hits.
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`fix(tools): tach_docs uses tach's diagram and fails on tach errors`
