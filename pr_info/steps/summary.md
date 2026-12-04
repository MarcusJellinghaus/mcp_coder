# Summary: Move `utils/jenkins_operations` to a top-level package (#270)

## Goal

Pure move, no behaviour change: `mcp_coder.utils.jenkins_operations` becomes
`mcp_coder.jenkins_operations`, and its tests move from `tests/utils/jenkins_operations/`
to `tests/jenkins_operations/`. `mcp_coder.utils` then holds only generic helpers, like
Git and GitHub, which already live outside it (in mcp-workspace, behind the
`mcp_workspace_git` / `mcp_workspace_github` shims).

Rules: `.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`.

## Architectural / design changes

- **New top-level package `mcp_coder.jenkins_operations`** (infrastructure). It imports only
  `mcp_coder.utils` (`log_utils`, `user_config`) and is imported only by `mcp_coder.cli`
  (and by `tools/` scripts and tests, which are outside the layer checks).
- **`mcp_coder.utils` no longer re-exports Jenkins names** (`JenkinsClient`, `JenkinsError`,
  `JobStatus`, `QueueSummary`). Nothing in `src` used that re-export. Consumers import from
  `mcp_coder.jenkins_operations` directly.
- **import-linter (`.importlinter`):**
  - `jenkins_independence`, `jenkins_library_isolation`, `requests_library_isolation` point at
    the new path (source module and `ignore_imports` entries).
  - `layered_architecture` gets its own layer line `mcp_coder.jenkins_operations` between
    `mcp_coder.install` and `mcp_coder.utils`, so the package stays inside the layer guard.
  - `toolkits_isolation` lists the new package (its comment requires every core package).
  - The requests contract comment drops the stale `github_operations`.
- **tach (`tach.toml`):**
  - New module `mcp_coder.jenkins_operations`, layer `infrastructure`, `depends_on`
    `mcp_coder.utils`; added to `depends_on` of `mcp_coder.cli` and `tests`.
  - Outdated commented-out sections removed: "REFACTORING: Split utils into separate
    top-level modules" (with its git/github/jenkins module stubs) and "RULE: Workflows should
    not directly import from utils.git_operations" (#271, overtaken by the
    `mcp_workspace_git` shim). The "FUTURE RULES" header stays for the LLM-providers rule.
  - The comment on utils submodule boundaries now names only Jenkins independence, enforced
    by import-linter on `mcp_coder.jenkins_operations`.

## Why a single step

Every intermediate state breaks a check: keeping the `utils` re-export while adding the tach
module creates a `utils` <-> `jenkins_operations` cycle, and import-linter fails on a missing
`source_modules` package or an unmatched `ignore_imports` entry. So the whole move is
**one step / one commit** (`step_1.md`).

## TDD note

No new behaviour, so no new tests. The existing tests move with the package and are the
regression net. Proof that nothing was lost: the collected test count is the same before and
after; the `@pytest.mark.jenkins_integration` decorators sit in moved/import-only-edited files.

## Technique (KISS)

1. `mcp__mcp-workspace__move_file` for the two directories (git-aware, renames come out
   staged). Not `move_module`: rope does not rewrite the relevant imports in this repo.
2. One mechanical rule for almost all references:
   `edit_file(old_string="utils.jenkins_operations", new_string="jenkins_operations", replace_all=True)`
   per file. It is correct for absolute imports, relative imports (`...utils.jenkins_operations`
   -> `...jenkins_operations`; the leading dots already point at `mcp_coder`), the test
   package path (`tests.utils.jenkins_operations`), patch strings, prefix constants,
   docstrings and `.importlinter` entries.
3. A handful of hand edits (listed in `step_1.md`).

## Files

### Moved (git rename, content edits listed in step 1)

- `src/mcp_coder/utils/jenkins_operations/` -> `src/mcp_coder/jenkins_operations/`
  (`__init__.py`, `builds.py`, `client.py`, `diagnostics.py`, `models.py`)
- `tests/utils/jenkins_operations/` -> `tests/jenkins_operations/`
  (`__init__.py`, `conftest.py`, `integration_fixtures.py`, `fixtures/__init__.py`,
  `fixtures/jenkins_403_access_denied.html`, `test_builds.py`, `test_client.py`,
  `test_client_builds.py`, `test_client_errors.py`, `test_client_job_url.py`,
  `test_diagnostics.py`, `test_integration.py`, `test_models.py`)

### Modified

- Config: `.importlinter`, `tach.toml`
- Source:
  - `src/mcp_coder/utils/__init__.py`
  - `src/mcp_coder/jenkins_operations/__init__.py`, `client.py` (after the move)
  - `src/mcp_coder/cli/commands/verify_jenkins.py`
  - `src/mcp_coder/cli/commands/coordinator/commands.py`
  - `src/mcp_coder/cli/commands/coordinator/core.py`
- Tools:
  - `tools/jenkins_builds.py`, `tools/jenkins_download_log.py`, `tools/jenkins_download_logs.py`
  - `tools/jenkins_watch.py`, `tools/jenkins_watch_issues.py`, `tools/jenkins_watch_labels.py`
  - `tools/jenkins_watch_output.py`, `tools/jenkins_watch_since.py`
  - `tools/jenkins_status_check.md`
- Tests:
  - moved: `conftest.py`, `integration_fixtures.py`, and all `test_*.py` under
    `tests/jenkins_operations/`
  - `tests/cli/commands/test_verify_jenkins.py`
  - `tests/cli/commands/coordinator/test_commands.py`, `test_commands_capacity_gate.py`,
    `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_core_capacity.py`
  - `tests/tools/conftest.py`, `test_jenkins_builds.py`, `test_jenkins_download_log.py`,
    `test_jenkins_download_logs.py`, `test_jenkins_watch.py`, `test_jenkins_watch_github.py`,
    `test_jenkins_watch_labels.py`, `test_jenkins_watch_labels_github.py`,
    `test_jenkins_watch_list.py`, `test_jenkins_watch_since.py`

### Created / deleted

- No new files beyond the moved ones. The old directories `src/mcp_coder/utils/jenkins_operations/`
  and `tests/utils/jenkins_operations/` disappear completely.

### Not touched (historical / generated, out of scope)

`docs/architecture/dependencies/pydeps_graph.dot`, `docs/architecture/dependencies/pydeps_graph.html`,
`docs/tests/performance_data/*`, tach's `dependency_graph.html`, `docs/architecture/architecture.md`,
the `test_module_independence` contract.
