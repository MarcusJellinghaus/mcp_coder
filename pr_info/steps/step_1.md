# Step 1: Move `utils/jenkins_operations` to `mcp_coder/jenkins_operations` (one commit)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure move (follow `.claude/knowledge_base/refactoring_principles.md`): change
> nothing but imports, patch-target strings, names in comments/docstrings and the listed
> config edits. Do the whole step before running checks: intermediate states break checks
> by design. Finish with all checks green and exactly one commit.

## WHERE

- Package: `src/mcp_coder/utils/jenkins_operations/` -> `src/mcp_coder/jenkins_operations/`
- Tests: `tests/utils/jenkins_operations/` -> `tests/jenkins_operations/`
- Every file listed under "Files / Modified" in `summary.md`.

## WHAT

No new functions or signatures. Public API is unchanged; only the module path changes:
`mcp_coder.jenkins_operations` exports `JenkinsClient`, `JenkinsError`, `BuildInfo`,
`JobStatus`, `QueueSummary` (same `__all__` as before).

## HOW (integration points)

- Import path `mcp_coder.utils.jenkins_operations[.<submodule>]` ->
  `mcp_coder.jenkins_operations[.<submodule>]`.
- `mcp_coder.utils` no longer imports or re-exports the package.
- `.importlinter` and `tach.toml` register the package as its own module/layer.

## ALGORITHM

```
baseline = collect_only_count()
move_file(src dir); move_file(tests dir); assert old dirs gone
for f in files_with("utils.jenkins_operations"): edit_file(f, "utils.jenkins_operations", "jenkins_operations", replace_all)
apply hand edits (client.py, __init__ files, conftest, .importlinter, tach.toml, status_check.md)
grep for leftovers == only historical files; run checks; collect_only_count() == baseline
format; commit
```

## DATA

None (no runtime data structures change). The only "data" is the test count recorded in
part A and compared in part F.

---

## A. Baseline

Before any edit, run
`mcp__mcp-tools-py__run_pytest_check(extra_args=["--collect-only", "-q", "-n", "0"])`
and note the total number of collected tests.

## B. Move the directories

1. `mcp__mcp-workspace__move_file("src/mcp_coder/utils/jenkins_operations", "src/mcp_coder/jenkins_operations")`
2. `mcp__mcp-workspace__move_file("tests/utils/jenkins_operations", "tests/jenkins_operations")`
3. `mcp__mcp-workspace__git(command="status")`: the moved files show as staged renames.
4. Confirm the old directories are completely gone:
   `mcp__mcp-workspace__search_files(glob="src/mcp_coder/utils/jenkins_operations/**")` and
   `mcp__mcp-workspace__search_files(glob="tests/utils/jenkins_operations/**")` return nothing,
   and `list_directory("src/mcp_coder/utils", dirs_only=True)` / `list_directory("tests/utils", dirs_only=True)`
   no longer list `jenkins_operations/`.

If a `move_file` call fails, or an old `jenkins_operations` directory still exists afterwards
(e.g. holding only `__pycache__`, which still imports as a namespace package), write one line
to `pr_info/.blocked.txt` and stop.

Do not use `move_module` (rope does not rewrite the relevant imports here).

## C. Mechanical replacement (bulk of the edits)

Find the files: `mcp__mcp-workspace__search_files(pattern="utils\.jenkins_operations")`.

In every hit **except** `tach.toml` (its hits are in sections deleted in part D7), the
plan files under `pr_info/`, and the historical files
(`docs/architecture/dependencies/pydeps_graph.*`, `docs/tests/performance_data/*`), run:

```
edit_file(file, old_string="utils.jenkins_operations", new_string="jenkins_operations", replace_all=True)
```

This covers, correctly:
- absolute imports `mcp_coder.utils.jenkins_operations...` (tools, tests, moved tests)
- relative imports in `cli/commands/verify_jenkins.py` (`...utils.jenkins_operations` ->
  `...jenkins_operations`) and `cli/commands/coordinator/{commands,core}.py`
  (`....utils.jenkins_operations` -> `....jenkins_operations`); the leading dots already
  resolve to `mcp_coder`
- `tests/tools/conftest.py`: `tests.utils.jenkins_operations.integration_fixtures` ->
  `tests.jenkins_operations.integration_fixtures`
- `@patch("...")` targets and the prefix constants `_JENKINS` (`test_client_builds.py`,
  `test_client_job_url.py`) and `_DIAGNOSTICS` (`tests/cli/commands/test_verify_jenkins.py`)
- docstrings in `tools/jenkins_builds.py`, `tools/jenkins_download_log.py`,
  `tools/jenkins_download_logs.py` and `src/mcp_coder/jenkins_operations/client.py`
- `.importlinter`: the `jenkins_independence` source module and the
  `.** -> jenkins` / `.** -> requests` ignore entries

## D. Hand edits

1. `src/mcp_coder/jenkins_operations/client.py`:
   - `from ..log_utils import log_function_call` -> `from ..utils.log_utils import log_function_call`
   - `from ..user_config import get_config_values` -> `from ..utils.user_config import get_config_values`
