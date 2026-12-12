# Summary — #1773: split large test files in `tests/workflows/review` and `tests/workflows/vscodeclaude`

Part of epic #1629 (split every file over 650 lines). Tests only — no source change.

| Original file | Lines | Tests |
|---|---|---|
| `tests/workflows/review/test_handoff_route.py` | 693 | 51 |
| `tests/workflows/vscodeclaude/test_detection.py` | 717 | 43 |
| `tests/workflows/vscodeclaude/test_assessment_layers.py` | 686 | 101 |

Goal: every original and new file well below 650 lines, as a **pure move**.

## Rules

- `.claude/knowledge_base/refactoring_principles.md` and `docs/processes-prompts/refactoring-guide.md`; the cross-cutting test-split traps in #1629.
- Move **whole top-level blocks by hand** (classes, functions, constants, section comments), copied verbatim and in their original relative order. Not `move_symbol` (issue decision).
- Allowed edits besides moved code: import statements, splitting module docstrings (new docstrings reuse existing sentences), and the stale file name in the docstring of `tests/workflows/review/test_handoff.py`.
- No conftest, helper or fixture changes. New files stay in the same directory as their original, so the directory's autouse fixtures keep applying (`_branch_head` in `tests/workflows/review/conftest.py`, `_trusted_body` in `tests/workflows/vscodeclaude/conftest.py`, root autouse fixtures).
- The local `routed` fixture stays in `test_handoff_route.py`. Don't move it to `review/conftest.py`, because `test_after_steps_llm_rebase.py` defines a different `routed`.
- Constants read by `@pytest.mark.parametrize` at import time (`_TITLE_38`, `_OTHER_TITLE`, `_NO_WINDOW`, `_LONG`, `_SHORT`) stay above the class that uses them.
- TDD does not apply: no behaviour is added. The moved tests are the tests. Each step proves the move with collect-only counts, file sizes and a green run.

## Architectural / design changes

None in `src/`. Only the test layout changes. Each original test module becomes a test *namespace* of prefixed siblings, following the refactoring guide ("one source module maps to one test namespace that may hold several files"):

- `review/handoff.py` is tested by `test_handoff.py` (flush helper, unchanged), `test_handoff_route.py` (route + rebase hand-off + gating), `test_handoff_route_round_log.py` (round-log landing) and `test_handoff_fail.py` (`_fail`).
- `vscodeclaude/detection.py` is tested by `test_detection.py` (verdict, independence, empty dir, snapshot), `test_detection_title.py` (title signals) and `test_detection_grace.py` (age / grace / inactive seconds, `launch_grace_end`).
- `vscodeclaude/assessment_layers.py` is tested by `test_assessment_layers.py` (liveness, issue state, transition, composer, serializer) and `test_assessment_layers_decide.py` (decide, guards, destructive invariant, `would_delete`).

Shared helpers stay where they are (`_detection_helpers.py`, `tests/workflows/vscodeclaude/conftest.py`). Each file imports only what it uses.

## Files

Created:
- `tests/workflows/review/test_handoff_fail.py` (6 tests)
- `tests/workflows/review/test_handoff_route_round_log.py` (2 tests, one `git_integration`)
- `tests/workflows/vscodeclaude/test_detection_title.py` (16 tests)
- `tests/workflows/vscodeclaude/test_detection_grace.py` (15 tests)
- `tests/workflows/vscodeclaude/test_assessment_layers_decide.py` (53 tests)

Modified:
- `tests/workflows/review/test_handoff_route.py` (keeps 43 tests)
- `tests/workflows/review/test_handoff.py` (module docstring only)
- `tests/workflows/vscodeclaude/test_detection.py` (keeps 12 tests)
- `tests/workflows/vscodeclaude/test_assessment_layers.py` (keeps 48 tests)

No other files change. Nothing in CI, docs or `vulture_whitelist.py` names these files.

## Steps

1. `step_1.md`: split `review/test_handoff_route.py` into the `_fail` and round-log files, and fix the `test_handoff.py` docstring.
2. `step_2.md`: split `vscodeclaude/test_detection.py` into the title and grace files.
3. `step_3.md`: split `vscodeclaude/test_assessment_layers.py` into the decide file.

Each step is one commit and leaves all checks green. The steps are independent of each other.

## Acceptance criteria (from the issue)

- `check_file_size(max_lines=650)` passes for every original and new file above.
- The compact diff shows only moves, imports and the allowed edits.
- No test lost. Collect-only count per original file before equals the original plus its new files after (51 / 43 / 101). The `git_integration` marker is kept.
- mypy, ruff, pytest (unit, plus `git_integration` for `test_handoff_route_round_log.py`), pylint, vulture, lint-imports and tach pass.
