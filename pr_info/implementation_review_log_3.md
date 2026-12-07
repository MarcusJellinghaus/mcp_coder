# review-implementation review log 3

## Round 1 — 2026-12-07

**Findings**:

tests/hub/core/footer/test_sessions.py:122 — high — `test_segments_end_with_sessions` fails after the rebase. `footer/__init__.py` now lists `LAUNCH_BOT_SEGMENT` after `SESSIONS_SEGMENT`, and both have order 40 (`src/mcp_coder/hub/core/footer/sessions.py:57`), so the test's position check no longer holds. Give the segments distinct orders and assert by order or id.
tests/hub/core/actions/test_refresh_issue.py:184 — high — `test_refresh_errors_through_engine` fails for all 3 params (rate-limit-reset, rate-limit-unknown, runtime-error). The engine split moved the "Hub action … failed" warning to the `mcp_coder.hub.core.engine_actions` logger, but the test still captures and filters on `mcp_coder.hub.core.engine` (lines 184 and 194).
tests/hub/core/test_ui_registry.py:115 — high — `test_fake_toggle_and_menu_entry_are_listed` fails: it expects 5 toolbar toggles, but adding `launch_interactive` makes 6. `launch_interactive` and `launch_bot` also share order 40 (`src/mcp_coder/hub/core/ui_registry.py:58`).

**Decisions**:

tasks

- Fix tests/hub/core/footer/test_sessions.py:122 (`test_segments_end_with_sessions`): give `LAUNCH_BOT_SEGMENT` and `SESSIONS_SEGMENT` distinct order values in src/mcp_coder/hub/core/footer/ (sessions.py:57 and the launch-bot segment) so the ordering is deterministic. Then update the test to assert position by segment order or id instead of by list position.
- Fix tests/hub/core/actions/test_refresh_issue.py `test_refresh_errors_through_engine` (lines ~184 and ~194): capture and filter on the `mcp_coder.hub.core.engine_actions` logger, which now emits the 'Hub action … failed' warning. Confirm all 3 params (rate-limit-reset, rate-limit-unknown, runtime-error) pass.
- Fix tests/hub/core/test_ui_registry.py:115 `test_fake_toggle_and_menu_entry_are_listed`: expect 6 toolbar toggles now that `launch_interactive` exists. Also give `launch_interactive` and `launch_bot` distinct order values in src/mcp_coder/hub/core/ui_registry.py:58 so the toolbar order is deterministic.
- Run the fast unit test suite (pytest -n auto with the non-integration marker filter), pylint and mypy, and confirm everything passes.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

rebase-needed

**Escalate reason**: rebase
