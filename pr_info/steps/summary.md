# Summary — #1775: split large test files in `tests/hub/core` (4 files)

Part of epic #1629. Pure move of whole top-level statements in four hub test
files, so that every file ends well below 650 lines. No source file changes.

Rules: `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`, the cross-cutting traps in #1629,
and the issue's own **Rules**, **Decisions** and **Constraints** sections.

## Architectural / design changes

No production code, no behaviour, no public API changes. Only the test layout changes:

| Original (lines) | After |
|---|---|
| `actions/test_sessions.py` (728) | delete-session-folder tests stay; open / show / open-run tests → `actions/test_sessions_open.py` |
| `test_publish.py` (722) | pre-assess, rows/scope/inline action, link index, first-seen, column filter stay; favourites → `test_publish_favourites.py`; globals/footer/staleness/hidden repo/launch repos → `test_publish_globals.py` |
| `test_history.py` (666) | pure-function tests stay; `load_history` tests and their fakes → `test_history_load.py` |
| `assess/test_next_action.py` (677) | constants + row helpers → new helper module `assess/next_action_rows.py` (not a test file); session tests stay; status/hold/bot/launch/turn tests → `assess/test_next_action_status.py`; `test_contributor_spec` → `assess/test_contributors.py` |

Design points:

- **Copies, not shared fixtures**, for the small helpers of the sessions,
  publish and history splits (precedent: `actions/test_sessions_reopen.py`). No
  conftest changes: `calls` patches `publish`, so it stays file-local.
- **One shared helper module** only for next_action. It keeps the
  `_`-prefixed names (`_row`, `_ctx`, `_part`, `_sessions`, …), because tests bind
  locals with the bare names. Pylint `W0212` is disabled, and so is `R`, which
  includes duplicate-code.
- **Autouse `_locks_free`** is copied into `test_sessions_open.py`. Without it, a
  test that leaves a lock held still passes.
- Each test file imports its `tests.hub.conftest` names directly from
  `tests.hub.conftest`, never via `next_action_rows`. This lets #1776 rewrite
  them later.

## Mechanism (same in every step)

Move by hand, not with `move_symbol`, because it would rewrite `_row(` calls into
module-qualified ones:

1. Cut contiguous line ranges out of the original file and paste them unchanged
   into the new file, in their original order.
2. Give each new file a one-line module docstring, then a verbatim copy of the
   original's import block, then the copied helpers, then the moved block.
3. Prune unused imports in both files with
   `run_ruff_fix(select=["F401"], target_directories=[<the step's folder>])`,
   then run `run_format_code`. Ruff only deletes imports, so the diff stays
   "moves + imports".
4. Verify with `--collect-only -q -n 0`: the per-file test counts of the split
   files must add up to the count recorded for the original in the step's
   precondition (measured on the current branch before cutting). Then
   `check_file_size(max_lines=650)` must not list any file of the step.

Line numbers below are from `main` at e6109646. Hub changes daily, so locate
blocks by the **named anchors** (first and last function of a range). The line
numbers are only a guide.

TDD note: this is a pure test move with nothing new to test. The per-file
collect-only count stands in for "tests first".

## Reference collect-only counts at e6109646 (181 total)

These are reference values only. The binding baseline is the count each step
records for its original file on the current branch before cutting. If tests
were added upstream, a mismatch with these figures is expected. Never change
the moved code to make the numbers match.

| Original | Before | After |
|---|---|---|
| `actions/test_sessions.py` | 48 | `test_sessions.py` 18 + `test_sessions_open.py` 30 |
| `test_publish.py` | 27 | `test_publish.py` 15 + `test_publish_favourites.py` 4 + `test_publish_globals.py` 8 |
| `test_history.py` | 51 | `test_history.py` 38 + `test_history_load.py` 13 |
| `assess/test_next_action.py` | 55 | `test_next_action.py` 24 + `test_next_action_status.py` 30 + `test_contributors.py` 1 |

## Files created / modified

All under `tests/hub/core/`.

Modified:
- `actions/test_sessions.py`
- `test_publish.py`
- `test_history.py`
- `assess/test_next_action.py`

Created:
- `actions/test_sessions_open.py`
- `test_publish_favourites.py`
- `test_publish_globals.py`
- `test_history_load.py`
- `assess/next_action_rows.py` (helper module, not collected)
- `assess/test_next_action_status.py`
- `assess/test_contributors.py`

Not touched: `vulture_whitelist.py` (entries match by name; its `test_publish.py`
comment stays true), any conftest, `.large-files-allowlist`, any `src/` file.

## Steps

1. `step_1.md`: split `actions/test_sessions.py`
2. `step_2.md`: split `test_publish.py`
3. `step_3.md`: split `test_history.py`
4. `step_4.md`: split `assess/test_next_action.py` (plus the full unit suite and a whole-PR review)

Each step is one commit. The steps are independent of each other.
