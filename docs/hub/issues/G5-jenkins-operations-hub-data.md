<!--
title: jenkins_operations: executor/queue summary, running+recent builds query, console-log cache and log-label parser
repo: MarcusJellinghaus/mcp_coder
labels: [Jenkins, Jenkins watcher, refactor, enhancement]
step: G5
depends_on: []
blocks: [F2]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step G5).

## Purpose

The hub's Jenkins column and footer (F2) poll Jenkins every few seconds and must learn an issue's new status from a finished build's log without asking GitHub. The pieces exist, but at the wrong layer or not at all: the log parser lives in `jenkins_tools` (application layer, next to the watcher's GitHub reads), there is no executor/queue summary, and every finished log is downloaded again by each tool that needs it. After this issue `jenkins_operations` offers all of it as plain library calls, and Jenkins watch runs on top of them with unchanged output.

## Scope

**1. Executor / queue summary** (`jenkins_operations/client.py`, `models.py`)
- `JenkinsClient.get_executor_summary()` → busy executors, total executors, queue length. Extend the unused `QueueSummary` model (`running`, `queued`) or replace it with e.g. `ExecutorSummary(busy, total, queued)`.
- **Queued builds per issue:** the queue request also returns each item's `LABEL` parameter (`items[id,inQueueSince,actions[parameters[name,value]]]`, same request), e.g. `ExecutorSummary.queued_labels: tuple[str, ...]`. F2's mismatch rules (D-05) count a queued build of an issue as running, so a `bot_busy` label waiting behind busy executors is not "stuck".
- Two small requests in one method: `/computer/api/json?tree=busyExecutors,totalExecutors` and the queue request above, through the existing `get_info` / `jenkins_open` pattern (`client.py:610, 646`). No known single endpoint returns both. Fill the existing, so far unused `QueueSummary` model (`models.py:73-109`) or extend it with executor counts.

