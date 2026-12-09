# Step 1 — Reorganise the create_pr tests to mirror the coming modules

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure test move: no source change and no logic change in any test.
> Follow `.claude/knowledge_base/refactoring_principles.md`. Use the MCP tools listed in the step.
> Run the checks, then make exactly one commit.

## Goal

The test files mirror the modules that Step 2 creates. All patch targets still point at `core`, where the functions still live, so the suite stays green. Step 2 then edits each patch string once, in its final file.

## WHERE

- `tests/workflows/create_pr/test_file_operations.py` → `tests/workflows/create_pr/test_cleanup.py` (rename)
- `tests/workflows/create_pr/test_generation.py` → `tests/workflows/create_pr/test_summary.py` (rename)
- `tests/workflows/create_pr/test_repository.py`: `TestCleanupRepository` moves out to `test_cleanup.py`

## WHAT

There are no new functions. Classes after the step:

| File | Classes |
|---|---|
| `test_cleanup.py` | `TestDeletePrInfoDirectory`, `TestCleanupRepositorySimplified`, `TestCleanupRepository` (appended) |
| `test_summary.py` | `TestGeneratePrSummary` |
| `test_repository.py` | `TestCreatePullRequest` |

## HOW

1. Baseline: count the tests before any change.
   ```
   mcp__mcp-tools-py__run_pytest_check(extra_args=["--collect-only", "-q",
       "tests/workflows/create_pr/test_file_operations.py",
       "tests/workflows/create_pr/test_generation.py",
       "tests/workflows/create_pr/test_repository.py"])
   ```
   Note the number of tests per file.
2. `mcp__mcp-workspace__move_file("tests/workflows/create_pr/test_file_operations.py", "tests/workflows/create_pr/test_cleanup.py")`
3. `mcp__mcp-workspace__move_file("tests/workflows/create_pr/test_generation.py", "tests/workflows/create_pr/test_summary.py")`
4. `mcp__mcp-tools-py__move_symbol(source_file="tests/workflows/create_pr/test_repository.py", symbol_names=["TestCleanupRepository"], dest_file="tests/workflows/create_pr/test_cleanup.py")`. Dry run first.
   - If `move_symbol` cannot move the class, move the whole class by hand, unchanged, to the end of `test_cleanup.py`, and fix only the imports.
5. Fix the imports. Leave the patch strings unchanged in this step; they still say `mcp_coder.workflows.create_pr.core.*`.
   - `test_repository.py` imports only what `TestCreatePullRequest` uses: `Path`, `MagicMock`, `patch`, `GithubException` and `from mcp_coder.workflows.create_pr.core import create_pull_request`.
   - `test_cleanup.py` keeps one import block from `mcp_coder.workflows.create_pr.core` (`cleanup_repository`, `delete_pr_info_directory`). There is no duplicate import line.
6. `mcp__mcp-tools-py__run_format_code`.

## ALGORITHM

```
baseline = collect-only counts (3 files)
rename test_file_operations -> test_cleanup; test_generation -> test_summary
move class TestCleanupRepository -> test_cleanup.py (end of file)
prune unused imports in test_repository.py
after = collect-only counts (test_cleanup, test_summary, test_repository)
assert sum(after) == sum(baseline)
```

## DATA

- Test count: `test_cleanup.py` = old `test_file_operations.py` + `TestCleanupRepository`. `test_summary.py` = old `test_generation.py`. `test_repository.py` = old count − `TestCleanupRepository`. The total is unchanged.
- No markers exist on these files, so none are added.

## Checks

- Run collect-only on the three new paths. The total must equal the baseline. If it doesn't, write one line to `pr_info/.blocked.txt` and stop.
- Run the targeted pytest with the unit filter from `.claude/CLAUDE.md` on `tests/workflows/create_pr/test_cleanup.py`, `test_summary.py` and `test_repository.py`.
- Run `mcp__mcp-tools-py__run_mypy_check` and `mcp__mcp-tools-py__run_ruff_check`.
- Run `mcp__mcp-workspace__check_file_size(max_lines=650)`: none of the three files is listed.
- Compact diff (`mcp__mcp-workspace__git` diff): only the renames, the moved class and import lines.

## Commit

Run `mcp__mcp-workspace__git_commit` with `paths` set to the three test files plus the two old paths. Message:
`test(create_pr): rename test files to mirror cleanup/summary modules (#1687)`
