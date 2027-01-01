# #2049 — hub: show what is wrong with config.toml

## Goal

The hub's status bar names the faulty line of `config.toml`, a click shows the full message, and
no message about `config.toml` shows the content of a line.

## Steps

| Step | Content |
|------|---------|
| [1](step_1.md) | Safe messages: parse errors, not UTF-8, wrong value types |
| [2](step_2.md) | Status bar text, click, window, docs |
| [3](step_3.md) | Readable tooltips on tinted status bar items |

Step 2 needs step 1. Step 3 is independent.

## Architecture / design changes

- **Fixed at the source.** `load_config()` builds the safe message, so CLI, logs, diagnostics and
  hub all get it. `format_toml_error()` gets `show_content` (default `True`, so messages about
  project files stay as they are).
- **Typed error.** `load_config()` raises only `UserConfigError(ValueError)` with `path` and `line`.
  Existing `except ValueError` callers keep working.
- **No chained original exception** (`from None`): the parser's own text quotes key and table
  names, so a logged traceback would leak them.
- **Snapshot type.** `HubSnapshot.config_error` changes from `str | None` to
  `ConfigProblem | None` (`file`, `line`, `message`). The hub never parses message text.
  `ConfigProblem` lives in `hub/core/repos.py` because `model.py` imports `repos.py`.
- **Per-item click action.** `FooterItem.action`, when set by the renderer, wins over
  `FooterSegment.action`. Only the config error uses it.
- **Action in core, window in UI.** The global action `config_error_dialog` returns the current
  `ConfigProblem`; its UI handler shows it. `hub/core` stays free of Qt.
- **Tooltip style.** The footer tint is limited to `_FooterLabel`, so tooltips are not tinted.

No new modules, dependencies or import contracts.

## Files

Source (all modified, under `src/mcp_coder/`):

| File | Step |
|------|------|
| `config/toml_utils.py` | 1 |
| `utils/user_config.py` | 1 |
| `hub/core/repos.py` | 2 |
| `hub/core/model.py` | 2 |
| `hub/core/engine.py`, `hub/core/engine_publish.py` | 2 (type hints) |
| `hub/core/publish.py` | 2 |
| `hub/core/launch_notices.py`, `hub/core/cycles/base.py` | 2 (type hints) |
| `hub/core/footer/basic.py`, `hub/core/footer/base.py` | 2 |
| `hub/core/actions/menu.py`, `hub/core/actions/__init__.py` | 2 |
| `hub/ui/desktop.py`, `hub/ui/extensions/__init__.py` | 2 |
| `hub/ui/footer.py` | 3 |

Docs (step 2): `docs/hub/data-model.md`, `docs/hub/data-inventory/snapshot-footer.md`.

Tests (modified):

- Step 1: `tests/config/test_toml_utils.py`, `tests/utils/test_user_config.py`,
  `tests/utils/test_user_config_schema.py`, `tests/utils/test_verify_config.py`
- Step 2: `tests/hub/builders.py`, `tests/hub/core/test_repos.py`,
  `tests/hub/core/test_publish.py`, `tests/hub/core/test_publish_globals.py`,
  `tests/hub/core/test_engine_registry.py`, `tests/hub/core/test_engine_cycle_runs.py`,
  `tests/hub/core/test_launch_notices.py`, `tests/hub/core/cycles/test_base.py`,
  `tests/hub/core/footer/test_basic.py`, `tests/hub/core/footer/test_rate_limit.py`,
  `tests/hub/core/actions/test_menu.py`, `tests/hub/ui/test_desktop.py`
- Step 3: `tests/hub/ui/test_footer.py`

## Out of scope

Empty issue list text at start, errors in a single repo's section, `secrets.toml` (#2031).
