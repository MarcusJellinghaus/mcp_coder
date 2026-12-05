<!--
title: Move vscodeclaude launch and status orchestration from cli into workflows/vscodeclaude
repo: MarcusJellinghaus/mcp_coder
labels: [refactor, vscodeclaude, Workflows]
step: G2
depends_on: []
blocks: [H1a]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step G2).

## Purpose

`workflows/vscodeclaude` already holds detect → assess → decide, but the code that strings it together — issue-cache building per repo, the cleanup → restart → apply → launch cycle, and the data gathering for `status` — lives in `cli/commands/coordinator/commands_vscodeclaude.py`. The hub can't import `cli`. After this issue the hub core ({{H1a}}) gets the status data and Launch interactive ({{F1}}) runs the launch cycle with the same calls the CLI makes, and `execute_coordinator_vscodeclaude` / `_status` are thin wrappers in the implement pattern (D-24). No behaviour change: same sessions launched / restarted / cleaned, same output lines, same exit codes.

## Scope

New module `src/mcp_coder/workflows/vscodeclaude/orchestration.py` (name open, see Decisions). Moves from `commands_vscodeclaude.py`:

| Today (cli) | After (workflows/vscodeclaude) |
|---|---|
| `_get_repo_full_name_from_url` | public helper, logic unchanged (RepoIdentifier first, string fallback, `""` on failure) |
| `_build_cached_issues_by_repo(repo_names, sessions)` | public `build_cached_issues_by_repo(...)`; returns `(cached_issues_by_repo, failed_repos)` as today |
| `_rate_limit_or_raise` | moves with its callers |
| body of `execute_coordinator_vscodeclaude` after config load: load sessions, cache + `build_assessments` (offline fallback on rate limit), `cleanup_stale_sessions` (`dry_run = not cleanup`), `restart_closed_sessions`, `apply_assessments(write_audit=True)`, per-repo launch | `run_launch_cycle(repo_names, vscodeclaude_config, *, max_sessions, cleanup, repo_filter, skip_github_install, enabled_repos=None, cached_issues_by_repo=None) -> LaunchCycleResult` |
| `_launch_for_repos(args, …)` | takes `repo_filter` and `skip_github_install` instead of `argparse.Namespace` |
| `_log_started_sessions` | with the summary lines (see Decisions) |
| status data in `execute_coordinator_vscodeclaude_status`: cache, `build_assessments`, `build_eligible_issues_with_branch_check`, `find_untrusted_launch_keys` | `collect_status(repo_names, sessions, *, repo_filter) -> StatusData` (assessments, cache, eligible issues, issues without branch, untrusted keys); the `--explain` path needs only the first two, so it keeps skipping the branch-check traversal |
| `_handle_intervention_mode(args, …)` after the `--repo` check: repo config, issue and branch lookup, warning banner, `prepare_and_launch_session(is_intervention=True)` | `run_intervention(repo_name, issue_number, vscodeclaude_config, *, skip_github_install) -> int` (or a result the CLI maps) |

- `LaunchCycleResult` carries what the CLI prints today: restarted sessions, started sessions, current count vs. `max_sessions`, active folders for the capacity line, the rate limit that stopped the cycle (if any), and whether no repos were configured. It also carries `outcomes: list[LaunchOutcome]` (repo, issue, `started` / `restarted` / `deleted` / `skipped`, reason) for the hub's per-issue log lines and why-lines ({{F1}}).
- Hub parameters ({{F1}}; the CLI passes `None` for both, no behaviour change): `cached_issues_by_repo` given → no cache build, the cycle uses it; `enabled_repos` given → cleanup, restart and launch touch only sessions and issues of those repos. `current_count` for `max_sessions` still counts the active sessions of **all** repos, so a disabled repo's sessions keep their share of the limit.
- `build_assessments(sessions, cached_issues_by_repo, *, fetch_missing=True, decision_log_level=logging.INFO)` (`assessment.py`):
  - With `fetch_missing=False`, a session issue missing from the cache gets **unknown** issue facts instead of `_fetch_issue_individually` (a GitHub call plus a cache write). Unknown is a third state, not the all-clear default (which reads as eligible): `IssueFacts | None` (or an explicit `unknown` flag, settle in analysis), and `decide` returns `SKIP` with reason "issue facts unknown" — never restart, delete or keep-active on unknown facts. This also covers an empty or missing `cached_issues_by_repo`: today `if cached_issues_by_repo:` falls back to the all-clear default there (`assessment.py:389-408`); with `fetch_missing=False` that branch gives unknown facts too (e.g. the hub before its first issue poll).
  - `decision_log_level`: level of the per-session decision line of `_log_assessment` (INFO today). The hub's `sessions` source ({{H1a}}) passes DEBUG, since it assesses every 10 s.
  - The hub uses `fetch_missing=False`; the CLI keeps today's defaults for both.
