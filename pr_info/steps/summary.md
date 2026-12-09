# Summary — #1688: split the tests of `src/mcp_coder/workflows/review/core.py`

Part of epic #1629 (split all files over 650 lines). Test-only pure move.

## Goal

Every test file of `review/core.py` is well below 650 lines. Today:
`tests/workflows/review/test_core.py` has 694 lines, `tests/workflows/review/test_core_after_steps.py` has 667.

`src/mcp_coder/workflows/review/core.py` (737 lines) stays **unchanged**: it is one function,
`run_review_workflow`, around a nested `body()` closure that updates shared variables, so any
split would change code. It is under the 750 CI limit and needs no allowlist entry.

## Rules

- Pure move: `.claude/knowledge_base/refactoring_principles.md` and
  `docs/processes-prompts/refactoring-guide.md`.
- Allowed edits: moved code, import statements (add / remove / repoint), module docstrings of
  new files, moving or deleting section-header comments with their block.
- One extra allowed edit (named by the issue): the new non-test helper module
  `tests/workflows/review/plan_lane_helpers.py`.
- Existing module docstrings stay unchanged (none of them names a moved test or file).
- No test module imports from another test module (`test_*.py`). Plan-lane helpers come from
  `plan_lane_helpers`, implementation-lane helpers from `conftest`.
- Test functions move with `mcp__mcp-tools-py__move_symbol`. Module-level constants, helpers and
  section-header comments move by hand, as whole statements, unchanged.

## Architectural / design changes

No production code changes. No change to `.importlinter`, `tach.toml`, docs, the vulture
whitelist or any patch target.

Test layout only:

- **Plan-lane helpers get their own module.** `test_core.py` defined its own payloads and
  helpers (`_resp`, `_reviewer`, `_run` with `REVIEW_PLAN`, ...). They move into
  `plan_lane_helpers.py` so several plan-lane test files can share them. They cannot go into
  `conftest.py`: conftest already defines `_resp`, `_reviewer` and `_run` with different
  signatures / config (`REVIEW_IMPLEMENTATION`).
- **The `_run` name collision decides placement.** A file uses either plan-lane helpers
  (`plan_lane_helpers`) or implementation-lane helpers (`conftest`), never both. So the
  plan-lane `test_plan_lane_skips_pr_feedback` stays in `test_core.py`, and the
  implementation-lane `test_pending_ci_note_exempts_round_from_severity_floor` stays in
  `test_core_after_steps.py`.
- **Test files by concern**, as prefixed siblings of `test_core.py` (the source is a single
  module):
  - `test_core.py` — plan-lane core loop (verdicts, sessions, repairs, rounds cap, labels)
  - `test_core_failures.py` — plan-lane failure mapping, empty-report retry, crash guard
  - `test_core_severity_floor.py` — plan-lane severity-floor backstop
  - `test_core_pr_feedback.py` — implementation-lane PR-feedback threading and warnings
  - `test_core_after_steps.py` — implementation-lane after-steps (rebase, CI, round-log flush)
- **Misplaced test moved:** `test_rebase_slot_has_no_stale_follow_up_markers` inspects
  `steps._after_steps`, not `core`, so it moves to `test_steps.py`.
- The `env` fixture and the autouse `_branch_head` fixture in `conftest.py` stay as they are;
  pytest applies them to the new files through conftest discovery.

## Files

### Created

| File | Content | ~Lines |
|------|---------|--------|
| `tests/workflows/review/plan_lane_helpers.py` | `_DISMISS`, `_TASKS`, `_ESCALATE`, `_GARBAGE`, `_REPORT`, `_REPORT_LOW`, `_REPORT_NO_SEVERITY`, `_resp`, `_reviewer`, `_run`, `_label_transition` (from `test_core.py`) | 60 |
| `tests/workflows/review/test_core_failures.py` | 10 tests from `test_core.py` | 225 |
| `tests/workflows/review/test_core_severity_floor.py` | 4 tests from `test_core.py` | 110 |
| `tests/workflows/review/test_core_pr_feedback.py` | 8 tests + `_undeterminable_warnings` from `test_core_after_steps.py` | 185 |

### Modified

| File | Change | ~Lines |
|------|--------|--------|
| `tests/workflows/review/test_core.py` | tests and helpers moved out; imports helpers from `plan_lane_helpers` | 350 |
| `tests/workflows/review/test_core_after_steps.py` | PR-feedback block and one test moved out; unused imports removed | 500 |
| `tests/workflows/review/test_steps.py` | receives `test_rebase_slot_has_no_stale_follow_up_markers`; `import inspect` added | +10 |

### Unchanged (must stay so)

- `src/mcp_coder/workflows/review/core.py`
- `tests/workflows/review/conftest.py`

## Steps

1. `step_1.md` — split `test_core.py` (helper module + `test_core_failures.py` +
   `test_core_severity_floor.py`).
2. `step_2.md` — split `test_core_after_steps.py` (`test_core_pr_feedback.py` + one test to
   `test_steps.py`), then final verification.

TDD does not apply: nothing new is tested. The safety net for each step is the
collected-item count before vs after, plus the unchanged tests passing.

## PR description notes

Include this exception note in the PR:

> `src/mcp_coder/workflows/review/core.py` stays unchanged at 737 lines — 13 under the 750 CI
> limit, so it needs no `.large-files-allowlist` entry. It is one function,
> `run_review_workflow`, built around a nested `body()` closure that updates shared variables;
> any split would change code, not move it. It needs a separate refactor issue before it grows
> further.
