# Step 2 — `hub_ui_integration` marker, smoke test, marker lists and CI Qt setup

See [summary.md](./summary.md) for context (issue #1606, design changes, file list).
Requires Step 1 (the `hub-test` extra that CI installs).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement Step 2 only: write the smoke test package `tests/hub/ui/` first, then register the
> `hub_ui_integration` marker in `pyproject.toml`, add the marker to the fast-run exclusion lists
> (`.claude/CLAUDE.md`, `.run/pytest in tests - just unit tests.run.xml`,
> `tools/get_pytest_performance_stats.bat`) and update `.github/workflows/ci.yml`.
> Do not touch `MARKER_TRAP_CAVEAT` in `tools/ci_coverage_summary.py`. Run the checks listed
> below, format, and make exactly one commit.

## TDD order

1. Write `tests/hub/ui/__init__.py`, `conftest.py`, `test_qt_smoke.py`.
2. Run `run_pytest_check(markers=["hub_ui_integration"])` → **red**: `--strict-markers` rejects the
   unregistered marker.
3. Register the marker → rerun → **green**: 0 items collected, 1 module skipped at collection by the
   module-level `pytest.importorskip` (skip reason names `pytestqt`); exit code 5 (NO_TESTS_COLLECTED)
   is expected in this Qt-less run.

## WHERE

- `tests/hub/ui/__init__.py` (new, empty)
- `tests/hub/ui/conftest.py` (new)
- `tests/hub/ui/test_qt_smoke.py` (new)
- `pyproject.toml`
- `.claude/CLAUDE.md`
- `.run/pytest in tests - just unit tests.run.xml`
- `tools/get_pytest_performance_stats.bat`
- `.github/workflows/ci.yml`

## WHAT

### `tests/hub/ui/conftest.py`

```python
"""Qt platform for the hub UI tests: offscreen unless the caller set one.

Set at import, before pytest-qt creates the QApplication, so unattended runs
(CI, executors, desktops) never open a window. No PySide6 import here: the
tests skip at module level where Qt is not installed.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
```

### `tests/hub/ui/test_qt_smoke.py`

Module-level guards use `pytest.importorskip` **return values**, no `import` of PySide6 / pytestqt and
no `type: ignore` (this run has no Qt; an ignore would become unused-ignore in CI's mypy).
Module level because the `qtbot` fixture is set up before the test body runs.

```python
"""Qt smoke test: pytest-qt and PySide6 load and a widget shows offscreen.

Selected by ``-m hub_ui_integration``; skips where the ``hub-test`` extra is
not installed.
"""

from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")


def test_widget_shows_offscreen(qtbot: Any) -> None:
    widget = QtWidgets.QWidget()
    qtbot.addWidget(widget)
    with qtbot.waitExposed(widget):
        widget.show()
    assert widget.isVisible()
    widget.close()
```

`qtbot.waitExposed` is a context manager in pytest-qt 4+, with a 5 s default timeout — the test never blocks.

## HOW — marker lists

### `pyproject.toml` `[tool.pytest.ini_options]`

- `markers`: add after `hub_probe_integration`:
  `"hub_ui_integration: hub Qt UI tests via pytest-qt (needs the hub-test extra; runs offscreen in CI integration-tests)",`
- Usage comment: add `# -m "hub_ui_integration"  (needs the hub-test extra)` after the `hub_probe_integration` line.

### Fast-run exclusion strings

In each of these, the existing `-m` expression ends in `and not hub_probe_integration`; append
` and not hub_ui_integration` right after it (leave the rest of each expression unchanged):

- `.claude/CLAUDE.md` — the fast unit-test `run_pytest_check` example
- `.run/pytest in tests - just unit tests.run.xml` — insert before the closing `\&quot;`
- `tools/get_pytest_performance_stats.bat` — the `[1/3] UNIT TESTS` `pytest -m` line
- `.github/workflows/ci.yml` — unit-tests `pytest -m '…'`

Also in `.claude/CLAUDE.md`, the `Markers:` line: append `` `hub_ui_integration` `` after `` `hub_probe_integration` ``.

If any of these expressions does not contain `and not hub_probe_integration`, write one line to
`pr_info/.blocked.txt` and stop.

## HOW — `.github/workflows/ci.yml`

1. **push-checks, mypy entry**: add `install: ".[typecheck,hub]"`.
2. **pr-checks, pylint entry**: `install: ".[dev,langchain,hub]"` and prefix the apt install to `cmd`:
   ```yaml
   # Qt system libs: astroid imports the allow-listed PySide6 C extensions; same list as integration-tests
   - {name: "pylint", install: ".[dev,langchain,hub]", cmd: "sudo apt-get update && sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 && pylint --version && pylint ./src ./tests ./tools"}  # configuration via pyproject.toml
   ```
3. **unit-tests**: exclusion as above.
4. **integration-tests**:
   - Add a step after "Set up Python 3.11", before "Install dependencies":
     ```yaml
     # PySide6 needs these for the hub_ui_integration tests; same list as the pylint entry
     - name: Install Qt system libraries
       run: sudo apt-get update && sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3
     ```
   - "Install dependencies": the final line installs `".[dev,langchain,hub-test]"` (leave the
     lowest-deps line unchanged).
   - "Run integration-tests": add `QT_QPA_PLATFORM: offscreen` to its `env`, and select
     `-m 'git_integration or install_integration or setup_integration or hub_ui_integration'`.

No new job, no renamed job, no step-level `if`.

## ALGORITHM (smoke test)

```
module import: skip module unless pytestqt and PySide6.QtWidgets import
create QWidget, register with qtbot (auto-closed at teardown)
inside waitExposed(widget): show widget
assert widget visible
close widget
```

## DATA

- `QtWidgets`: module object returned by `importorskip` (typed `Any`).
- Local run (no Qt): `-m hub_ui_integration` → 0 collected, 1 skipped at module level.

## Checks (all must pass)

1. `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto"], markers=["hub_ui_integration"])`
   → passes when `tests/hub/ui/test_qt_smoke.py` is reported as one skipped module (or its test passes if
   Qt happens to be installed); exit code 5 (NO_TESTS_COLLECTED) counts as a pass. Only on a collection
   error or a test failure, write one line to `pr_info/.blocked.txt` and stop.
2. Fast unit tests with the updated filter from `.claude/CLAUDE.md` (`-n auto`).
3. `run_pylint_check`, `run_mypy_check`, `run_ruff_check`, `run_vulture_check`,
   `run_deptry_check`, `run_lint_imports_check`, `run_tach_check`.

The CI changes (`ci.yml`) cannot run locally; the offscreen smoke run is verified by CI's
integration-tests job after push.

## Commit

Run `mcp__mcp-tools-py__run_format_code`, then commit (explicit `paths`):
`test(hub): add hub_ui_integration marker, Qt smoke test and CI Qt setup`
