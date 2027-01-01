# #1587: Remove the vscodeclaude launch / status CLI

The hub becomes the only way to run interactive sessions. `mcp-coder vscodeclaude launch` /
`status`, the code only they used, and their docs go. `workflows/vscodeclaude` stays.
The issue (#1587) is the authority for requirements and decisions.

## Architecture / design changes

- **One front end.** `cli` no longer imports vscodeclaude launch / status code;
  `hub.core` is the only caller of the session orchestration.
- **One path per operation.** The parameters and branches that distinguished the CLI from
  the hub go:
  - The caller owns the issue cache. Nothing in the cycle, the assessment or the
    eligibility check fetches issues itself.
  - `run_launch_cycle` takes the cache, enabled repos, log level and outcome sink as
    required arguments.
  - No dry run: cleanup always acts.
  - No `repo_filter`, no `skip_github_install`.
- **Kept on purpose:** the rate-limit fallback in `run_launch_cycle` (offline assessment,
  disk-only phases, then raise), `status_rows`, `to_explain()`, `run_intervention`.
- **No new modules, classes or abstractions.** The change is deletion plus signature
  simplification.

## Steps

| # | Commit |
|---|---|
| 1 | Port workflow coverage that only exists in tests about to go |
| 2 | Remove the CLI layer |
| 3 | Remove the status table |
| 4 | Remove status / explain data helpers |
| 5 | Require the issue cache for the eligibility check |
| 6 | Remove `skip_github_install` |
| 7 | Remove the CLI-only parts of `run_launch_cycle` |
| 8 | Remove the dry run |
| 9 | Remove single-issue fetching |
| 10 | Docs: `coordinator-vscodeclaude.md` |
| 11 | Docs and docstrings: everything else |

The order matters: 1 before any deletion; 7 before 9 (the cycle's uncached call is the
last user of the fetch default).

## Rules for every step

- Find callers with `find_references`, not vulture (it ignores names in `__all__`).
  The file lists in the steps are the known ones, not a guarantee.
- Tests and `__init__.py` exports of a removed symbol go in the same step.
- Remove the `vulture_whitelist.py` entries that a removal makes obsolete.
- Fix docstrings and comments in the code you touch.

## Files

Paths under `src/mcp_coder/`; `wf/` = `workflows/vscodeclaude/`.

**Created:** none.

**Deleted**
- `cli/commands/coordinator/commands_vscodeclaude.py`
- `tests/cli/commands/coordinator/test_vscodeclaude_{cli,rate_limit,trust}.py`
- `tests/workflows/vscodeclaude/test_explain.py`, `test_next_action.py`,
  `test_status_display_{assessment_consumer,branch_indicators,closed_prefix,delete_actions,scenario,zombie}.py`

**Modified: source**
- `cli/registry.py`
- `wf/`: `__init__.py`, `assessment.py`, `audit.py`, `cleanup.py`, `cycle.py`,
  `eligible_launch.py`, `intervention.py`, `issues.py`, `session_launch.py`,
  `session_setup.py`, `startup_script.py`, `status.py`, `types.py`
- `hub/core/`: `publish.py`, `actions/sessions.py`, `cycles/interactive_launch.py`,
  `cycles/interactive_ops.py`, `sources/issue_cache.py`, `sources/sessions.py`
- `vulture_whitelist.py`

**Modified: tests**
- `tests/workflows/vscodeclaude/`, `tests/hub/`, `tests/cli/`

**Modified: docs**
- `README.md`, `docs/cli-reference.md`, `docs/coordinator-vscodeclaude.md`
- `docs/architecture/architecture.md`, `docs/processes-prompts/development-process.md`
- `docs/repository-setup/github.md`, `docs/configuration/{config,project-config}.md`
- `docs/hub/architecture.md`, `docs/hub/data-model.md`

## Open items for the owner

- **Remove `tabulate` and `types-tabulate` from `pyproject.toml`** after step 3 has run
  (`dependencies` and the `types` extra). The issue wants this in the same commit as
  `display_status_table`, but a step may not change dependencies. Doing it in the plan
  commit would break steps 1–2 in a fresh environment: only `mcp-coder` installs
  `tabulate`, and the code imports it until step 3. Until it is done, deptry reports
  `tabulate` as unused.
- **Delete the local `.bat` loop script** (not in this repo).

## Not changed, noticed while planning

`is_issue_closed` and the `all_cached_issues=None` path of `process_eligible_issues` look
unused in production. Neither is on the issue's list; left alone.
