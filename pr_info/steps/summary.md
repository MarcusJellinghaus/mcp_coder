# Summary — #1769: split large test files in `tests/llm/providers` (5 files)

Part of epic #1629. Five test files in `tests/llm/providers` are 668–748 lines.
None of the source modules they test is over 600 lines, so this is a **tests-only
pure move**. Goal: every original and new file well below 650 lines.

Rules: `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`, the cross-cutting traps in #1629.

## Architectural / design changes

No production code changes. `src/` is untouched; behaviour is identical.

Test layout changes only:

- Each oversized test file is split along an existing seam (code path, mode,
  or tested module). Whole classes / functions / sections move unchanged.
- One new **non-test helper module**, `approval_agent_harness.py`, holds the
  agent-path harness of the end-to-end approval tests. It is not named
  `test_*`, so pytest does not collect it; the tests import its private
  (`_`-prefixed) names, as siblings already do with `approval_harness.py`.
- Small module-level helpers are **copied** where both files need them
  (`_make_config`, `_mock_chunk`, patch-string constants, `_make_mock_stream`).
  No new conftest, no new shared fixtures, no re-exports.
- Three docstrings that cite a file's size or where tests live are updated.

No new `pytestmark`, markers or autouse fixtures are needed: none of the five
files has any, and `langchain/conftest.py`'s autouse `_tmp_home` applies to new
files in that folder unchanged.

## Files

All paths under `tests/llm/providers/`.

| File | Action | Step |
|------|--------|------|
| `langchain/test_langchain_verification.py` | modified (classes moved out) | 1 |
| `langchain/test_langchain_provider_checks_helpers.py` | **created** | 1 |
| `langchain/test_langchain_contract_rows.py` | modified (docstring only) | 1 |
| `langchain/test_langchain_streaming.py` | modified (agent tests moved out) | 2 |
| `langchain/test_langchain_streaming_agent.py` | **created** | 2 |
| `langchain/test_approval_integration.py` | modified (harness moved out) | 3 |
| `langchain/approval_agent_harness.py` | **created** (non-test module) | 3 |
| `langchain/test_langchain_agent_streaming.py` | modified (usage tests moved out) | 4 |
| `langchain/test_langchain_agent_streaming_usage.py` | **created** | 4 |
| `langchain/test_langchain_agent_stream_history.py` | modified (docstring only) | 4 |
| `claude/test_claude_cli_stream_mcp_guard.py` | modified (blocking-path tests moved out) | 5 |
| `claude/test_claude_code_cli_mcp_guard.py` | **created** | 5 |
| `claude/test_claude_mcp_guard.py` | modified (docstring only) | 5 |

No folders are created.

## How to move (all steps)

- Move by hand: create the new file, then cut the named top-level statements
  from the original. `move_symbol` rewrites call sites to module-qualified
  names (see #1629), which is not a pure move.
- Keep the original relative order of moved statements, and section comments
  (`# --- ... ---`) together with the code under them.
- Change nothing inside a moved statement.
- Allowed extra edits: imports, module docstrings of new files, splitting a
  module docstring, the helper copies named in each step, the docstring fixes
  named in each step.
- Do not rename `test_langchain_agent_streaming.py`; do not merge moved tests
  into existing files; do not add `register_assert_rewrite`.

## Verification (every step)

TDD does not apply: no behaviour changes and no new tests. The tests themselves
are what moves; the safety net is that nothing is lost:

1. **Before** moving: `run_pytest_check(extra_args=["--collect-only", "-q", "-n", "0", "<original file>"])`
   → note the count.
2. **After** moving: the same call with the original and the new file → the
   two counts add up to the "before" count.
3. `check_file_size(max_lines=650)` → none of the step's files is listed.
4. The checks the issue's acceptance criteria require pass: mypy, ruff,
   pytest (unit filter), pylint, vulture, lint-imports and tach. Steps 2, 3
   and 5 must run all of them, because they add `approval_agent_harness.py`
   and the helper copies (`_make_config`, `_mock_chunk`, `_make_mock_stream`)
   that pylint or vulture could flag.

## Steps

1. Split `test_langchain_verification.py` → `test_langchain_provider_checks_helpers.py`
2. Split `test_langchain_streaming.py` → `test_langchain_streaming_agent.py`
3. Split `test_approval_integration.py` → `approval_agent_harness.py`
4. Split `test_langchain_agent_streaming.py` → `test_langchain_agent_streaming_usage.py`
5. Split `claude/test_claude_cli_stream_mcp_guard.py` → `claude/test_claude_code_cli_mcp_guard.py`

The steps are independent; each is one commit.
