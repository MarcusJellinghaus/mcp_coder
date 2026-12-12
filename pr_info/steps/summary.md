# Summary — #1776: split `tests/hub/conftest.py` into builders, fakes and fixtures

Part of epic #1629. `tests/hub/conftest.py` (721 lines) holds plain builders, fake
classes and pytest fixtures for all of `tests/hub`. 162 files (163 import lines)
do `from tests.hub.conftest import …`. Goal: three files, each well below 650
lines, with no change to any moved statement.

Rules: pure move — `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`.

## Architectural / design changes

Test-support code only; no production code changes.

| Before | After |
|---|---|
| `tests/hub/conftest.py`: builders + fakes + fixtures (721) | `tests/hub/builders.py` (~240): plain builders, constants, `FnContributor` |
| | `tests/hub/fakes.py` (~400): fake engine / runner / clock / source / cycle, `SnapshotRecorder`, `EngineFactory`, `wait_for` |
| | `tests/hub/conftest.py` (~95): fixtures only |
| Test modules import helpers from a conftest | Test modules import from plain modules `tests.hub.builders` / `tests.hub.fakes`; no module imports from the conftest |

Dependency direction runs one way: `builders` ← `fakes` ← `conftest`
(a module that imports from the conftest cannot be imported back by it).

- `builders.py` and `fakes.py` are plain modules: they don't match `python_files`, so
  pytest collection is unchanged and they get no assert rewriting (moved code has no
  `assert`; the conftest's only assert, in `bot_wiring`, stays).
- Autouse fixtures (`_redirect_hub_log`, `bot_wiring`) stay in the conftest —
  outside it they would silently stop applying.
- `fakes.py` is Qt-free (imports `mcp_coder.hub.core` only): `tests/hub/ui/conftest.py`
  imports it before setting `QT_QPA_PLATFORM`.
- `fakes.py` imports `NOW` at module level: `FakeClock(start=NOW)` evaluates it at
  definition time.
- No re-exports: the conftest imports builder / fake names only for its own fixtures.
  mypy runs `strict = true` (includes `no_implicit_reexport`), so an importer that
  still takes a moved name from the conftest fails type checking.
- The "self-contained: imports production code and sibling modules of `tests/hub`
  only" rule moves from the conftest docstring to the `builders.py` / `fakes.py`
  docstrings.
- Nested conftests (`ui/`, `cycles/`) get nothing.

## Move plan

`tests/hub/builders.py` ← in original order:
`NOW`, `DEFAULT_REPO`, `ACTIVE_MODE`, `make_issue`, `make_catalogue`, `make_repo_ref`,
`make_registry`, `make_context`, `_repo_of`, `make_row_facts`, `make_row`,
`make_snapshot`, then `issue_facts`, `select_all`, `FnContributor`, `PART_CELL`,
`part_cell`.

`tests/hub/fakes.py` ← in original order:
`FakeActionRunner`, `_resolved_none`, `FakeEngine`, then `wait_for`, `FakeClock`,
`FakeSource`, `FakeCycle`, `SnapshotRecorder`, `EngineFactory`.

`tests/hub/conftest.py` keeps: `_redirect_hub_log`, `bot_wiring` (autouse),
`engine_factory`, `catalogue`, `registry`, `snapshot_builder`, `fake_engine`.

Move **by hand** (the issue rejects `move_symbol`): whole top-level statements,
nothing changed inside them. Import blocks: copy the conftest's whole import block
into the new file, then `run_ruff_fix(select=["F401"], target_directories=["tests/hub"])`
removes unused imports, then the formatter orders them.

Importer rewrite rule:
- Use only `from tests.hub.builders import …` / `from tests.hub.fakes import …`
  forms — never `import tests.hub.fakes as fakes` or module-qualified calls
  (`core/test_history_load.py` and `core/cycles/test_interactive_reconcile.py` use the
  name `fakes`; `core/test_publish.py` has a local `builders`).
- Fake names: `FakeActionRunner`, `FakeEngine`, `wait_for`, `FakeClock`, `FakeSource`,
  `FakeCycle`, `SnapshotRecorder`, `EngineFactory`. Every other imported name is a
  builder.
- Size: `core/assess/test_interactive_session.py` is at exactly 650 and imports
  builders only — a straight rename keeps it at 650; do not reflow it.
  `core/sources/test_pr_health_open_prs.py` (648) and `core/sources/test_pr_health.py`
  (646) need both modules — keep each import on a single line.

## Files created / modified

Created:
- `tests/hub/builders.py`
- `tests/hub/fakes.py`

Modified:
- `tests/hub/conftest.py` — blocks moved out, imports trimmed, docstring rewritten
- `tests/hub/catalogue_config.py` — module docstring names `builders.py` (name only)
- `tests/hub/test_fixtures.py` — module docstring (name only) + import lines
- `docs/hub/architecture.md` — line 209 sentence names `builders.py` / `fakes.py`
- Import lines of every importer (162 files), including the non-test helper modules
  `tests/hub/session_fixtures.py`, `tests/hub/core/assess/next_action_rows.py`,
  `tests/hub/core/sources/jenkins_fakes.py` and `tests/hub/ui/conftest.py`, and the two
  function-local imports in `tests/hub/ui/test_theme.py`. Folders touched:
  `tests/hub/`, `tests/hub/core/` (and `actions/`, `assess/`, `columns/`, `cycles/`,
  `footer/`, `rows/`, `sources/`), `tests/hub/ui/`.

Not touched: `vulture_whitelist.py` (its comments name fixtures that stay in the
conftest), `tach.toml`, `.importlinter`, `tests/hub/ui/conftest.py` fixtures,
`tests/hub/core/cycles/conftest.py`.

## Steps

1. `step_1.md` — create `builders.py`, rewrite all builder imports.
2. `step_2.md` — create `fakes.py`, conftest keeps fixtures only, rewrite all fake
   imports, fix stale docs, full acceptance verification.

TDD note: this is a pure move with no new behaviour, so no new tests are written. The
existing `tests/hub` suite is the guard, plus an unchanged collect-only count for
`tests/hub` (measured before and after each step — equal in both steps means equal
overall).
