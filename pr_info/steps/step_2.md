# Step 2 — Group check plugin (`MCP_CODER_GROUP_SKIP_CHECK=1`)

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Architectural / design changes", items 1 and 2), then implement `pr_info/steps/step_2.md` with TDD: first the tests in `tests/test_ci_markers.py`, then the helpers and hooks in `tests/conftest.py`. One commit. Run the project's checks; all must pass.

## WHERE

- `tests/conftest.py` — helpers and hooks, placed after the imports, before the fixtures.
- `tests/test_ci_markers.py` — **new** file; this step adds only the plugin helper tests (step 3 adds the guard).
- `vulture_whitelist.py` — two entries for the hooks.

## WHAT

```python
GROUP_SKIP_CHECK_ENV = "MCP_CODER_GROUP_SKIP_CHECK"
_ran_markers: set[str] = set()  # keyword names of tests that passed or failed

def _marker_terms(expr: str) -> tuple[set[str], set[str]]:
    """Split a -m expression into (positive, negated) names; `and`/`or`/`not` dropped."""

def _integration_markers(ini_markers: Iterable[str]) -> set[str]:
    """Names of registered markers ending in `integration` ("name: description" lines)."""

def _unrun_groups(markexpr: str, registered: set[str], ran: set[str]) -> list[str]:
    """Sorted registered markers named positively in markexpr with no test that ran."""

def pytest_runtest_logreport(report: pytest.TestReport) -> None: ...
def pytest_sessionfinish(session: pytest.Session) -> None: ...
```

## ALGORITHM

```
_marker_terms: tokens = re.findall(r"\w+", expr); for each token not in {and, or, not}:
    add to negated if previous token == "not" else to positive
pytest_runtest_logreport: if (report.when == "call" and report.passed) or report.failed:
    _ran_markers.update(report.keywords)
pytest_sessionfinish: return if env var != "1" or hasattr(session.config, "workerinput")
    unrun = _unrun_groups(config.option.markexpr or "", _integration_markers(config.getini("markers")), _ran_markers)
    for g in unrun: terminalreporter.write_line(f"{ENV}: marker group {g} is selected by -m, but no test in it passed or failed")
    if unrun and session.exitstatus == pytest.ExitCode.OK: session.exitstatus = pytest.ExitCode.TESTS_FAILED
```

## HOW

- Hooks are plain module-level functions in the root `tests/conftest.py`; pytest discovers them by name. `pytest_sessionfinish` declares only `session` (pluggy allows a subset of hook arguments).
- `_unrun_groups` = `sorted((positive & registered) - ran)`. Skips are never counted: "only skips" and "nothing collected" both mean "not in `ran`".
- Terminal reporter: `session.config.pluginmanager.get_plugin("terminalreporter")`; skip printing when it is `None`.
- Add `import re` and `Iterable` (from `collections.abc`) if not present.
- Docstrings say what the check does and why it is off by default (local runs where whole groups skip must stay green) and why it runs on the controller (it sees every report under xdist).
- `vulture_whitelist.py`: add, with a comment `# tests/conftest.py - pytest hooks of the marker group check, called by pytest`:
  `_.pytest_runtest_logreport` and `_.pytest_sessionfinish`.

## TESTS (`tests/test_ci_markers.py`, written first)

Import: `from tests.conftest import _integration_markers, _marker_terms, _unrun_groups`.

- `_marker_terms("a_integration or b_integration")` → `({"a_integration", "b_integration"}, set())`.
- `_marker_terms("not a_integration and not b_integration")` → `(set(), {"a_integration", "b_integration"})`.
- `_marker_terms("(a_integration or b_integration) and not c_integration")` → positive `{a, b}`, negated `{c}`.
- `_integration_markers(["git_integration: text", "real_formatters: text"])` → `{"git_integration"}`.
- `_unrun_groups`:
  - named group absent from `ran` (only skips, or nothing collected) → `["a_integration"]`;
  - named group in `ran` → `[]`;
  - `not a_integration` with `a_integration` not in `ran` → `[]`;
  - token that is not a registered marker (e.g. `integration`, `foo`) → ignored;
  - result sorted.

Hook tests: also `import tests.conftest as group_check` and call `group_check.pytest_runtest_logreport` / `group_check.pytest_sessionfinish` directly with stub objects (`SimpleNamespace`): a report with `when`, `passed`, `failed`, `skipped`, `keywords`; a session with `exitstatus` and `config` (`option.markexpr`, `getini` returning `["a_integration: text"]`, `pluginmanager.get_plugin` returning `None`). Use `monkeypatch.setenv` / `monkeypatch.delenv` for `MCP_CODER_GROUP_SKIP_CHECK` and `monkeypatch.setattr(group_check, "_ran_markers", set())` so no test leaks into the real set. Pass the stubs through `typing.cast(pytest.TestReport, ...)` / `cast(pytest.Session, ...)` so mypy strict accepts them. With `-m 'a_integration'` and `a_integration` not run:

- env var not `1` (unset, or `"0"`) → `exitstatus` stays `pytest.ExitCode.OK`;
- env var `1`, `config` has a `workerinput` attribute (xdist worker) → `exitstatus` stays `OK`;
- env var `1`, controller → `exitstatus` becomes `pytest.ExitCode.TESTS_FAILED`;
- env var `1`, controller, `exitstatus` already non-`OK` (e.g. `INTERRUPTED`) → unchanged;
- `pytest_runtest_logreport` (parametrized): `call` passed → keywords added; failed at `setup` and at `call` → added; skipped at `setup` and at `call` → not added; passed at `setup` / `teardown` → not added.

## DATA

- `_marker_terms` → `tuple[set[str], set[str]]` (positive, negated).
- `_unrun_groups` → `list[str]`, sorted marker names.
- Side effect of `pytest_sessionfinish`: printed lines + `session.exitstatus` set to `pytest.ExitCode.TESTS_FAILED`.
