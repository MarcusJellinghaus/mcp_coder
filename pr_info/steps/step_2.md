# Step 2 — Move `bot_config` out of `launch_bot.py`; split `test_bot_config.py`

## LLM prompt

Read `pr_info/steps/summary.md` (design, traps, baseline counts) and this file. Step 1 is
done. Implement only this step: a pure move of the executor-config check from
`src/mcp_coder/hub/core/cycles/launch_bot.py` into a new
`src/mcp_coder/hub/core/cycles/bot_config.py`, move its 3 tests into a new
`tests/hub/core/cycles/test_bot_config.py`, and fix the patch targets. Move whole
top-level statements by hand and change nothing inside them. Follow
`.claude/knowledge_base/refactoring_principles.md`. One commit when the project's checks pass.

## WHERE

- New: `src/mcp_coder/hub/core/cycles/bot_config.py`, `tests/hub/core/cycles/test_bot_config.py`
- Modified src: `cycles/launch_bot.py`, `settings_ui.py` (under `src/mcp_coder/hub/core/`)
- Modified tests: `tests/hub/core/cycles/conftest.py`, `test_launch_bot.py`,
  `test_launch_bot_outcome.py`, `tests/hub/core/test_settings_ui.py`,
  `tests/hub/ui/test_launch_bot_ui.py`, `test_repo_dialog.py`, `test_repo_extras_ui.py`

## WHAT (moved unchanged, in this order)

```python
class BotConfigProblem(NamedTuple): no_job_path: bool; message: str
def bot_config_problem(repo: RepoName) -> BotConfigProblem | None: ...
def bot_config_error(repo: RepoName) -> str | None: ...
```

Tests moved unchanged into `test_bot_config.py` (5 collected):
`test_bot_config_error_returns_the_validation_message`, `_VALID_CONFIG`,
`test_bot_config_problem_splits_the_kinds`, `test_bot_config_problem_unreadable_section_is_a_repo_problem`.

## HOW

Tests first:
- `test_bot_config.py`: module docstring (tests for `bot_config`: the executor-config check
  of the bot); `from __future__ import annotations`; imports `Any`, `pytest`,
  `from mcp_coder.hub.core.cycles import bot_config`,
  `from mcp_coder.hub.core.cycles.bot_config import bot_config_error`,
  `from mcp_coder.hub.core.model import RepoName`. In the moved tests (allowed edits named in the issue):
  `monkeypatch.setattr(launch_bot, "load_repo_config", ...)` → `bot_config`;
  `launch_bot.bot_config_problem(...)` → `bot_config.bot_config_problem(...)`;
  `launch_bot.BotConfigProblem(...)` → `bot_config.BotConfigProblem(...)`.
  Uses the `config_errors` fixture of the cycles conftest.
- `test_launch_bot.py`: delete the `# --- bot_config_error ---` section (3 tests and
  `_VALID_CONFIG`) and the `bot_config_error` import.
- `tests/hub/core/cycles/conftest.py`: `from mcp_coder.hub.core.cycles import bot_config, launch_bot`;
  in `config_errors`, `load_repo_config` and `validate_repo_config` are patched on `bot_config`;
  `get_dispatch_delay_seconds` stays on `launch_bot`.
- `test_launch_bot_outcome.py`: import `BotConfigProblem` from `bot_config`. The
  `bad_problem` fixture keeps patching `launch_bot` (`bot_config_problem`, `get_dispatch_delay_seconds`).
- `tests/hub/core/test_settings_ui.py`: import `BotConfigProblem` from `bot_config`; the
  `settings_ui.bot_config_problem` patch is unchanged.
- `tests/hub/ui/test_repo_dialog.py`: import `BotConfigProblem` from `bot_config`; module import
  `launch_bot` → `bot_config` and its two `load_repo_config` / `validate_repo_config` patches follow.
- `tests/hub/ui/test_launch_bot_ui.py`, `test_repo_extras_ui.py`: module import `launch_bot` →
  `bot_config`; their `load_repo_config` / `validate_repo_config` patches follow.

Source:
- `bot_config.py`: module docstring (whether a repo's `[coordinator.repos.*]` executor config
  can be dispatched); `from __future__ import annotations`; imports `NamedTuple`,
  `from mcp_coder.utils.repo_config import load_repo_config, validate_repo_config`,
  `from ..model import RepoName`. No logger.
- `launch_bot.py`: delete the three statements; drop `NamedTuple` from the `typing` import and
  the `mcp_coder.utils.repo_config` import; add `from .bot_config import bot_config_problem`
  (name-bound: `test_launch_bot_outcome.py` patches it on `launch_bot`).
- `settings_ui.py`: `from .cycles.bot_config import bot_config_problem` (name-bound: tests patch
  `settings_ui.bot_config_problem`).

Run the `hub_ui_integration` tests of the three `tests/hub/ui/` files: their patches are not
covered by the unit run.

## ALGORITHM

None — code moves unchanged.

## DATA

Unchanged: `BotConfigProblem(no_job_path: bool, message: str)`; `bot_config_problem` returns
it or None; `bot_config_error` returns the message or None.

## Done when

- Collect-only: `test_bot_config.py` 5; `test_launch_bot.py` 34; the other edited test files
  keep their baseline counts.
- Tests of the changed modules pass, including `hub_ui_integration` of the three `ui/` files;
  the project's checks pass.
- Commit: `refactor(hub): move bot config check out of launch_bot (#1777)`.
