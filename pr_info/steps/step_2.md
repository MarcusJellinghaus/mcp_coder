# Step 2 — `tests/hub/fakes.py`, fixtures-only conftest, stale docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
for issue #1776. Step 1 is done (`tests/hub/builders.py` exists). Pure move by hand:
move the remaining fake classes and helpers from `tests/hub/conftest.py` into a new
`tests/hub/fakes.py` without changing them, leave only fixtures in the conftest,
rewrite every remaining `from tests.hub.conftest import …`, and fix the three stale
references named below. Do not use `move_symbol`. Produce exactly one commit.

## WHERE

- Create: `tests/hub/fakes.py`
- Modify: `tests/hub/conftest.py`, `tests/hub/test_fixtures.py` (docstring + import),
  `docs/hub/architecture.md` (line 209), import lines of every file still matching
  `from tests\.hub\.conftest import` in `tests/` (includes `tests/hub/ui/conftest.py`
  and both function-local imports in `tests/hub/ui/test_theme.py`)

## WHAT

`tests/hub/fakes.py` receives, unchanged and in this order (verify by name):

- Block C: `FakeActionRunner` (`run(action_id, key=None, repo=None) -> Future[ActionResult]`),
  `_resolved_none() -> Future[None]`, `FakeEngine` (`__init__(snapshots=(), runner=None, *, settings_path, columns=None)`)
- Block D: `wait_for(predicate, timeout=5.0)`, `FakeClock(start=NOW)`,
  `FakeSource`, `FakeCycle`, `SnapshotRecorder`, `EngineFactory(tmp_path)`

`tests/hub/conftest.py` keeps only the fixtures, unchanged: `_redirect_hub_log`
(autouse), `fixture_bot_wiring` (`bot_wiring`, autouse), `fixture_engine_factory`,
`fixture_catalogue`, `fixture_registry`, `fixture_snapshot_builder`,
`fixture_fake_engine`.

## HOW

`fakes.py`:
- Module docstring (new text): fakes and engine factory for hub tests (action
  runner, engine, clock, source, cycle, snapshot recorder, `wait_for`);
  self-contained — imports production code and sibling modules of `tests/hub` only,
  never other test packages; Qt-free (`tests/hub/ui/conftest.py` imports it before
  setting `QT_QPA_PLATFORM`).
- Imports: `from __future__ import annotations`, a copy of the conftest's import
  block, plus module-level `from tests.hub.builders import NOW, make_registry, make_snapshot, select_all`.
  Nothing from `conftest`.

`conftest.py`:
- Imports end up as what the fixtures use, e.g.
  `from tests.hub.builders import make_catalogue, make_registry, make_snapshot` and
  `from tests.hub.fakes import EngineFactory, FakeEngine` (no re-export use).
- Docstring rewritten as a whole: pytest fixtures shared by every subfolder of
  `tests/hub/` (hub-log redirect and bot wiring autouse; engine factory, catalogue,
  registry, snapshot builder, fake engine); plain helpers live in
  `tests.hub.builders` and `tests.hub.fakes`, session helpers in
  `tests.hub.session_fixtures`.

Stale references (names only):
- `tests/hub/test_fixtures.py` docstring: shared hub fixtures in
  `tests/hub/conftest.py` and helpers in `tests/hub/builders.py` / `tests/hub/fakes.py`.
- `docs/hub/architecture.md` line 209: `tests/hub/builders.py` holds the snapshot
  builder, `tests/hub/fakes.py` the fake engine that delivers scripted snapshots and
  the fake action runner (H1a, Qt-free); rest of the sentence unchanged.

## ALGORITHM

```
count_before = collect-only count of tests/hub
cut blocks C and D from conftest.py; paste into fakes.py (C then D) under docstring + imports
rewrite conftest docstring; add builders/fakes imports for the fixtures
for each remaining "from tests.hub.conftest import X": replace module with "tests.hub.fakes"
fix test_fixtures.py docstring and architecture.md sentence
run_ruff_fix(select=["F401"], target_directories=["tests/hub"]); format; checks
```

Rewrite details:
- Only `from tests.hub.fakes import …` forms — never `import tests.hub.fakes as fakes`
  or module-qualified calls (`core/test_history_load.py` and
  `core/cycles/test_interactive_reconcile.py` use the name `fakes`).
- `core/sources/test_pr_health_open_prs.py`, `core/sources/test_pr_health.py`:
  single-line imports.

## DATA

No new data structures. Expected sizes: `fakes.py` ≈ 400, `conftest.py` ≈ 95.

## Verification (acceptance criteria of the issue)

- Search `from tests\.hub\.conftest import` in `tests/`: zero hits.
- `check_file_size(max_lines=650)` passes for `builders.py`, `fakes.py`, `conftest.py`,
  and every rewritten importer is ≤ 650 lines.
- Compact diff against the base branch shows only moves, import lines and the
  allowed docstring / doc edits.
- Collect-only count of `tests/hub` (same command as step 1:
  `run_pytest_check(extra_args=["-o", "addopts=", "--collect-only", "-q", "tests/hub"])`)
  equals `count_before`.
- mypy, ruff, pytest (unit suite plus `hub_ui_integration`), pylint, vulture,
  lint-imports and tach pass.

If any of these cannot be met without changing moved code, write one line to
`pr_info/.blocked.txt` and stop.

## Commit

`refactor(tests/hub): move hub test fakes to tests/hub/fakes.py`
