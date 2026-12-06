# Summary — #1606 Hub packaging: PySide6 extras, `hub_ui_integration` marker, CI Qt setup

Part of epic #1561 (step H1p). Must merge before H1b (#1571).

## Goal

The implement workflow provisions its environment once, before the first plan
step, from the branch's `pyproject.toml`. This issue lands the Qt packaging,
test marker and CI Qt setup **before** H1b, so H1b's implement run starts with
Qt installed and every H1b step is fully checked.

No hub UI code, no CLI command, no import-contract changes (all H1b).

## Architectural / design changes

No `src/` code changes. The changes are packaging, tooling configuration,
test plumbing and CI:

1. **Optional dependencies (packaging layer)**
   - `hub = ["PySide6"]` — user-facing extra for the future hub window (D-10, D-90). No version floor.
   - `hub-test = ["PySide6-Essentials", "pytest-qt"]` — test-only, unconditional, **not** part of `dev` / `test`.
   - `hub-test-win = ["mcp-coder[hub-test]; sys_platform == 'win32'"]` — platform-gated wrapper,
     same pattern as `pywin32>=306; sys_platform == 'win32'`.
   - `[tool.mcp-coder.install] extras = "dev,hub-test-win"` (string, `get_install_extras` rejects a list).
     Effect: every `mcp-coder setup` on Windows (sessions, Jenkins executors) gets PySide6-Essentials +
     pytest-qt; Linux setups (Linux executor image, Ubuntu `vscodeclaude-template-install` CI job) stay
     Qt-free. This matters because pytest-qt imports Qt in `pytest_configure`: an unconditional install
     on a machine without Qt system libraries would break every pytest run.

2. **Static-analysis configuration**
   - pylint: `PySide6` in `extension-pkg-allow-list` (avoids E0611 on Qt C-extension imports).
   - mypy: override `pytestqt.*` → `ignore_missing_imports` (pytest-qt is not installed in the mypy job).
   - deptry: `hub-test`, `hub-test-win` are dev groups; name map `PySide6 = ["PySide6"]`;
     `DEP002` ignore for `PySide6` until H1b imports it in `src/` (H1b removes the ignore).

3. **Test layer**
   - New marker `hub_ui_integration`: excluded from every fast / unit-test run, selected in CI's
     existing integration-tests job.
   - New test package `tests/hub/ui/` with a conftest that defaults `QT_QPA_PLATFORM` to `offscreen`
     (no PySide6 import), and one smoke test that skips at module level when pytest-qt or PySide6 is
     missing (`pytest.importorskip` return values only — no `import` statements, no `type: ignore`,
     so pylint / mypy pass without Qt installed).

4. **CI (`.github/workflows/ci.yml`)** — no new job, no new required check:
   - integration-tests: installs `.[dev,langchain,hub-test]`, apt-installs Qt system libraries,
     runs with `QT_QPA_PLATFORM=offscreen`, selects `… or hub_ui_integration`.
   - unit-tests: excludes `hub_ui_integration`.
   - mypy entry installs `.[typecheck,hub]`; pylint entry installs `.[dev,langchain,hub]` and
     apt-installs the same Qt libraries (prefix of its `cmd`, no extra step).

Not changed on purpose: `MARKER_TRAP_CAVEAT` in `tools/ci_coverage_summary.py` (the marker runs in CI),
`.importlinter`, `tach`, `vulture_whitelist.py`. No test asserts the marker list.

## Files created / modified

| File | Change | Step |
|---|---|---|
| `pyproject.toml` | extras `hub`, `hub-test`, `hub-test-win`; install extras; pylint allow-list; mypy override; deptry entries | 1 |
| `docs/configuration/optional-dependencies.md` | rows for `hub`, `hub-test`, `hub-test-win` | 1 |
| `docs/hub/architecture.md` | §7: `PySide6>=6.x` → `PySide6` (no floor) | 1 |
| `pyproject.toml` | marker `hub_ui_integration` + `-m` usage comment | 2 |
| `tests/hub/ui/__init__.py` | **new**, empty package marker | 2 |
| `tests/hub/ui/conftest.py` | **new**, `QT_QPA_PLATFORM` default | 2 |
| `tests/hub/ui/test_qt_smoke.py` | **new**, one smoke test | 2 |
| `.claude/CLAUDE.md` | fast-run exclusion + marker list | 2 |
| `.run/pytest in tests - just unit tests.run.xml` | exclusion | 2 |
| `tools/get_pytest_performance_stats.bat` | exclusion | 2 |
| `.github/workflows/ci.yml` | unit-tests, integration-tests, mypy and pylint entries | 2 |

## Steps

- [Step 1](./step_1.md) — Packaging extras, install extras and tool configuration (+ docs).
- [Step 2](./step_2.md) — `hub_ui_integration` marker, smoke test, marker lists and CI Qt setup.

## Verification constraint

This issue's own implement run has **no Qt** (its environment was provisioned from `main`'s
`extras = "dev"`). The smoke test therefore skips locally; pylint, mypy, vulture, deptry,
lint-imports and tach must pass without PySide6 / pytest-qt installed. The offscreen run of the
smoke test is verified by CI's integration-tests job.
