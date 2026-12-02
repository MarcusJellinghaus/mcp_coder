# Step 5 — Launchers and docs name `/epic_run`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly. Use MCP
> tools only. One line per edit; don't restate the skill. `tests/icoder/test_repo_agents.py`
> and the deployed-text tests guard the agent files. Run the checks listed in the summary,
> then make one commit.

## WHERE / WHAT

### Agents: `description:` frontmatter only

| File | New wording |
|---|---|
| `.claude/agents/issue-analyst.md` | `… Launched by the issue-analysis supervisor skill (also from /epic_run), once per round.` |
| `.claude/agents/issue-updater.md` | `… Launched by the issue-analysis supervisor skill (also from /epic_run) after the content has been agreed.` |
| `.claude/agents/issue-approver.md` | `… Launched by the issue-analysis supervisor skill (also from /epic_run) once no open questions remain.` |
| `.claude/agents/commit-pusher.md` | `… Launched by the implementation-review and plan-review supervisor skills and /epic_run after they have verified scope.` |

### `docs/repository-setup/agent-permissions.md`

"Agents in this repo" table, "Launched by" column: append `, epic_run` for `issue-analyst`,
`commit-pusher`, `issue-updater` and `issue-approver`.

### `docs/repository-setup/claude-code.md`

- "Meta" table: a new row
  `| /epic_run | Work through an epic's sub-issues in one session: analysis, human steps, Jenkins watching; you review and merge |`.
- `.claude/agents/` list: add `/epic_run` to the launching skills of `issue-analyst.md`,
  `issue-updater.md` / `issue-approver.md` and `commit-pusher.md`.

### `docs/repository-setup/README.md`

`issue-analyst.md` row: `Launched by /issue_analyse_supervisor and /epic_run`. This is the
only row that says "Launched by".

### `docs/processes-prompts/claude_cheat_sheet.md`

- "General" group, after `/jenkins_watch`: a new row
  `| /epic_run <epic> | Work through an epic's sub-issues in strict order: early analysis, human steps, Jenkins watching, follow-up after each merge; stops for reviews, merges and failures |`.
- The user-only sentence stays unchanged: it lists only the model-invocable exceptions.

### `docs/processes-prompts/development-process.md`

After the `/issue_analyse_supervisor` paragraph, one line: `/epic_run <epic>` runs an epic's
sub-issues in one session, in sub-issue order, and stops for plan and code review approval,
merges and failures (see the [cheat sheet](claude_cheat_sheet.md)).

### `docs/repository-setup/claude-permissions/tool-inventory.md`

- The "Bash only as last resort" sentence: "turn-scoped `rebase` / `implement_direct` /
  `jenkins_watch` / `epic_run` skill grants".
- `mcp-coder gh-tool set-status *` row, "Where": add `epic_run`.
- "Bash left" row `git rebase/add/rm/restore/stash/checkout --ours/--theirs`, "Pre-approved
  by": `` `rebase` skill; `epic_run` skill (`git rebase` only) ``.
- `tools/jenkins_watch.sh` and `tools/jenkins_watch_follow.sh` rows: `` `settings.local.json`, `jenkins_watch` and `epic_run` skills ``.

### `docs/repository-setup/internal.md`

`tools/jenkins_watch.py` row: append to its description cell:
`` List-mode rules for `/epic_run`: `.claude/skills/epic_run/watch_list_mode.md` — update it with list-mode changes. ``

## HOW

- Use `edit_file`; read each target line first, since the wording must match exactly.
- Leave the agent bodies, tools and hooks unchanged in this step.

## ALGORITHM

None.

## DATA

None.

## Precondition

Steps 1–4 are committed (`.claude/skills/epic_run/SKILL.md` exists). Otherwise write one line
to `pr_info/.blocked.txt` and stop.

## Commit

`docs: name /epic_run in agent launchers, skill lists and permissions`
