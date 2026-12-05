# Step 1 — Pure move into `workflows/vscodeclaude/cycle.py` and `intervention.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, issue #1564 and `.claude/knowledge_base/refactoring_principles.md`, then implement **Step 1** as described in `pr_info/steps/step_1.md`. This is a pure move: copy code verbatim and make only the allowed edits listed below. Retarget the test patches, then add the new tests, then run all checks. One commit.

## Goal

Move the orchestration out of `cli/commands/coordinator/commands_vscodeclaude.py` with argparse-free signatures and no behaviour change. Afterwards the CLI makes one workflow call per path.

## WHERE

- New: `src/mcp_coder/workflows/vscodeclaude/cycle.py`, `src/mcp_coder/workflows/vscodeclaude/intervention.py`
- New: `tests/workflows/vscodeclaude/test_cycle.py`, `tests/workflows/vscodeclaude/test_intervention.py`
- Modified: `commands_vscodeclaude.py`, `workflows/vscodeclaude/config.py`, `types.py`, `__init__.py`
- Modified tests: `tests/cli/commands/coordinator/conftest.py`, `test_vscodeclaude_cli.py`, `test_vscodeclaude_rate_limit.py`, `test_vscodeclaude_trust.py`, `tests/workflows/vscodeclaude/test_active_set_invariant.py`, `test_explain.py`

## WHAT

### `config.py`

```python
def repo_full_name_from_url(repo_url: str) -> str:
    """Moved body of _get_repo_full_name_from_url, unchanged: RepoIdentifier first, string fallback, "" on failure."""
```

It imports `RepoIdentifier` from `...mcp_workspace_github`.

### `types.py`

```python
class LaunchCycleResult(NamedTuple):
    """Data of one launch cycle; the summary lines are already logged."""
    restarted: list[VSCodeClaudeSession]
    started: list[VSCodeClaudeSession]
    current_count: int          # active + restarted + started
    max_sessions: int
    active_folders: list[str]   # folders whose assessment is active
    no_repos_configured: bool = False
```

### `cycle.py`

The moved functions, including their bodies and comments, are copied verbatim. Only the edits listed below are allowed.

```python
def build_cached_issues_by_repo(repo_names: list[str], sessions: list[VSCodeClaudeSession] | None = None) -> tuple[dict[str, dict[int, IssueData]], set[str]]
def rate_limit_or_raise(exc: Exception) -> GitHubRateLimitError
def _log_started_sessions(started: list[VSCodeClaudeSession]) -> None
def _launch_for_repos(repo_filter: str | None, skip_github_install: bool, repo_names, vscodeclaude_config, max_sessions, current_count, cached_issues_by_repo, active_set, restarted, total_started) -> None
def run_launch_cycle(repo_names: list[str], vscodeclaude_config: VSCodeClaudeConfig, *, max_sessions: int, cleanup: bool, repo_filter: str | None, skip_github_install: bool) -> LaunchCycleResult

class StatusData(NamedTuple):
    assessments: dict[str, SessionAssessment]
    cached_issues_by_repo: dict[str, dict[int, IssueData]]
    eligible_issues: list[tuple[str, IssueData]]
    issues_without_branch: set[tuple[str, int]]
    untrusted_keys: set[tuple[str, int]]

def collect_status(repo_names: list[str], sessions: list[VSCodeClaudeSession], *, repo_filter: str | None, with_launch_preview: bool = True) -> StatusData
```

### `intervention.py`

```python
def run_intervention(repo_name: str, issue_number: int, vscodeclaude_config: VSCodeClaudeConfig, *, skip_github_install: bool) -> int
def _launch_intervention(repo_name, issue_number, vscodeclaude_config, skip_github_install) -> int  # moved body of _handle_intervention_mode after the --repo check
```

## HOW

