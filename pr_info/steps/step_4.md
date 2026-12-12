# Step 4 — split `tests/icoder/ui/test_output_log.py`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`) exactly. Pure move; only imports, module
docstrings and the copied `pytestmark` line are added. Leave
`tests/icoder/ui/test_output_log_clicks.py` untouched. Produce one commit.

## Precondition
Run `--collect-only -q -n 0 tests/icoder/ui/test_output_log.py`. If the count
is not 33, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- New: `tests/icoder/ui/_output_log_helpers.py`
- New: `tests/icoder/ui/test_output_log_tiers.py`
- Modified: `tests/icoder/ui/test_output_log.py`

## WHAT
- `_output_log_helpers.py`: one-line module docstring, `from __future__ import annotations`,
  imports (`datetime`, `App`, `ComposeResult`, `ContentUnit`, `OutputLog`),
  and moved unchanged:
  - `_make_tool_unit(unit_id: str, *, tool_name: str = "read_file", output_lines: tuple[str, ...] = (), total_lines: int = 0) -> ContentUnit`
  - `_make_turn_unit(unit_id: str) -> ContentUnit`
  - `class _RegistryApp(App[None])`
- `test_output_log_tiers.py`:
  - one-line module docstring (per-unit tier toggle and rebuild);
  - original import block + helper imports;
  - `pytestmark = pytest.mark.textual_integration` (copied);
  - from `_make_user_input_unit` to the end of the file: the helper plus 11
    tests (`test_effective_tier_defaults_to_compressed` …
    `test_rebuild_with_pending_tool_renders_start_only`).
- Original keeps its docstring, `pytestmark`, and 22 tests (write/mirror, unit
  registry and ranges), importing the three helpers.

## HOW
- Both test files: `from tests.icoder.ui._output_log_helpers import _RegistryApp, _make_tool_unit, _make_turn_unit`
  (keep only the names each file uses).
- Remove unused imports (ruff `F401` fix) — e.g. the module-level `App` in the
  original, whose tests re-import it locally — then format.

## ALGORITHM
```
create helper module with 3 helpers
create tiers file: docstring, imports, pytestmark, tier section
delete helpers + tier section from original; import helpers
drop unused imports; format; verify
```

## DATA
Test counts: original 22 + tiers 11 = 33.

## Verification
- `--collect-only -q -n 0` on both files: 22 + 11.
- Both test files carry `pytestmark = pytest.mark.textual_integration`.
- `markers=["textual_integration"]` on both files passes (no CI job runs it).
- `check_file_size(max_lines=650)` does not list either file.
- Project checks per CLAUDE.md.