- **Strict sessions loader** (`sessions.py`), for the hub's `sessions` source: `load_sessions_strict() -> VSCodeClaudeSessionStore` (name open) raises on an OS or JSON error instead of returning an empty store as `load_sessions` does (`save_sessions` writes non-atomically, so a read during a CLI write can fail). A missing file still means no sessions. `load_sessions` keeps its behaviour for the CLI. The hub groups the sessions per issue as a tuple, so two sessions for one issue stay visible ([data-model.md](../data-model.md) §4.8).
- Keep today's order inside the cycle: cleanup, restart and `apply_assessments` run before the "No repositories configured" check and before launching; a rate limit skips later GitHub phases but not the disk-only ones.
- **Row rules out of `display_status_table`** (`status.py`): extract the pure part into `status_rows(sessions, assessments, eligible_issues, issues_without_branch, untrusted_keys, to_be_deleted, *, repo_filter) -> list[StatusRow]` (which sessions and eligible issues are listed — skipping `.to_be_deleted` folders and closed issues without folder or live session — and each row's action: decided session action / Create and start / Needs branch / awaiting merge / untrusted review-only). `display_status_table` renders its result unchanged; the hub (H1a) uses the same function.
- Export the new public names from `workflows/vscodeclaude/__init__.py`.

**Stays in `commands_vscodeclaude.py` — implement pattern (D-24, `cli/commands/implement.py`):** each `execute_*` only resolves args and config to plain values, makes one call into `workflows/vscodeclaude`, and maps the result to an exit code. That leaves: argparse handling, `log_command_startup`, `create_default_config`, `load_vscodeclaude_config`, `max_sessions` from `--max-sessions` or config, repo names from `load_config()`, the `--intervene requires --repo` check, exit-code mapping, and the `render_explain` / `display_status_table` calls on `collect_status`'s result. Nothing moved may import `argparse` ({{G0}}'s `argparse_free_logic`, D-25).

**Name clash:** `session_restart.py` already has a private `_build_cached_issues_by_repo(sessions)` (sessions-only, fallback inside `restart_closed_sessions`). Different semantics — keep both, give the moved one a distinct public name; merging them is not part of this issue.

**Architecture config:** none. `workflows` may already import `mcp_workspace_github`, `utils` (`repo_config`, `user_config`), `workflow_utils` (`rate_limit`); `cli` may import `workflows`.

**Tests:** retarget patches only; existing tests pass without assertion changes; tests of moved helpers move to `tests/workflows/vscodeclaude/`. The analysis lists the patch targets (watch for silent no-op patches on names the CLI still imports, and the autouse `_no_untrusted_launch_keys` in the shared conftest). Keep the order of `OUTPUT` lines.

**Shared files with {{G1}} (parallel work):** G2 owns `cli/commands/coordinator/commands_vscodeclaude.py`, `workflows/vscodeclaude/**`, `tests/cli/commands/coordinator/test_vscodeclaude_*.py`, `tests/workflows/vscodeclaude/**`. It does not touch `cli/commands/coordinator/__init__.py` (the `execute_coordinator_vscodeclaude*` names stay). Shared with G1: `tests/cli/commands/coordinator/conftest.py` (G2 edits `_no_untrusted_launch_keys` only) and `vulture_whitelist.py` — separate hunks; the second to merge rebases.

## Requirements covered

- R-62 (prerequisite): Launch interactive runs the same launch + cleanup cycle as the CLI.
- R-15, R-01 (prerequisite): the status board reads assessments and eligible issues without `cli`.
- N-03: decision logic UI-free and unit-tested.

## Out of scope

- Coordinator dispatch → {{G1}}.
- Hub status rules → {{H1a}}, window → {{H1b}}; launch toggles and timer → {{F1}}.
- `display_status_table`'s printing (stays where it is until P1 removes `vscodeclaude status`; only its row rules move into `status_rows`).
- Merging the two cache builders; changes to `process_eligible_issues`, `restart_closed_sessions`, `cleanup_stale_sessions` beyond reporting their per-issue outcomes.

## Acceptance criteria

- [ ] `commands_vscodeclaude.py` calls `run_launch_cycle` and `collect_status`; it imports none of `build_assessments`, `apply_assessments`, `cleanup_stale_sessions`, `restart_closed_sessions`, `process_eligible_issues`, `get_all_cached_issues`.
- [ ] No workflow function takes an `argparse.Namespace`; nothing under `workflows/vscodeclaude/` imports `argparse`.
- [ ] `execute_coordinator_vscodeclaude` and `execute_coordinator_vscodeclaude_status` each resolve args and make one call (`run_launch_cycle`, `run_intervention` or `collect_status`); none calls GitHub, loops over sessions or launches anything itself (D-24).
- [ ] `vscodeclaude launch`, `--cleanup`, `--intervene`, `vscodeclaude status` and `status --explain` print the same lines in the same order with the same exit codes, rate-limit paths included (existing tests pass with retargeted patches only).
- [ ] `status` stays write-free: `collect_status` never calls `apply_assessments`.
- [ ] `display_status_table` prints the rows `status_rows` returns; table output unchanged.
- [ ] Unit tests: `run_launch_cycle` with `cached_issues_by_repo` makes no cache call; with `enabled_repos` leaves other repos' sessions alone while counting them against `max_sessions`; `outcomes` lists each start, restart, delete and skip. `build_assessments(fetch_missing=False)` makes no GitHub call for a missing issue, and its decision is `SKIP` ("issue facts unknown"), never restart or delete — also with an empty `cached_issues_by_repo`; `decision_log_level=logging.DEBUG` emits no INFO decision line. The strict loader raises on a truncated or unreadable sessions file and returns an empty store only when the file is missing.
- [ ] tach, lint-imports, pylint, mypy, pytest, vulture pass.

## Decisions

- D-91 (move orchestration out of `cli`), D-94 (call, don't rewrite), D-24 (thin CLI, implement pattern), D-25 (`argparse` contract).
- Open, settle in analysis: module name (`orchestration.py` vs. `cycle.py`); whether the summary lines (`Restarted:`, `Started N new session(s)`, capacity line) are logged inside the workflow at today's point or by the CLI from `LaunchCycleResult` — whichever keeps the line order with the least code. The hub needs the data either way.

## Dependencies / references

- Read first: docs/hub/requirements.md, docs/hub/architecture.md (§2 Where things go, §3 Core model, §4 Launch toggles).
- Epic {{EPIC}}; depends on nothing; blocks {{H1a}}.
