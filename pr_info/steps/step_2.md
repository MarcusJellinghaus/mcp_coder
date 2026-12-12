# Step 2 — Split `tests/hub/core/test_engine_cycles.py`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`), plus
> `.claude/knowledge_base/refactoring_principles.md`. Implement step 2 only: move whole
> test functions, classes and constants out of `tests/hub/core/test_engine_cycles.py` into
> two new test files and `tests/hub/core/cycles/test_base.py`. Do not change any moved
> statement. Check the collected test count before and after. Run the project's checks
> and the file-size check, then make exactly one commit.

## Precondition

1. Re-read `test_engine_cycles.py`. If the tests named below are missing or renamed, write
   one line to `pr_info/.blocked.txt` and stop.
2. Before moving anything, run a collect-only on `tests/hub/core/test_engine_cycles.py`
   and note the count (expected 32). If it isn't 32, write one line to `pr_info/.blocked.txt`
   and stop.

## TDD note

This step only moves tests. The safety net is the collected count plus a green run. No
source changes.

## WHERE

- modify `tests/hub/core/test_engine_cycles.py` (~300 lines left)
- create `tests/hub/core/test_engine_cycle_runs.py` (~250)
- create `tests/hub/core/test_engine_cycle_triggers.py` (~230)
- modify `tests/hub/core/cycles/test_base.py` (+1 test)

Neither the source nor the destination files have an autouse fixture or a `pytestmark`, so
there is nothing to copy.

## WHAT

### `test_engine_cycles.py` — keeps

- Constants `MINUTE`, `HOUR`, `SECOND`, `LAUNCH_ON`; helpers `_ran`, `_engine`, `_runner_ctx`.
- `_GapCycle`, `_make_runner`, `_start`, `_WakeCycle`.
- The 12 direct `CycleRunner` tests, from `test_runner_skips_when_make_ctx_returns_none`
  through `test_runner_stop_all_sets_the_stop_event_and_joins` (current lines 184–414).
- The module docstring is unchanged.
- Remove only the imports that are now unused (ruff F401 decides). Expected:
  `dataclasses`, `logging`, `time`, `pytest`, `TriggeredCycle`, `repo_full_names`, `Filters`,
  `Fact`, `PartKey`, `RepoRegistry`, `SourceResult`, `ItemState`, `CPU`, `CPU_SOURCE`,
  `PART_CELL`, `FakeSource`, `issue_facts`, `make_repo_ref`, `part_cell`.
- **Keep** `_ran`, `_engine` and `LAUNCH_ON` even where this file stops using them: the new
  files import them. No cleanup may delete them.

### `test_engine_cycle_runs.py` — new

```python
"""<docstring: tests for the cycle runs HubEngine schedules, merges and publishes>"""

from __future__ import annotations
# imports needed by the moved code
from tests.hub.core.test_engine_cycles import MINUTE, _engine, _ran

K1 = ("owner/repo", 1)                 # moved
K2 = ("owner/repo", 2)                 # moved
G1: PartKey[int] = PartKey("g1")       # moved
G2: PartKey[int] = PartKey("g2")       # moved
```

Moved tests, in their original order:
- lines 96–181: `test_cycle_runs_once_per_interval_with_its_repo_set`,
  `test_empty_repo_set_skips_the_run`, `test_start_migrates_settings_before_the_first_cycle`,
  `_BrokenThenFixedRegistry`, `test_migration_waits_for_a_readable_config_before_any_cycle`
  (parametrised ×2, keep its decorator);
- lines 417–519: `test_second_run_replaces_facts_and_global_facts`,
  `test_raising_cycle_sets_last_error_and_keeps_its_facts`,
  `test_raising_cycle_logs_the_failure_on_its_own_logger`,
  `test_raising_cycle_without_log_name_logs_on_the_engine_logger` (its
  `"mcp_coder.hub.core.engine"` strings stay: `_finish_cycle` is still in `engine.py`),
  `test_cycle_refresh_request_polls_the_source`,
  `test_launch_toggle_off_stops_the_run_and_on_starts_fresh`.

That is 11 collected tests.

### `test_engine_cycle_triggers.py` — new

```python
"""<docstring: tests for run requests of triggered cycles on a signature change>"""

from __future__ import annotations
# imports needed by the moved code
from tests.hub.core.test_engine_cycles import HOUR, SECOND, _engine, _ran

OTHER_OFF: dict[str, Any] = {...}      # moved unchanged
```

Moved, in their original order (from the `# --- run requests on change` section): `FakeTriggeredCycle`,
`_flush`, `_cycle_state`, `_start_triggered`, and 8 tests:
`test_fake_triggered_cycle_is_a_triggered_cycle`, `test_signature_gets_the_cycle_repos`,
`test_first_and_unchanged_signatures_request_nothing`, `test_changed_signature_requests_a_run`,
`test_footer_only_publish_does_not_compute_signatures`,
`test_settings_change_of_the_cycle_repos_requests_a_run`, `test_filter_change_requests_nothing`,
`test_raising_signature_is_logged_and_the_snapshot_published`.
The section comment moves along or is dropped.

### `cycles/test_base.py`

- Append `test_repo_full_names_maps_config_names_casefolded` at the end of the file, unchanged.
- Add `repo_full_names` to the existing `mcp_coder.hub.core.cycles.base` import, and add
  `from mcp_coder.hub.core.model import RepoName`. `dataclasses`, `RepoRegistry` and
  `make_repo_ref` are already imported there.
- The module docstring is unchanged (decided in the issue).

## HOW

- Import the shared helpers with `from tests.hub.core.test_engine_cycles import ...`.
  `tests/hub/core/__init__.py` exists. Import helpers and constants only, never `test_*`
  names, so pytest collects nothing twice.
- Helpers used by one file only (`K1`/`K2`/`G1`/`G2`, `_BrokenThenFixedRegistry`, `OTHER_OFF`,
  `FakeTriggeredCycle`, `_flush`, `_cycle_state`, `_start_triggered`) move with that file.
- Use absolute imports in the new files, like the source file.

## ALGORITHM

```
count_before = collect-only(test_engine_cycles.py)          # 32
cut engine-run tests + K1/K2/G1/G2 + _BrokenThenFixedRegistry -> test_engine_cycle_runs.py
cut triggered section + OTHER_OFF                             -> test_engine_cycle_triggers.py
cut test_repo_full_names_*                                    -> cycles/test_base.py (end)
fix imports; assert sum(collect-only of the 3 files) + 1 == count_before
```

## DATA

The test count must add up: 12 (`test_engine_cycles.py`) + 11 (`test_engine_cycle_runs.py`)
+ 8 (`test_engine_cycle_triggers.py`) + 1 (added to `cycles/test_base.py`) = 32.

## Done when

- The collect-only counts add up to the count before (32).
- The project's checks pass, including the full unit suite and the `hub_ui_integration` tests
  (both required by the issue).
- `check_file_size(max_lines=650)` passes for every file named in the summary.
- There is exactly one commit, e.g. `test(hub): split test_engine_cycles into runs and triggers files (#1779)`.
