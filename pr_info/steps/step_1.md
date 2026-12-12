# Step 1 — Move `bot_summary` out of `launch_bot.py`

## LLM prompt

Read `pr_info/steps/summary.md` (design, traps, baseline counts) and this file. Implement
only this step: a pure move of the summary names from
`src/mcp_coder/hub/core/cycles/launch_bot.py` into a new
`src/mcp_coder/hub/core/cycles/bot_summary.py`, and switch every importer. Move whole
top-level statements by hand and change nothing inside them. Follow
`.claude/knowledge_base/refactoring_principles.md`. One commit when the project's checks pass.

## Preconditions

- No open PR touches `src/mcp_coder/hub/core/cycles/` (search open PRs). If one does,
  write one line to `pr_info/.blocked.txt` and stop.
- Collect-only counts (`--collect-only -q -n 0`, no marker filter) of the selections in the
  summary's baseline table equal the "Before" column. If any differs, write one line to
  `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/hub/core/cycles/bot_summary.py`
- Modified src: `cycles/launch_bot.py`, `footer/launch_bot.py`, `launch_notices.py`, `log_handlers.py`
  (all under `src/mcp_coder/hub/core/`)
- Modified tests: `tests/hub/core/cycles/test_launch_bot.py`, `test_launch_bot_outcome.py`,
  `test_launch_bot_trigger.py`, `test_launch_bot_warning.py`, `tests/hub/core/footer/test_launch_bot.py`

## WHAT (moved unchanged, in this order)

```python
LOGGER_NAME = "mcp_coder.hub.bot"
BotKind = Literal["dispatched", "lock_held", "rate_limited", "no_repos", "failed"]
@dataclass(frozen=True)
class BotSummary: ...                       # docstring and fields unchanged
BOT_SUMMARY: PartKey[BotSummary] = PartKey("bot_summary")
def outcome_line(summary: BotSummary) -> tuple[int, str]: ...
```

## HOW

Tests first (they fail on import until the source moves):
- `test_launch_bot.py`: `BOT_SUMMARY`, `BotSummary` → `from mcp_coder.hub.core.cycles.bot_summary import BOT_SUMMARY, BotSummary`; the rest stays imported from `launch_bot`.
- `test_launch_bot_outcome.py`: `BOT_SUMMARY`, `BotSummary`, `outcome_line` → `bot_summary`.
- `test_launch_bot_trigger.py`, `test_launch_bot_warning.py`: `BOT_SUMMARY`, `BotSummary` → `bot_summary`.
- `tests/hub/core/footer/test_launch_bot.py`: split the line into `bot_summary` (`BOT_SUMMARY`, `BotSummary`) and `launch_bot` (`CYCLE_NAME`).

Source:
- `bot_summary.py`: module docstring (the bot run's outcome: the `BOT_SUMMARY` global fact,
  its log line and the bot logger name); `from __future__ import annotations`; imports
  `logging`, `dataclass`, `datetime`, `Literal`, `from ..model import PartKey`. No logger.
- `launch_bot.py`: delete the moved statements (the `LOGGER_NAME = ...` line goes; the
  `logger = logging.getLogger(LOGGER_NAME)` line stays). Add
  `from .bot_summary import BOT_SUMMARY, LOGGER_NAME, BotSummary, outcome_line`.
  Drop `dataclass` from the `dataclasses` import (`replace` stays). `Literal` stays (`WarningKind`).
- `footer/launch_bot.py`: `from ..cycles.bot_summary import BOT_SUMMARY, BotSummary` and
  `from ..cycles.launch_bot import CYCLE_NAME`.
- `launch_notices.py`: `from .cycles.bot_summary import LOGGER_NAME as BOT_LOGGER_NAME`.
- `log_handlers.py`: `from .cycles import bot_summary, launch_log`; `launch_bot.LOGGER_NAME` → `bot_summary.LOGGER_NAME` (allowed edit named in the issue).

Never import anything from `launch_bot` into `bot_summary` (import cycle).

## ALGORITHM

None — code moves unchanged.

## DATA

Unchanged: `BotSummary` fields, `BOT_SUMMARY` key `"bot_summary"`, `outcome_line` returns `(level, text)`.

## Done when

- Tests of the changed modules pass; the project's checks pass.
- Commit: `refactor(hub): move bot summary out of launch_bot (#1777)`.
