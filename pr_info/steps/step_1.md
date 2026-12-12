# Step 1 — `tests/hub/builders.py` and builder imports

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
for issue #1776. Pure move by hand: move whole top-level statements from
`tests/hub/conftest.py` into a new `tests/hub/builders.py` without changing them,
then rewrite every builder import. Allowed extra edits: import lines, the
`builders.py` module docstring, and the name in the `tests/hub/catalogue_config.py`
docstring. Do not use `move_symbol`. Produce exactly one commit.

## WHERE

- Create: `tests/hub/builders.py`
- Modify: `tests/hub/conftest.py`, `tests/hub/catalogue_config.py` (docstring),
  import lines of every file found by searching `from tests\.hub\.conftest import`
  in `tests/`

## WHAT

`tests/hub/builders.py` receives, unchanged and in this order (current conftest
line numbers, verify by name):

- Block A (lines 83–255): `NOW`, `DEFAULT_REPO`, `ACTIVE_MODE`, `make_issue(...)`,
  `make_catalogue()`, `make_repo_ref(name, order=0)`, `make_registry(*names)`,
  `make_context(**overrides)`, `_repo_of(issue)`, `make_row_facts(issue, *, repo, parts)`,
  `make_row(**overrides)`, `make_snapshot(*, rows, issues, **overrides)`
- Block B (lines 394–431): `issue_facts(*numbers, repo, at)`, `select_all(name, order, scopes)`,
  `FnContributor` (frozen dataclass), `PART_CELL`, `part_cell(part)`

Signatures, bodies, comments and `# pylint:` pragmas stay exactly as they are.

## HOW

Module docstring of `builders.py` (new text; one or two lines plus the moved rule):
plain builders for hub tests (issues, catalogue, registry, context, rows, snapshots,
contributors); self-contained — imports production code and sibling modules of
`tests/hub` only, never other test packages.

Imports:
- `builders.py`: `from __future__ import annotations`, then a copy of the conftest's
  whole import block (unused ones are removed below). No import from `conftest` or `fakes`.
- `conftest.py`: keep its import block and add
  `from tests.hub.builders import NOW, make_catalogue, make_registry, make_snapshot, select_all`
  (the fakes still in the conftest and the fixtures use these).

## ALGORITHM

```
count_before = collect-only count of tests/hub
cut blocks A and B from conftest.py; paste into builders.py (A then B) under docstring + imports
for each importer: names = imported names
    builders-only -> replace module "tests.hub.conftest" with "tests.hub.builders"
    mixed         -> one "from tests.hub.builders import <builder names>" line
                     + "from tests.hub.conftest import <fake names>" line (rewritten in step 2)
    fakes-only    -> unchanged in this step
run_ruff_fix(select=["F401"], target_directories=["tests/hub"]); format; checks
assert collect-only count of tests/hub == count_before
```

Collect-only command (same before and after):
`run_pytest_check(extra_args=["-o", "addopts=", "--collect-only", "-q", "tests/hub"])`.

Rewrite details:
- Fake names (stay on `tests.hub.conftest` in this step): `FakeActionRunner`,
  `FakeEngine`, `wait_for`, `FakeClock`, `FakeSource`, `FakeCycle`,
  `SnapshotRecorder`, `EngineFactory`.
- Only `from tests.hub.builders import …` forms; no module-qualified calls.
- `core/assess/test_interactive_session.py` (650 lines): straight rename only.
- `core/sources/test_pr_health_open_prs.py`, `core/sources/test_pr_health.py`:
  single-line imports.
- Includes helper modules `tests/hub/session_fixtures.py`,
  `tests/hub/core/assess/next_action_rows.py`, `tests/hub/core/sources/jenkins_fakes.py`.

`tests/hub/catalogue_config.py` docstring: replace the names only —
`tests/hub/conftest.py` → `tests/hub/builders.py`, ``conftest.py`` → ``builders.py``.

A missed builder import that still names `tests.hub.conftest` keeps working at
runtime but fails mypy (strict → no implicit re-export); fix it to `tests.hub.builders`.

## DATA

No new data structures; moved objects keep their types. `builders.py` ≈ 240 lines,
`conftest.py` ≈ 490 lines after this step.

If the collect-only count differs from `count_before`, or any importer ends above 650
lines, write one line to `pr_info/.blocked.txt` and stop.

## Commit

`refactor(tests/hub): move hub test builders to tests/hub/builders.py`
