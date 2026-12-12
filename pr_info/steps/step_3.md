# Step 3 — Move `launch_bot_records` out of `launch_bot.py`; split `test_launch_bot_records.py`

## LLM prompt

Read `pr_info/steps/summary.md` (design, traps, baseline counts) and this file. Steps 1 and
2 are done. Implement only this step: a pure move of the dispatch-record handling from
`src/mcp_coder/hub/core/cycles/launch_bot.py` into a new
`src/mcp_coder/hub/core/cycles/launch_bot_records.py`, move its 11 tests into a new
`tests/hub/core/cycles/test_launch_bot_records.py`, move the test helpers `_summary` and
`_failed` to the cycles conftest, then run the issue's acceptance checks. Move whole
top-level statements by hand and change nothing inside them. Follow
`.claude/knowledge_base/refactoring_principles.md`. One commit when all checks pass.

## WHERE

- New: `src/mcp_coder/hub/core/cycles/launch_bot_records.py`,
  `tests/hub/core/cycles/test_launch_bot_records.py`
- Modified: `src/mcp_coder/hub/core/cycles/launch_bot.py`, `tests/hub/core/cycles/conftest.py`,
  `tests/hub/core/cycles/test_launch_bot.py`, `vulture_whitelist.py`

## WHAT (moved unchanged, in this order)

Source:
```python
LabelPair = tuple[str, str]  # (old label, new label)
Promotion = tuple[str, str, str | None]  # (current, promotes_to, when blocked)
def _label_pair(record: DispatchRecord, issue: IssueData, promotions: list[Promotion]) -> LabelPair | None: ...
def _swap(issue: IssueData, old: str, new: str) -> IssueData: ...
def _log_record(record: DispatchRecord, pair: LabelPair | None) -> None: ...
def _fetched_at(record: DispatchRecord, ctx: CycleContext) -> datetime | None: ...
def _apply_records(records: list[DispatchRecord], ctx: CycleContext) -> dict[IssueKey, Fact[IssueData]]: ...
```
`LabelPair` / `Promotion` sit right after `ClientFactory`; pick out only those two lines.

Test helpers to `tests/hub/core/cycles/conftest.py` (plain functions, appended after `bot_messages`):
```python
def _summary(result: CycleResult) -> Any: ...
def _failed(detail: str) -> BotSummary: ...
```

Tests to `test_launch_bot_records.py` (13 collected), with everything from the
`# --- records: log lines and replacement issues ---` section of `test_launch_bot.py`:
constants `EARLIER`, `LATER`, `S01B`, `S02`, `S03`, `S04`, `LABELS_PATH`, `LABELS_CONFIG`;
`LabelsConfig`; fixture `labels_config`; helpers `_key`, `_issue`, `_dispatched`, `_parked`,
`_issue_ctx`, `_run`, `_labels`; the 11 tests from
`test_started_replaces_the_label_without_touching_the_snapshot` to
`test_replacement_merges_and_the_next_poll_wins`.

## HOW

Tests first:
- `conftest.py`: add the two helpers; imports
  `from mcp_coder.hub.core.cycles.bot_summary import BOT_SUMMARY, BotSummary` and
  `from mcp_coder.hub.core.results import CycleResult`. No autouse, no new fixture.
- `test_launch_bot_records.py`: module docstring (tests for the `launch_bot` cycle's dispatch
  records: log lines and replacement issues); `from __future__ import annotations`; imports of
  what the moved code uses, including both modules
  `from mcp_coder.hub.core.cycles import launch_bot, launch_bot_records`,
  `CYCLE_NAME`, `LaunchBotCycle` from `launch_bot`, `BotSummary` from `bot_summary`, and
  `from tests.hub.core.cycles.conftest import FakeClientFactory, FakeDispatch, _failed, _summary, bot_messages as _messages`.
- `labels_config` fixture — patch both modules (trap in the summary): keep the two existing
  `setattr` lines on `launch_bot` and add the same two on `launch_bot_records`:
  ```python
  monkeypatch.setattr(launch_bot_records, "get_labels_config_path", lambda: LABELS_PATH)
  monkeypatch.setattr(launch_bot_records, "load_labels_config", labels.load)
  ```
- `test_broken_labels_config_keeps_the_failed_summary_and_replacements` keeps
  `monkeypatch.setattr(launch_bot, "load_labels_config", broken)` unchanged: it targets the
  waiting rule in `_track_pickup`.
- `test_launch_bot.py`: delete the records section and the `_summary` / `_failed` definitions;
  import `_failed`, `_summary` from `tests.hub.core.cycles.conftest`; remove imports left unused;
  replace the module docstring with
  `"""Tests for the ``launch_bot`` cycle: dispatch call, repo filter, errors, summary, engine and registration."""`
  (allowed edit named in the issue).
- `vulture_whitelist.py`: in the comment above `_.fixture_config_errors, _.fixture_bot_log, _.fixture_labels_config`,
  replace `core/cycles/test_launch_bot.py` with `core/cycles/test_launch_bot_records.py`.

Source:
- `launch_bot_records.py`: module docstring (dispatch records of the `launch_bot` cycle: one
  log line each on `mcp_coder.hub.bot`, and replacement issues mirroring the coordinator's
  cache patch); `from __future__ import annotations`; imports `copy`, `logging`, `datetime`,
  `get_labels_config_path`, `get_promotions`, `load_labels_config`, `WORKFLOW_MAPPING`,
  `IssueData`, `DispatchResult`, `DispatchRecord`, `from ..model import Fact, IssueKey`,
  `from .base import CycleContext`, `from .bot_summary import LOGGER_NAME`; then
  `logger = logging.getLogger(LOGGER_NAME)` (not `__name__`; see summary).
- `launch_bot.py`: delete the moved statements; add `from .launch_bot_records import _apply_records`;
  drop the imports left unused (`copy`, `get_promotions`, `DispatchResult`).
  `get_labels_config_path`, `load_labels_config`, `get_ignore_label_names`, `DispatchRecord`,
  `Fact` stay (used by `_track_pickup` / `_dispatch_once`).

## ALGORITHM

None — code moves unchanged.

## DATA

Unchanged: `_apply_records` returns `dict[IssueKey, Fact[IssueData]]`; `LabelPair` is
`(old, new)`; `Promotion` is `(current, promotes_to, when_blocked)`.

## Acceptance checks (required by the issue; run them here, after the code is done)

1. `check_file_size(max_lines=650)`: none of the files in the summary's file list is reported.
2. Collect-only (`--collect-only -q -n 0`, no marker filter): every selection matches the
   "After" column of the summary's baseline table (`test_launch_bot.py` 21,
   `test_bot_config.py` 5, `test_launch_bot_records.py` 13, `tests/hub/core/cycles` 216,
   `tests/hub/ui` 461, other files unchanged).
3. The `hub_ui_integration` tests in `tests/hub/ui` pass, besides the unit suite.
4. Compact diff against the base branch: only moved code, imports, patch targets and the
   allowed edits listed in the summary.
5. The project's checks pass, including those the issue names (mypy, ruff, pytest, pylint,
   vulture, lint-imports, tach).

## Done when

- All acceptance checks above pass.
- Commit: `refactor(hub): move dispatch records out of launch_bot (#1777)`.