- `cycle.py` imports from the sibling modules: `.assessment` (`apply_assessments`, `build_assessments`), `.cleanup`, `.config` (`repo_full_name_from_url`), `.issues` (`build_eligible_issues_with_branch_check`, `find_untrusted_launch_keys`), `.session_launch` (`process_eligible_issues`), `.session_restart` (`restart_closed_sessions`), `.sessions` (`load_sessions`) and `.types`. It also imports `get_all_cached_issues`, `IssueManager` and `RepoIdentifier` from `...mcp_workspace_github`, `load_repo_config` from `...utils.repo_config`, `get_cache_refresh_minutes` from `...utils.user_config`, `as_rate_limit` and `raise_if_rate_limited` from `...workflow_utils.rate_limit`, and `OUTPUT`. Add a module logger.
- `intervention.py` imports `rate_limit_or_raise` from `.cycle`, plus `IssueManager`, `IssueBranchManager`, `load_repo_config`, `load_repo_vscodeclaude_config`, `prepare_and_launch_session`, `repo_full_name_from_url` and `OUTPUT`.
- CLI imports after the move: `OUTPUT`, `create_default_config`, `get_config_file_path`, `load_config`, `log_rate_limit_stop`, `load_sessions`, `load_vscodeclaude_config` and `render_explain` (from the package), `collect_status`, `rate_limit_or_raise` and `run_launch_cycle` (from `.cycle`), `run_intervention`, `display_status_table` and `log_command_startup`. It must **not** import `build_assessments`, `apply_assessments`, `cleanup_stale_sessions`, `restart_closed_sessions`, `process_eligible_issues` or `get_all_cached_issues`.
- `__init__.py`: export `run_launch_cycle`, `collect_status`, `StatusData`, `build_cached_issues_by_repo`, `rate_limit_or_raise`, `run_intervention`, `LaunchCycleResult` and `repo_full_name_from_url`, and add them to `__all__`.

## ALGORITHM

`run_launch_cycle`: the old body after config load, in today's order.

```
sessions_list = load_sessions()["sessions"]; rate_limited = rate_limit_cause = None
try: cache, _ = build_cached_issues_by_repo(repo_names, sessions_list); assessments = build_assessments(sessions_list, cache)
except Exception as exc: rate_limited = rate_limit_or_raise(exc); rate_limit_cause = exc; cache = {}; assessments = build_assessments(sessions_list, None)
cleanup_stale_sessions(..., dry_run=not cleanup); restart if not rate_limited (same try -> rate_limited/cause); log "Restarted: ..." lines
apply_assessments(assessments, sessions_list, write_audit=True); if rate_limited: raise rate_limited from rate_limit_cause
if not repo_names: logger.error("No repositories configured in config file"); return LaunchCycleResult(restarted, [], count, max_sessions, active, True)
try _launch_for_repos(...) except: rate_limit = rate_limit_or_raise(exc); _log_started_sessions(total_started); raise rate_limit from exc
return LaunchCycleResult(restarted, total_started, count + len(total_started), max_sessions, active_folders, False)
```

`collect_status`: cache → `build_assessments(sessions, cache)` → if `not with_launch_preview`, return with `[]` / `set()` / `set()` → `build_eligible_issues_with_branch_check(repo_names, cached_issues_by_repo=cache)` → `find_untrusted_launch_keys(eligible, sessions, without_branch, repo_filter)` (positional) → `StatusData`.

`run_intervention`: `try: return _launch_intervention(...)`, `except Exception as exc: rate_limit = rate_limit_or_raise(exc); raise rate_limit from exc`.

CLI `execute_coordinator_vscodeclaude`, inside today's outer `try` / `except ValueError` / `except Exception`:

```
startup log, create_default_config (return 1), vscodeclaude_config = load_vscodeclaude_config()
if args.intervene: --issue check (1); if not args.repo: logger.error("--intervene requires --repo NAME"); return 1
    try: return run_intervention(args.repo, args.issue, cfg, skip_github_install=getattr(args, "no_install_from_github", False))
    except Exception as exc: log_rate_limit_stop(rate_limit_or_raise(exc)); return 0
max_sessions; repo_names from load_config(); try: result = run_launch_cycle(...) except Exception as exc: (same stop line, return 0)
return 1 if result.no_repos_configured else 0
```

CLI `execute_coordinator_vscodeclaude_status`: `load_sessions`, `load_config` and `load_vscodeclaude_config` in today's order. Then set `explain = getattr(args, "explain", False)` and call `collect_status(..., repo_filter=args.repo, with_launch_preview=not explain)` inside the inner try. With `explain`, log `render_explain(data.assessments)` at `OUTPUT` and return 0. Otherwise call `display_status_table(...)` with keyword arguments, using today's keywords and the `data` fields.

## Allowed edits (all named in issue #1564; nothing else)

- The refactoring-principles list: imports, `_private` → public renames, patch targets, logger and docstring boilerplate, and stale names in comments.
- Extract the body into `run_launch_cycle`, with `LaunchCycleResult` replacing `return 0/1`.
- Replace `log_rate_limit_stop(...)` + `return 0` with a raise at both stop points, and add the CLI's inner try per workflow call.
- `_launch_for_repos` takes `repo_filter` / `skip_github_install` instead of `args`.
- Extract `collect_status` / `StatusData`.
- `run_intervention` with plain values that converts the rate limit itself. The `--repo` check stays in the CLI.
- Tests:
  - Call sites of moved helpers get the new names and signatures.
  - Mock attribute names in `launch_mocks` / `status_mocks` change: `_build_cached_issues_by_repo` → `build_cached_issues_by_repo`.
  - Split the `_MOD` patch loops per module in both fixtures of `test_vscodeclaude_rate_limit.py` and in `status_mocks` / `intervention_mocks` of `test_vscodeclaude_trust.py`.
  - Add one line to `_patch_common` in `test_active_set_invariant.py` that patches `load_sessions` in `cycle.py`, in addition to the CLI patch.
  - Retarget `_no_untrusted_launch_keys` in the coordinator `conftest.py` to `mcp_coder.workflows.vscodeclaude.cycle.find_untrusted_launch_keys`.
  - Boy Scout fix in `TestSkipGithubInstallWiring.test_execute_coordinator_vscodeclaude_passes_skip_github_install`: add `@patch` for `cycle.build_assessments` and `cycle.apply_assessments`. No assertion change.