**2. Running and recent builds in one query** (`client.py`, `builds.py`)
- `get_recent_builds()` already lists all jobs under a path in one `tree=` request (`build_tree_query()`, `flatten_builds()`, `select_builds()`), but its `limit` window applies before the status filter, so a long-running build can fall out (see the comment in `executor.find_waiting_build()`).
- Add a query that returns every running build plus the newest N finished builds for a set of job paths (each repo's `executor_job_path`), in one request: e.g. `get_builds_overview(paths, recent_limit) -> list[BuildInfo]`. Reuse the tree query and flattening; no new HTTP path.
- **Build parameters in the same request:** add `actions[parameters[name,value]]` to the build fields of this query and parse the `LABEL` parameter into a new optional `BuildInfo.label: str | None` (`None` for builds without it, e.g. manual ones). Dispatch sets `LABEL` = `build_jenkins_label(repo_name, "#<n>", workflow)` when it queues the build (`coordinator/core.py`), so a running build that still waits for an agent — no display name yet (`is_unnamed`) — already maps to its issue. The hub (F2) maps builds by `label`, falling back to the display name. Verify in analysis on a real waiting build that the parameters action is present before the agent is allocated; if not, waiting builds show only in F2's footer. Other callers of `build_tree_query` keep today's fields.

**3. Label-from-log parser moved down** (`jenkins_tools/watch_labels.py` → new `jenkins_operations/console_log.py`, name to settle)
- Move: `LogMatch`, `LOG_PATTERNS`, `IGNORED`, `SECTION_START`, `SECTION_END`, `_TS`, `_SEP`, `BUILD_NAME`, `command_section()`, `scan_log()`, `label_change()`, `new_label()`, `watch_log_filename()`.
- Also move the build-name helpers the hub needs (F2, F10), so the hub never imports a `jenkins_tools` module that reaches `argparse` (`watch_issues → watch_since → watch_output → argparse`; {{G0}}'s `argparse_free_logic` counts indirect imports): `GROUP_NAME` (`watch_since.py`), `issue_pattern()` and `changed_builds()` (`watch_issues.py`), `list_line()` (`watch_output.py`). Nothing moved may import `argparse`, `config`, `workflow_utils` or `mcp_workspace_github`; split a helper if it does. `jenkins_tools` re-imports them from their new home.
- Move `_log_label()` from `jenkins_tools/watch_since.py` as public `log_label(text) -> str | None` (section → scan → last change → new label).
- Also move the pure pieces F2 reuses: `build_end()`, `IssueRead` and `current_status()` (`watch_labels.py`; log label vs. issue read by `updated_at` and build end), and one build-name parser returning repo, issue and step from `LABEL` or display name (the logic of `GROUP_NAME` + `BUILD_NAME` that `entry_of` uses today).
- `LABEL_CHANGE` lives in `workflow_utils/label_transitions.py`, which `jenkins_operations` must not import (layer above; tach `depends_on` is `utils` only). Move the regex into `jenkins_operations` and re-export it from `label_transitions` (adds `workflow_utils → jenkins_operations` to tach), or put it in a module both may import. Keep the comment that ties it to its two emitters (`update_workflow_label()`, `cli/commands/set_status.py`).
- Stays in `jenkins_tools`: `inspect_log()` (prints), `Labels`, `load_labels()`, `decide()`, `next_commands()`, `timeout_result()`, the GitHub read (`read_issues()`, `GitHubCheck`, `github_setup()`). They need `config`, `workflow_utils` or `mcp_workspace_github`.

**4. Console-log cache** (new, `jenkins_operations/log_cache.py`)
- There is no cache today: `inspect_log()` saves a timestamped snapshot into the watch's `--output` folder on every inspection, and `watch_since.look_back()` / `download_logs` fetch with `client.get_console_output()` each time.
- Add a cache keyed by job path + build number in the user app data folder (`mcp_coder.utils.user_app_data.get_user_app_data_dir`): a finished build's log is downloaded once and read from disk afterwards; a running build is always fetched and never cached. Byte-exact via `log_files.save_log()`. Size cap or age-based cleanup (settle in analysis).
- Jenkins watch uses it for finished builds (`inspect_log()`, `look_back()`); its own `--output` log files and printed lines stay as they are (`/jenkins_watch` reads them).

**Callers to repoint:** `jenkins_tools/watch.py`, `watch_cli.py`, `watch_since.py`, `watch_labels.py`; tests `tests/jenkins_tools/test_watch_labels.py` (parser cases move to `tests/jenkins_operations/`), `test_watch_since.py`, `test_watch.py`.

## Contracts

- `.importlinter` `jenkins_independence`: `jenkins_operations` must not import `mcp_workspace_git` / `mcp_workspace_github`. The moved parser and the cache are pure text / file code and keep that.
- `tach.toml` `mcp_coder.jenkins_operations` depends on `mcp_coder.utils` only; nothing from `config` or `workflow_utils` may follow the move. **Shared file:** {{G0}} also edits `tach.toml` (hub module, `workflows` entries); separate hunks, the second to merge rebases. Update the module comments in `tach.toml` (`jenkins_tools`: "Jenkins API logic stays in jenkins_operations") if the wording no longer fits.

## Requirements covered

- **R-32** (data) busy / total executors and queue length.
- **R-33** Jenkins-watch logic and its console-log cache; finished logs downloaded once.
- **R-74** one request for all running and recent builds.
- **R-71** (data) the new status from a finished build's log, without GitHub.
- **N-02** Jenkins carries the fast polling.

## Out of scope

- Jenkins column, footer, CPU, refresh on build finish, mismatch warning: F2 (D-05). F2 also adds the label / Jenkins rule function to `jenkins_operations`; F15 switches Jenkins watch to it.
- Issue history timeline of builds: F10.
- Any change to the watcher's rules, `RESULT:` lines or CLI.

## Acceptance criteria

- [ ] `get_executor_summary()` returns busy, total, queued and each queue item's `LABEL` from as few requests as Jenkins allows (one if possible); unit tests with a mocked client.
- [ ] The running+recent query returns every running build of the given jobs, however old, plus the newest N finished ones, from one request, each with `label` from its `LABEL` parameter (also an unnamed waiting build); unit tests on `flatten_builds`-style fixtures.
- [ ] Parser functions, `log_label()`, `build_end()`, `current_status()`, the build-name parser and helpers (`GROUP_NAME`, `issue_pattern`, `changed_builds`, `list_line`) live in `jenkins_operations` with their tests; `jenkins_tools` imports them from there; no copy left behind; none of them reaches `argparse`.
- [ ] A finished build's log is fetched from Jenkins once; a second read comes from the cache; a running build is never cached.
- [ ] `tools/jenkins_watch.py` behaves as before: existing `tests/jenkins_tools/` tests pass unchanged except for import paths.
- [ ] lint-imports (incl. `jenkins_independence`) and tach pass; pylint, mypy, pytest (fast set) pass.

## Decisions

- D-16 (decided): Jenkins updates by polling.
- D-08 (decided): Jenkins poll interval fixed in code (F2 sets it).
- To settle in analysis: module names; where `LABEL_CHANGE` lives; cache location and cleanup.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-30..R-33, R-71, R-74), docs/hub/architecture.md (§2 table rows `jenkins_tools` / `jenkins_operations`, §4 Pollers, §5 Persistence).
- Epic {{EPIC}}; depends on nothing; blocks {{F2}}.
- Docs: `docs/repository-setup/jenkins.md` (Executor display name, section markers).
