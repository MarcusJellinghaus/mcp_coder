# Step 1 — Default `prs.unlinked` = `all`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement this step only, test first: update the tests, then the two source lines. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS["prs"]`
- `src/mcp_coder/hub/core/sources/pr_health.py` — `unlinked_mode`
- Tests: `tests/hub/core/sources/test_pr_health_settings.py`, `tests/hub/ui/test_pr_rows_ui.py`

## WHAT

- `DEFAULTS["prs"] = {"unlinked": "all"}` (was `"mine"`).
- `unlinked_mode(settings: Settings) -> UnlinkedMode`: unchanged signature; the fallback for a value outside `UNLINKED_MODES` returns `"all"`. Update its docstring (`reads as "all"`).

## Tests (write first)

- `test_pr_health_settings.py`:
  - `test_default_is_mine` → `test_default_is_all` (no saved value → `"all"`).
  - `test_invalid_value_reads_as_mine` → `test_invalid_value_reads_as_all`.
  - A saved `"mine"` still reads as `"mine"` (add if not covered).
- `test_pr_rows_ui.py`:
  - `test_unlinked_submenu_defaults_to_mine` → `..._defaults_to_all` (the "All" item starts checked).
  - `test_unlinked_submenu_saves_choice`: trigger "None" (or "Mine") instead of "All", which is now a no-op.
- Run the tests of `tests/hub/core/sources/` and `tests/hub/core/test_pr_rows.py`, `tests/hub/core/test_publish_pr_rows.py`: any test that relied on the old default without saving `prs.unlinked` must set `prs.unlinked = "mine"` explicitly.

## DATA

No new structures. A value already saved in `hub.json` is kept (defaults are never written).
