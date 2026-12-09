# Summary — #1683: split `src/mcp_coder/workflows/create_plan/core.py` (745 lines)

Part of epic #1629 (split every file over 650 lines). This is a **pure move**: no logic changes.
Rules: `.claude/knowledge_base/refactoring_principles.md` and `docs/processes-prompts/refactoring-guide.md`.

## Goal

`create_plan/core.py` (745 lines) mixes two concerns: the workflow orchestrator and the LLM prompt
chain. Split it along that seam so that every resulting file is well below 650 lines. The tests are
reorganised to mirror the new source layout.

## Architectural / design changes

The `create_plan` package changes from 2 modules to 4. Its behaviour stays the same.

| Module | Concern | Contents | ~Lines |
|---|---|---|---|
| `create_plan/constants.py` (new) | Constants shared by `core` and `prompts` | `FAILURE_LABELS`, `PLAN_CREATION_LABEL` (with their comments) | ~20 |
| `create_plan/prompts.py` (new) | The LLM prompt chain and the classification of its failures | `PROMPT_3_TIMEOUT`, `_load_prompt_or_exit`, `format_initial_prompt`, `_prompt_failure`, `run_planning_prompts`, own `logger` | ~350 |
| `create_plan/core.py` (shrinks) | The orchestrator | `logger`, `_handle_workflow_failure`, `run_create_plan_workflow`, the `log_phase` import and both `with log_phase(...)` blocks | ~400 |
| `create_plan/prerequisites.py` | unchanged | — | — |

Import direction, which has no cycle:

```
core ──► prompts ──► constants
  └──────────────────►┘
core ──► prerequisites
```

- The constants live in their own module because `core` and `prompts` both use them. If they stayed
  in `core`, `prompts` would have to import them from `core` while `core` imports `prompts`: an import
  cycle. `implement/constants.py` already holds `IMPLEMENT_LABEL` the same way.
- `prompts.py` defines its own `logger = logging.getLogger(__name__)`. The prompt log lines therefore
  come from the logger `mcp_coder.workflows.create_plan.prompts`. Nothing keys on the old logger name.
- `core.py` still imports `run_planning_prompts` by name. Tests that patch `core.run_planning_prompts`
  therefore keep working unchanged.
- The package's public API (`create_plan/__init__.py` `__all__`) stays the same. Only the source of
  three imports moves from `.core` to `.prompts`.
- `.importlinter` / `tach.toml`: no changes. `mcp_coder.workflows` is one layer, and no contract names a
  `create_plan` submodule.

## Test layout changes

| Test file | Change |
|---|---|
| `test_prompt_execution.py` → `test_prompts.py` | Renamed to match `prompts.py`. Keeps `TestLoadPromptOrExit`, `TestFormatInitialPrompt`, `_make_issue_data`, `TestRunPlanningPrompts` (22 tests). Its patch-target constant `_CORE` is renamed to `_PROMPTS_MODULE` and points at `...create_plan.prompts`. |
| `test_prerequisites.py` | Receives `TestValidateOutputFiles` (5 tests), which tests `prerequisites.validate_output_files` and was misplaced. |
| `test_plan_prompt_slots.py` | `_CORE` → `_PROMPTS_MODULE` (all four targets move). Imports `_make_issue_data` from `test_prompts`. |
| `test_output_lines.py` | Adds `_PROMPTS_MODULE` next to `_CORE`. Its `get_prompt`, `store_session` and `prompt_llm` targets use it. |
| `test_prompt_failure_auth.py` | Imports `_prompt_failure` from `create_plan.prompts` (`move_symbol` rewrites this import). |
| `tests/workflows/review/test_prototype_session_interleave.py` | Text only: `core.py` → `prompts.py` where it names the create_plan resume sites (4 places). |

Unchanged: `test_main.py`, `test_failure_handling.py`, `test_guard_net.py`, `test_formatting.py`,
`test_success_label_gate.py`, `test_phase_lines.py`, `test_argument_parsing.py`,
`test_branch_management.py`, `test_prerequisites_trust.py`. They only patch names that stay in `core`.

## Files created / modified

Created:
- `src/mcp_coder/workflows/create_plan/constants.py`
- `src/mcp_coder/workflows/create_plan/prompts.py`
- `tests/workflows/create_plan/test_prompts.py` (rename of `test_prompt_execution.py`)

Modified:
- `src/mcp_coder/workflows/create_plan/core.py`
- `src/mcp_coder/workflows/create_plan/__init__.py`
- `tests/workflows/create_plan/test_prerequisites.py`
- `tests/workflows/create_plan/test_plan_prompt_slots.py`
- `tests/workflows/create_plan/test_output_lines.py`
- `tests/workflows/create_plan/test_prompt_failure_auth.py`
- `tests/workflows/review/test_prototype_session_interleave.py`

Deleted:
- `tests/workflows/create_plan/test_prompt_execution.py` (renamed)

Not touched: `.importlinter`, `tach.toml`, `.large-files-allowlist`, `vulture_whitelist.py`, docs.
`docs/hub/data-inventory/issue.md` keeps its stale `core.py` line reference, which is out of scope.
`docs/tests/performance_data/performance_stats_*.txt` is a historical snapshot and is left alone.

## Allowed edits beyond moved code

- Import statements. A new module gets its own `logger` and a one-line module docstring.
- `core.py` module docstring: drop "LLM prompt execution".
- Patch-target constants: `_CORE` → `_PROMPTS_MODULE` as described above.
- Renaming the test module `test_prompt_execution.py` → `test_prompts.py`.
- The `core.py` → `prompts.py` text edits in `test_prototype_session_interleave.py`.

Anything else is a code change and does not belong in this PR.

## TDD note

This is a pure move: no new behaviour, so no new tests. The existing tests are the safety net. In each
step, the test edits (patch targets, test moves) land together with the source move. Each step's checks
must pass before its commit.

## Steps

1. `step_1.md` — split the source: `constants.py` + `prompts.py`. Update the package imports and the
   patch targets that must follow the moved code.
2. `step_2.md` — make the tests mirror the source: rename `test_prompt_execution.py` →
   `test_prompts.py` and move `TestValidateOutputFiles` to `test_prerequisites.py`. Run the final
   verification.

## Acceptance criteria (from the issue)

- `check_file_size(max_lines=650)` passes for `core.py`, `prompts.py`, `constants.py`,
  `test_prompts.py`, `test_prerequisites.py`.
- The compact diff shows only moves, imports and allowed edits.
- No test lost: `test_prompts.py` (22) + the moved `TestValidateOutputFiles` (5) = 27, the original
  `test_prompt_execution.py` count. Markers are kept; the original file has none.
- No silent mock: no patch target in `tests/workflows/create_plan/` still names `create_plan.core` for
  `get_prompt`, `prompt_llm`, `store_session` or `resolve_prompt_slots`.
- mypy, ruff, pytest (unit), pylint, vulture, lint-imports and tach pass.
