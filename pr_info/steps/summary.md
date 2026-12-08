# Summary — #1641 `/epic_run`: parallel analysis lanes, unlimited bot work, manager rules from the #1561 run

## Goal

Rewrite the `/epic_run` skill so it no longer runs an epic in strict series. The rules the user set during the #1561 run become the skill's rules: two analysis lanes, no limit on bot work, native blockers as the only dependencies, held sub-issues, fast-forward-only base updates, a per-run merge opt-in, clear-cut hand-offs fixed by the manager, a longer transient list and a Bash log.

This is a prose change: two skill files, five docs, and one test file (a docstring plus one new frontmatter test). No production code changes.

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| Ordering model | Strict series: an "active sub-issue" waits for its predecessor | **Work picker**: walk the epic order and take the first work of the highest kind: (1) a released `status-01b` final round, (2) a human step that blocks the bots, (3) early analysis; a pending branch step overrides the order (no new lane until it ran). Native blockers (`Blocked by:`) are the only dependencies. No predecessor concept |
| Bot work | At most one sub-issue with the bots | Not limited by the manager; capacity is the coordinator's |
| Analysis | Only the next sub-issue is analysed early, unapproved; a full round runs after the predecessor merges | **Lanes**: one `issue_analyse_supervisor` run each, busy from the analyst launch until the approval returns, max 2. Early analysis approves at once (`01b` with an open blocker, else `02`). The final round is the `01b` re-analysis once every open blocker is at `status-99:merged` (normally none is open), run by the manager in a free lane, skipping issues that already have an open session |
| Held sub-issues | — | The user holds and releases them; `hold` / `release` journal lines are read on resume; `held` marker in the status table's `state` column; End lists them |
| Branches | Manager could rebase `main` (`git rebase origin/<base>`) | Never rebases. Base update = `git status --branch` check, then `git_branch(name=<base>, update=True)` (fast-forward only), allowed while lanes run. Every switch to an issue branch uses `git_branch(name, update=True)`; a diverged branch is a stop |
| Shared checkout vs lanes | — | Every branch step (any switch off `main`) runs only while no analyst, updater or approver agent runs (a lane parked on a user question doesn't count); a pending branch step blocks every new lane (a released `01b` final round included) until those agents finish and it is done; no new lane while on an issue branch |
| Merge | `merge-pr` at the first `status-10` sighting (this repo); other repos' children → ready-to-merge stop | Opt-in per run (off by default, journal on/off, latest wins, also on resume) gates "Merging"'s When; `merge-self #N` (journal) and opt-in off → ready-to-merge stop, with the readiness state from `check_branch_status(issue=N, ci_timeout=0)` (also the branch / PR source; replaces "PR lookup"); `merge-pr` keeps its own checks and stops. Opt-in withdrawn or `merge-self` named while its `merge-pr` runs → `TaskStop` it (already merged → handled as merged); watcher restarts still never stop it |
| Hand-offs `04` / `07` / failure labels | Always stops | A clear-cut fix (concrete, one or two files, uncontested) is made by the manager through `commit-pusher` and promoted: `04` → `05`, `07` → `17` (or `08` when nothing needs fixing), failure label → retry label. One per issue per hand-off kind |
| Transient failures | Agent offline, 529, network timeout | Adds `claude -p` exit 1 without error text and `git push` "remote rejected (failed)" |
| Logs | Journal only | Plus a per-epic Bash log `.scratch/logs/epic_run/<epic>_bash_commands.md` |
| Permissions | `allowed-tools` grants `Bash(git rebase *)` | Drops it; grants `mcp__mcp-workspace__git_branch` |

Design choices (KISS):
- "Flow" and "Series and dependencies" merge into one "Flow" section. A lane is defined once, there.
- One branch-switch rule (`git_branch(name, update=True)`, which fetches by itself) for every branch step and for the base update; no separate `git fetch`.
- The lane / shared-checkout rule covers every branch step, not only clear-cut fixes (same reason: analysts read the shared checkout).
- One `check_branch_status` call at `status-10` gives the PR and its readiness — for the table and the stop's readiness, not as a merge gate.
- No issue numbers in the skill text (it is deployed to other repos). Merging stays the landed `merge-pr` flow ("Merging"), gated by the run's opt-in and `merge-self`; never improvised with Bash `gh` or API calls. The merge rules live only in "Merging"; Flow, Stops, Status table and Writes without asking point to it.
- Each rule is written once; the "Stops" and "Writes without asking" lists only point to it.
- The only new test pins the frontmatter grants (no `git rebase`, `git_branch` and the `merge-pr` grant present). Prose is not pinned by tests.

## Files modified

| File | Change |
|---|---|
| `tests/icoder/test_repo_skills.py` | Docstring of `test_epic_run_is_user_only`; new `test_epic_run_grants` |
| `.claude/skills/epic_run/SKILL.md` | Frontmatter, intro, Flow, Per sub-issue, Merging (opt-in gate), Stops, Status table, Writes without asking, Logs |
| `.claude/skills/epic_run/watch_list_mode.md` | `your-turn` row: clear-cut exception |
| `docs/processes-prompts/claude_cheat_sheet.md` | `/epic_run` row: epic order instead of "in strict order"; merges only with the run's opt-in |
| `docs/processes-prompts/development-process.md` | `/epic_run` line (`:90`): epic order instead of "in sub-issue order", merges with the opt-in; PR merge row (`:104`): `/epic_run` merges with the opt-in |
| `docs/processes-prompts/processes/10-pr-merge.md` | Actor: `/epic_run` merges with the run's opt-in |
| `docs/repository-setup/claude-code.md` | `/epic_run` row: you review and merge, unless you allow merges for the run |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | Line 18: `git_branch` gets `S`; line 34: `git_branch` guard row names `update=True`; line 134: drop the `epic_run` `git rebase` grant |

No files are created besides these plan files. No folders or modules are created.

## Steps

1. `step_1.md` — skill rewrite (`SKILL.md`, `watch_list_mode.md`) with the frontmatter test.
2. `step_2.md` — docs.

## Constraints for every step

- Deployed prose (`.claude/skills/**`): no Python tool names (`test_init_deployed_neutral.py`, e.g. never "pytest timeout"), and any backticked `docs/…` / `tools/…` path needs "in the mcp-coder repository" on the same line (`test_init_deployed_paths.py`).
- Label names in full: `status-04:plan-review`, `status-05:plan-ready`, `status-07:code-review`, `status-08:ready-pr`, `status-17:code-review-bot`, `status-01b:analysed-awaiting-blocker`, `status-10:pr-created`, `status-99:merged`.
- Out of scope (don't touch): list input / status file (#1557), watcher epic mode and the "Watching" restart rules (#1643), what a re-analysis checks (#1642).