## Patch-target map

`CLI` = `mcp_coder.cli.commands.coordinator.commands_vscodeclaude`, `CYCLE` = `mcp_coder.workflows.vscodeclaude.cycle`, `INTERV` = `mcp_coder.workflows.vscodeclaude.intervention`.

| Name | Target |
|---|---|
| `create_default_config`, `get_config_file_path`, `load_config`, `load_vscodeclaude_config`, `render_explain`, `display_status_table` | CLI |
| `load_sessions` (status path) | CLI |
| `load_sessions` (launch path), `build_cached_issues_by_repo`, `build_assessments`, `apply_assessments`, `cleanup_stale_sessions`, `restart_closed_sessions`, `process_eligible_issues`, `load_repo_config` (launch), `build_eligible_issues_with_branch_check`, `find_untrusted_launch_keys`, `get_all_cached_issues`, `IssueManager` (cache builder) | CYCLE |
| `load_repo_config`, `IssueManager`, `IssueBranchManager`, `load_repo_vscodeclaude_config`, `prepare_and_launch_session` (intervention) | INTERV |

## Moved tests

- `TestBuildCachedIssuesRateLimit` (from `test_vscodeclaude_rate_limit.py`) → `tests/workflows/vscodeclaude/test_cycle.py`, with `_MOD = CYCLE` and its own copy of `_rest_rate_limit` (`test_module_independence` forbids importing from `tests.cli`). Remove it from the source file.
- `test_handle_intervention_mode_passes_skip_github_install` (from `test_vscodeclaude_cli.py`) → `tests/workflows/vscodeclaude/test_intervention.py`, patched on INTERV. It calls `run_intervention("mcp_coder", 42, vscodeclaude_config, skip_github_install=True)` and keeps the same assertions.
- None of the coordinator-conftest autouse fixtures are needed in the moved files. `tests/workflows/vscodeclaude/conftest.py` applies its own autouse fixture.

## New tests (TDD: write them first)

`test_cycle.py`:

- `run_launch_cycle` with every collaborator patched on CYCLE: the result fields `restarted`, `started`, `current_count`, `max_sessions`, `active_folders` and `no_repos_configured` hold the expected values. Vulture needs these fields to be read.
- `repo_names=[]` → `no_repos_configured is True`, and the "No repositories configured" ERROR is logged.
- A rate limit in the cache build, in restart and in the launch phase each raises `GitHubRateLimitError`, and no record contains "GitHub rate limit hit". `apply_assessments` is still called. In the launch phase, "Started 1 new session(s):" is logged before the raise.
- `collect_status(..., with_launch_preview=False)` calls neither the branch check nor `find_untrusted_launch_keys`.

`test_intervention.py` (with its own local copy of `_rest_rate_limit()`, as in `test_cycle.py`; `test_module_independence` forbids importing it from `tests.cli`):

- `prepare_and_launch_session` raising `_rest_rate_limit()` → `run_intervention` raises `GitHubRateLimitError`, and no stop line is logged.
- A `RuntimeError` is re-raised unchanged.

## DATA

`run_launch_cycle` returns `LaunchCycleResult`. `collect_status` returns `StatusData`. `run_intervention` returns an exit code (0 or 1).

## Verify

- The compact diff (`mcp__mcp-workspace__git diff`) shows only moves, imports and the allowed edits.
- The test count is unchanged apart from the new tests, and the moved tests still run.
- No patch target string still points to a CLI attribute that was removed. Search `tests/` for `commands_vscodeclaude\.(build_assessments|apply_assessments|cleanup_stale_sessions|restart_closed_sessions|process_eligible_issues|_build_cached_issues_by_repo|build_eligible_issues_with_branch_check|find_untrusted_launch_keys|load_repo_config|IssueManager|IssueBranchManager|prepare_and_launch_session|load_repo_vscodeclaude_config)`. It must find nothing.
- No file under `src/mcp_coder/workflows/vscodeclaude/` imports `argparse`.
- Run all checks from the summary.
