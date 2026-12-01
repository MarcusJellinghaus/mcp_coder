# Step 2 — `read_github_deps.py`: adopt mcp-tools-py's copy, add tests

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> TDD: write `tests/tools/test_read_github_deps.py` first (it fails because `main` takes no
> `project_dir`), then update `tools/read_github_deps.py`. Run the checks, produce one commit.

## WHERE
- New: `tests/tools/test_read_github_deps.py`
- Modify: `tools/read_github_deps.py`
- Reference: mcp-tools-py `tools/read_github_deps.py` and `tests/test_read_github_deps.py`
  (read via `mcp__mcp-workspace__read_reference_file`, `reference_name="mcp-tools-py"`).
  If either file is missing there, write one line to `pr_info/.blocked.txt` and stop.

## WHAT

### Tests first — `tests/tools/test_read_github_deps.py`
Load the module like `tests/tools/test_ci_coverage_summary.py` does (not `from tools...`):

```python
_TOOL_PY = Path(__file__).resolve().parents[2] / "tools" / "read_github_deps.py"

def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("read_github_deps", _TOOL_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

read_github_deps = _load()

def _write_pyproject(tmp_path: Path, content: str) -> None:
    (tmp_path / "pyproject.toml").write_text(textwrap.dedent(content), encoding="utf-8")
```

Port mcp-tools-py's 6 tests unchanged in substance, calling
`read_github_deps.main(project_dir=tmp_path)`:
1. `test_packages_generates_install_command`
2. `test_packages_no_deps_generates_no_deps_command`
3. `test_both_packages_and_no_deps`
4. `test_missing_pyproject_returns_silently`
5. `test_empty_config_returns_silently`
6. `test_multiple_packages_grouped_in_one_command`

Add:
```python
def test_specs_prints_one_spec_per_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """--specs prints each `packages` spec on its own line and omits packages-no-deps."""
    # pyproject: packages = [a, b], packages-no-deps = [c]
    monkeypatch.setattr(sys, "argv", ["read_github_deps.py", "--specs"])
    read_github_deps.main(project_dir=tmp_path)
    assert capsys.readouterr().out.splitlines() == [a, b]
```

### Implementation — `tools/read_github_deps.py`
Replace with mcp-tools-py's copy. Signature:
```python
def main(project_dir: Path | None = None) -> None:
```
Module docstring: mcp-tools-py's text, with `mcp-coder install` reworded to
`mcp-coder setup`:

```
Print uv pip install commands for GitHub dependency overrides.

Used by the CI install step (``--specs``). Reads
[tool.mcp-coder.install-from-github] from pyproject.toml without requiring
any installed packages. ``mcp-coder setup`` reads the same section itself.

Output format (one command per line):
    ...
With --specs, ... (unchanged paragraph)
```

## ALGORITHM
```
project_dir = project_dir or <repo root from __file__>
if no pyproject.toml: return
gh = data["tool"]["mcp-coder"]["install-from-github"] (default {})
if "--specs" in sys.argv[1:]: print each spec of gh["packages"]; return
print 'uv pip install "<p1>" "<p2>"' if packages
print 'uv pip install --no-deps "<p>"...' if packages-no-deps
```

## DATA
Returns `None`; output on stdout only. `--specs` output is identical to today's.

## Verification
Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests (the new file
must pass).

## Commit
`chore(tools): adopt read_github_deps from mcp-tools-py and add tests`
