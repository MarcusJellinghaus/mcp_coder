# Summary: `/epic_run` work order from the ranking; lanes and merge choice from config (#1795)

## Goal

- `/epic_run` picks work in **work order**: the mcp-workspace ranking (`github_subissue_list(epic, order="work")`), not the epic order. The sub-issue that unblocks the most goes first.
- The lane count (`epic_run.lanes`) and the merge choice (`epic_run.merge`: `ask` / `on` / `off`) come from config, read with `mcp-coder config get --json`. `coordinator.executor_capacity` adds "of C" to the epic-mode `waiting` line.

This change is to the skill and its docs, plus one test assertion. There is **no Python source change**.

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| Config | Not read by the skill; "at most two lanes" hard-coded | One `mcp-coder config get --json` call per `/epic_run` invocation (turn-scoped grant `Bash(mcp-coder config get *)`), after reading the journals. Keys used: `epic_run.lanes`, `epic_run.merge`, `coordinator.executor_capacity`. Non-zero exit → defaults (lanes 2, merge `ask`, capacity unknown). |
| Merge choice | Off by default; switched by a user sentence | Defined once in "Merging". The latest journal `merge on\|off` line wins. Without one: config `on` / `off`, or `ask`, which asks one non-blocking question shown with the first status table (merge stays `off` until answered; the answer is journaled as `merge on\|off`). The mid-run sentences and `merge-self` stay as overrides. |
| Work order | Epic order (list order in list mode) | Defined once in "Flow" as **work order**. Epic mode: the ranked open rows of one `order="work"` call per event (`max_results=100`), then other-repo children from the epic text and `add` issues, in their current order. List mode: the list order. The picker's kinds 1–3 still decide first; within a kind, walk the work order. |
| Status table | issue \| state \| status label \| branch / PR | Epic mode adds a `blocks` column (`blocks N`, `critical`, `cycle`) from the same call. The ready-to-merge stop adds "merge first: unblocks #…" from the other rows' `[blocked by #X]` markers. That part is dropped when the markers lack numbers or the result has a `degraded (rate limit)` line. |
| Capacity | `waiting` line without capacity | Epic-mode `waiting` row: `(executor job X of C)` when capacity is set; today's text when unset. |

The skill never computes the order itself; the ranking is the mcp-workspace tool's (live GitHub). The skill reads only these markers: `[blocked by …]`, `[blocks N]`, `[critical]`, `[cycle]`. Rows end at the first line not starting with `#`.

## Files modified

| File | Step | Change |
|---|---|---|
| `tests/icoder/test_repo_skills.py` | 1 | `test_epic_run_grants` asserts the `config get` grant |
| `.claude/skills/epic_run/SKILL.md` | 1, 2 | Frontmatter grant; Start (config); lanes; merge choice (step 1). Work order, picker, `blocks` column, merge-first text (step 2) |
| `.claude/skills/epic_run/watch_list_mode.md` | 1 | Epic-mode `waiting` row: capacity text |
| `docs/processes-prompts/claude_cheat_sheet.md` | 3 | `/epic_run` row wording |
| `docs/processes-prompts/development-process.md` | 3 | `/epic_run` paragraph and PR-merge row wording |
| `docs/processes-prompts/processes/10-pr-merge.md` | 3 | Merge choice wording |
| `docs/repository-setup/claude-code.md` | 3 | `/epic_run` row wording |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | 3 | Turn-scoped grant list; new `mcp-coder config get *` row |

No files are created. Left unchanged on purpose: `docs/configuration/config.md` (it already documents `[epic_run]`), `.claude/agents/epic-run-operator.md`, its hook, `docs/repository-setup/agent-permissions.md`, and `.claude/settings*.json`.

## Steps

1. Config: grant + test, Start bullet, lanes, merge choice, capacity in `watch_list_mode.md`.
2. Work order: definition, picker, Analysis, other-repo children, `blocks` column, merge-first text.
3. Docs.

## PR description (not a commit)

Walk-through of the lane order: a scratch probe (`.scratch/test_probe_1795.py`) calls `mcp_workspace.workflows.work_order.rank_work` and `critical_chain` on a hand-built graph. Paste the order and markers into the PR description, then delete the probe.

## Testing note

The running mcp-workspace server ignores `order="work"` until it is reinstalled, and an old stable `mcp-coder` exits 2 on `config get`, which triggers the fallback. The skill text is verified by review, not by a live run.
