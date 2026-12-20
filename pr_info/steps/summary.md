# Summary — #1952: Each workflow stage runs the right test tier

Part of epic #1945 (test tiers). Review fixes and CI fixes run targeted tests (T0) instead
of the full suite; the manual `mcp-coder rebase` runs `test@unattended` (T2) instead of
`test@standard` (external tests included). `implement_final` stays unchanged (T1).

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| Reviewer prompt assembly (`_run_reviewer`) | `get_prompt` + `.replace("{…}")` only; toolkit slots never filled | After the `.replace` calls, slots are resolved and filled (`resolve_prompt_slots` + `fill_prompt`), as `ci.py` does. Filled **before** `ci_note` / `pr_note` are appended, so quoted PR text is never substituted. Reviewer sessions get no Bash grants (`bash_grants=None`) |
| Reviewer task-resume prompt (`tasks is not None`) | Edits, then report | Edits, then the checks the Fixes section asks for, then report |
| "Review Implementation Reviewer" prompt | No test instruction | Fixes text: only after applying a task list, never in a review-only turn, run `[check_instructions]` (own line), then the tests of the changed code, then the shared override sentence |
| "CI Fix Prompt" | `[check_instructions]` may ask for the full unit suite | Shared override sentence after the slot: re-run the failing checks named in the problem (tests, lint or other jobs) and the tests of the changed code; no full test suite |
| `DEFAULT_BINDINGS["rebase"]` | `("check@standard", "test@standard")` | `("check@standard", "test@unattended")` — same as `rebase_automated`; baseline and verification still read the one entry (#1630) |
| `_marker_filter_text` | `""` whenever `automated` is False | Keyed on the active entry's binding: `""` unless that binding requests `test@unattended`. Signature unchanged; the entry is derived from `automated` inside the function |

Shared override sentence (identical in both prompts, pinned by one test constant):

> Do not run the full test suite, even if the project's rules or the instructions above ask for it; CI re-runs everything after the push.

Known limit (decision 4, documented): command-toolkit repos get an empty `[check_instructions]`
in reviewer sessions (no Bash grants), so their review fixes run no checks.

Consequence (decision 5): no default binding requests `test@standard` any more; the npm example
in `toolkits.md` drops its `test.standard` line.

## Files modified

| File | Step | Change |
|---|---|---|
| `src/mcp_coder/workflows/review/reviewer.py` | 1 | Fill toolkit slots in the fresh-review prompt; task-resume prompt asks for the checks |
| `src/mcp_coder/prompts/prompts.md` | 1 | Reviewer Fixes text and CI Fix override sentence |
| `tests/workflows/review/test_reviewer.py` | 1 | Slot-filling test; resume-prompt checks clause |
| `tests/prompts/test_workflow_prompt_text.py` | 1 | Reviewer in `_SLOTTED_PROMPTS`; pin shared and CI Fix sentences |
| `docs/configuration/toolkits.md` | 1, 2 | Step 1: reviewer and command-toolkit CI-fix known-limit notes. Step 2: rebase rows, npm example, `test.unattended` paragraph |
| `src/mcp_coder/utils/toolkit_runner.py` | 2 | `DEFAULT_BINDINGS["rebase"]` → `test@unattended` |
| `src/mcp_coder/workflow_steps/rebase/prompt.py` | 2 | `_marker_filter_text` keyed on the entry's binding |
| `tests/cli/commands/verify/test_project_toolkit.py` | 2 | Expected rows for the new `rebase` binding |
| `tests/utils/test_toolkit_permissions.py` | 2 | Fake toolkit's test depth `standard` → `unattended` |
| `tests/utils/test_prompt_slots.py` | 2 | `TestRebaseScope`: rebase grants list `npm run test:ci`, not `npm test` |
| `tests/workflow_steps/rebase/test_command_toolkit_binding.py` | 2 | `_CONFIG` declares `test.unattended` |
| `tests/workflow_steps/rebase/test_prompt.py` | 2 | `TestMarkerFilterText`; `_COMMAND_CONFIG` declares `test.unattended`, expected granted test command `npm run test:ci` |
| `docs/cli-reference.md` | 2 | Both rebases test at `test@unattended` |
| `src/mcp_coder/workflow_steps/rebase/engine.py` | 2 | `run_llm_rebase` docstring: test filter follows the binding |
| `docs/architecture/toolkit-interface.md` | 2 | Test-filter line keyed on the binding, not automated-only |

No files or modules are created (besides these plan files).

## Steps

1. Review fixes and CI fixes run targeted tests — `step_1.md`
2. Manual rebase tests at `test@unattended` — `step_2.md`
