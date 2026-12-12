# Step 2: Split `tests/workflow_steps/test_commit.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`).
Move whole top-level statements by hand; change nothing inside them. The only allowed extra
edits are imports and the module docstrings. Produce exactly one commit.

## TDD note

Pure test move: no new tests and no production code. The "test" for this step is that the
collected test count is unchanged and all moved tests pass.

## Precondition

Re-read `tests/workflow_steps/test_commit.py`. Its formatter section must sit at the top, in this
order: `LEGACY_WARNING`, `VERIFY_TOOLKIT`, `INVALID_TOOLKIT`, `_write_pyproject`,
`_raise_value_error`, `_ok`, `TestRunFormattersGate`, `TestCheckFormatterConfig`,
`TestRunFormatters`; followed by `TestCommitChanges` (with its class-level autouse
`_dirty_status`) and `TestPushChanges`. None of the formatter helpers may be used by
`TestCommitChanges` or `TestPushChanges`. `tests/workflow_steps/test_commit_formatters.py` must not
exist yet. If any of this does not hold, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modify: `tests/workflow_steps/test_commit.py`
- Create: `tests/workflow_steps/test_commit_formatters.py`

## WHAT

| Destination | Receives (unchanged) |
|-------------|----------------------|
| `test_commit_formatters.py` (~300 lines) | `LEGACY_WARNING`, `VERIFY_TOOLKIT`, `INVALID_TOOLKIT`, `_write_pyproject`, `_raise_value_error`, `_ok`, `TestRunFormattersGate`, `TestCheckFormatterConfig`, `TestRunFormatters` |
| `test_commit.py` (stays, ~400 lines) | `TestCommitChanges` (incl. `_dirty_status`), `TestPushChanges` |

Module docstrings (split of the original `"""Tests for workflow_steps commit/push/run_formatters steps."""`):
- `test_commit.py`: `"""Tests for workflow_steps commit/push steps."""`
- `test_commit_formatters.py`: `"""Tests for the workflow_steps run_formatters step."""`

## HOW

- New file: copy the original import block verbatim, then paste the formatter section.
- Original: delete the formatter section.
- Prune unused imports with `mcp__mcp-tools-py__run_ruff_fix(select=["F401"])`, then run
  `mcp__mcp-tools-py__run_format_code`. Expected leftovers:
  `test_commit.py` keeps `Iterator`, `Path`, `MagicMock`, `patch`, `pytest`,
  `FALLBACK_COMMIT_MESSAGE`, `commit_changes`, `push_changes` (drops `logging`, `ActionResult`,
  `VerifyItem`, formatter names); `test_commit_formatters.py` keeps `logging`, `Path`,
  `MagicMock`, `patch`, `pytest`, `ActionResult`, `VerifyItem`, `FormatterConfigError`,
  `check_formatter_config`, `run_formatters`.

## ALGORITHM

```
baseline = collect-only count of tests/workflow_steps/test_commit.py   # before any edit
create test_commit_formatters.py = import block + formatter section
delete formatter section from test_commit.py, split the docstring
ruff fix F401 + format
assert collect-only(test_commit.py) + (test_commit_formatters.py) == baseline
```

## DATA

Expected counts (verify against the baseline, which is authoritative):
`test_commit.py` 18, `test_commit_formatters.py` 23 — total 41.

## Done when

- Collect-only counts match the baseline (`--collect-only -q -n 0`).
- `mcp__mcp-workspace__check_file_size(max_lines=650)` reports neither file.
- The project's checks pass.
- Compact diff shows only moves, imports and the docstring split.
- One commit, e.g. `test(commit): move run_formatters tests to test_commit_formatters.py`.