2. `src/mcp_coder/jenkins_operations/__init__.py` docstring:
   `>>> from mcp_coder.utils import JenkinsClient, JobStatus` ->
   `>>> from mcp_coder.jenkins_operations import JenkinsClient, JobStatus`
3. `src/mcp_coder/utils/__init__.py`: delete the block
   `from .jenkins_operations import (JenkinsClient, JenkinsError, JobStatus, QueueSummary,)`
   and the `__all__` lines `# Jenkins operations`, `"JenkinsClient"`, `"JenkinsError"`,
   `"JobStatus"`, `"QueueSummary"`. Nothing else.
4. `tests/jenkins_operations/conftest.py`:
   `project_root = Path(__file__).parent.parent.parent.parent` ->
   `project_root = Path(__file__).parent.parent.parent` (still the repository root).
5. `tools/jenkins_status_check.md`: `src/mcp_coder/utils/jenkins_operations/diagnostics.py` ->
   `src/mcp_coder/jenkins_operations/diagnostics.py`.
6. `.importlinter`:
   - `layered_architecture` layers: insert the line `    mcp_coder.jenkins_operations`
     between `    mcp_coder.install` and `    mcp_coder.utils`.
   - `toolkits_isolation` `source_modules`: insert `    mcp_coder.jenkins_operations`
     between `    mcp_coder.install` and `    mcp_coder.utils`.
   - Requests contract comment:
     `# The 'requests' library should only be used in github_operations and jenkins_operations.` ->
     `# The 'requests' library should only be used in jenkins_operations.`
7. `tach.toml`:
   - After the `mcp_coder.utils` module entry (Layer 4), add:
     ```toml
     [[modules]]
     path = "mcp_coder.jenkins_operations"
     layer = "infrastructure"
     # Jenkins CI/CD integration: job start/status, queue, builds, diagnostics.
     # Independent of git/github; uses utils only for logging and user config.
     depends_on = [
         { path = "mcp_coder.utils" },     # log_utils, user_config
     ]
     ```
   - `mcp_coder.cli` `depends_on`: add
     `    { path = "mcp_coder.jenkins_operations" }, # Jenkins client for coordinator / verify`
     after the `mcp_coder.utils` line.
   - `tests` `depends_on`: add `    { path = "mcp_coder.jenkins_operations" },` after
     `{ path = "mcp_coder.utils" },`.
   - Replace the comment
     ```
     # Note: Utils submodule boundaries (git/github/jenkins independence) are
     # enforced by import-linter via forbidden contracts, not tach.
     # Tach's depends_on model doesn't work well with __init__.py re-exports.
     ```
     with
     ```
     # Note: Jenkins independence from git/github is enforced by import-linter
     # (jenkins_independence contract on mcp_coder.jenkins_operations), not tach.
     ```
   - Delete the whole "REFACTORING: Split utils into separate top-level modules" section:
     its header comment block and the three commented-out `[[modules]]` stubs
     (`mcp_coder.git`, `mcp_coder.github`, `mcp_coder.jenkins`). Keep the
     "FUTURE RULES" header and the "RULE: LLM providers ..." block.
   - Delete the whole commented-out "RULE: Workflows should not directly import from
     utils.git_operations" block, header comments included.

## E. Leftover grep

`mcp__mcp-workspace__search_files(pattern="utils[./]jenkins_operations|from mcp_coder\.utils import .*(Jenkins|JobStatus|QueueSummary)")`
must return hits only in `pr_info/` (the plan files), `docs/architecture/dependencies/pydeps_graph.dot`,
`docs/architecture/dependencies/pydeps_graph.html` and `docs/tests/performance_data/*`.
Fix any other hit (it would be a patch target that resolves but replaces nothing, or a
stale import).

## F. Checks

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_lint_imports_check`, `run_tach_check`, `run_ruff_check`,
   `run_pylint_check`, `run_mypy_check`, `run_vulture_check`, and
   `mcp__mcp-workspace__check_file_size` — all pass.
3. Fast unit tests:
   `run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"])` — pass.
4. `run_pytest_check(extra_args=["--collect-only", "-q", "-n", "0"])`: total equals the
   baseline from part A.
5. Compact diff `mcp__mcp-workspace__git(command="diff", args=["--cached"])` plus
   `git(command="diff")`: only renames, import/path-string edits, the hand edits from part D.
   Confirm the new tach module entry is present (tach passes even without it). The
   `@pytest.mark.jenkins_integration` decorators in `tests/jenkins_operations/test_integration.py`
   and `tests/tools/test_jenkins_download_logs.py` are unchanged.

## G. Commit

`mcp__mcp-workspace__git_commit` with explicit `paths` (the old and new package/test
directories, and every modified file), message:

```
refactor(jenkins): move utils/jenkins_operations to top-level package

mcp_coder.utils.jenkins_operations -> mcp_coder.jenkins_operations,
tests/utils/jenkins_operations -> tests/jenkins_operations. Drops the
utils re-export, registers the package in .importlinter and tach.toml,
removes outdated commented-out tach sections.
```
