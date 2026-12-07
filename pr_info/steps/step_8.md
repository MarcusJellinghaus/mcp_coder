# Step 8 — `hub_ui_integration` test: Launch bot toggle and repo entry

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` only.
> Test only (no production change expected). Run the `hub_ui_integration` marker run
> for the new file, pylint and mypy; format; one commit.

## Precondition

PySide6 and pytest-qt must be installed. If the new test is skipped because Qt is
missing, write one line to `pr_info/.blocked.txt` and stop. If the test exposes a
production bug, fix it in this step only when the fix is in `hub/ui` or
`hub/core/settings_ui.py` / `ui_registry.py`; otherwise write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- new `tests/hub/ui/test_launch_bot_ui.py` (`pytestmark = pytest.mark.hub_ui_integration`,
  `pytest.importorskip("pytestqt")`, `pytest.importorskip("PySide6.QtWidgets")`)

## WHAT

Uses the H1b fixtures: `make_hub_window` (`tests/hub/ui/conftest.py`), `FakeEngine`,
`FakeActionRunner`, `make_snapshot` (`tests/hub/conftest.py`), and the
Settings → Repos… path as `tests/hub/ui/test_repo_dialog.py` does.

Patch `launch_bot.load_repo_config` / `validate_repo_config` so repo `a` is valid
and repo `b` raises `ValueError("executor_job_path missing")`.

## Tests

1. Global toggle: `window.toggle_actions["launch_bot"]` exists, unchecked by
   default, tooltip `LAUNCH_BOT_TOOLTIP`; checking it writes `launch.bot = True`
   to the engine's `hub.json`; with `HubOptions(no_launch=True)` it is disabled and
   `hub.json` keeps its value.
2. Repo dialog: `dialog.widgets[(A, "bot")]` enabled, tooltip
   `LAUNCH_BOT_TOOLTIP`, checking it writes `repos.a.bot = True`;
   `dialog.widgets[(B, "bot")]` disabled, tooltip `"executor_job_path missing"`;
   with `no_launch=True` both disabled.

## DATA

Scripted snapshot from `make_snapshot()`; `ReposPayload(repos=(A, B), no_launch=..., snapshot=...)`.
