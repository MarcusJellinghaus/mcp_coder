# Summary — #1724 fix(epic_run): merge-pr and the other skill grants prompt after the first reply

Part of epic #1719.

## Problem

`/epic_run` grants `merge-pr`, `git_branch` and `github_issue_set_status` through its skill
`allowed-tools`. That grant clears at the user's next message, so from the first reply on of a
long epic run every one of these calls prompts. `git_branch_delete` prompts even in the first
turn (in neither the allow list nor `allowed-tools`).

## Architectural / design changes

- **New privileged agent `epic-run-operator`** (`.claude/agents/epic-run-operator.md`), the
  fourth hooked agent next to `commit-pusher`, `issue-updater`, `issue-approver`. A frontmatter
  `PreToolUse` hook grants for every launch, whatever the turn — unlike a skill grant.
  - Tools: `Bash`, `git_branch`, `git_branch_delete`, `github_issue_set_status`,
    `github_pr_view` (read, already allow-listed).
  - Hook matcher = exactly the four extras (not `github_pr_view`).
  - **Pure executor:** one operation per launch, named by the launch prompt — `merge <N>`,
    `switch <branch>` (with or without update), `delete <branch>`, or `status` (number,
    status, `from_status`, `reference_name`). The transition rules stay in
    `epic_run/SKILL.md`; the operator's only own check: `status-99:merged` without
    `from_status` only after `github_pr_view` shows the PR merged.
- **First script hook** (`tools/hooks/epic_run_operator_allow.py`, new folder). The existing
  agents use an inline `echo` allow; this one must look at the Bash command, so it is a small
  Python script branching on `tool_name`:
  - allow `git_branch`, `git_branch_delete`, `github_issue_set_status`;
  - allow `Bash` only when `re.fullmatch(r"mcp-coder gh-tool merge-pr [0-9]+", command)`;
  - anything else → no output, exit 0 → no decision (prompts; denied in a background agent).
  - Invoked as `"${CLAUDE_PROJECT_DIR}/.venv/Scripts/python.exe" "${CLAUDE_PROJECT_DIR}/tools/hooks/epic_run_operator_allow.py"`.
  - Live-editable through MCP, takes effect on its next call → `/tools/hooks/` joins CI's
    `WATCH_LIST`.
- **`/epic_run` delegates** every branch switch / delete (incl. base-branch fast-forward),
  `merge-pr` and its own status writes to the operator; `merge-pr` runs in a **background**
  operator launch (inside it, `merge-pr` itself runs with `run_in_background`). A withdrawn
  merge: `TaskStop` the operator, then always `github_pr_view`. Clear-cut 04→05 / 07→08 go
  through `issue-approver` (new route; its `issue_approve/SKILL.md` already has those rows).
  Frontmatter `allowed-tools` keeps only the two watcher entries and `TaskStop`.
- **Unchanged:** `.claude/settings.local.json` (git writes stay off it; `TaskStop` is added
  by hand after merge — protected file), `merge-pr` itself, `pr_comment_triage`'s writes.

## Live-test gate

Acceptance 1 needs an interactive session restarted on the branch (agent frontmatter loads
only after a restart). It runs after step 2 and before step 3. The user records the outcome
as a comment on issue #1724 (see step 3's precondition) with exactly one of these lines:

| Line | Meaning |
|---|---|
| `live test: background-ok` | all three checks passed: (a) no prompt after several user replies, (b) the result line and the exit-2 log line reach the agent, (c) `TaskStop` ends the `merge-pr` process |
| `live test: redirect-fallback` | (a) and (c) passed, (b) failed → switch to the redirect fallback (plan update first) |
| `live test: stop-failed` | (c) failed → stop the run and report it; never recorded as `background-ok` or `redirect-fallback` |
| `live test: failed` | the background run inside the agent does not work → stop and report |

A temporary widening of the hook regex for a slow stub command is done by hand during the
test and never committed.

Sequencing: the implement workflow usually runs step 3 right after step 2, before the live
test can happen, so step 3 writes `pr_info/.blocked.txt` (→ `status-06f-blocked`). To
resume: run the live test, record the comment above, then reset the issue to
`status-05:plan-ready`.

## Files

| Action | Path |
|---|---|
| create | `tools/hooks/epic_run_operator_allow.py` |
| create | `tests/tools/hooks/__init__.py` |
| create | `tests/tools/hooks/test_epic_run_operator_allow.py` |
| modify | `.github/workflows/ci.yml` (`WATCH_LIST`) |
| create | `.claude/agents/epic-run-operator.md` |
| modify | `tests/icoder/test_repo_agents.py` |
| modify | `.claude/skills/epic_run/SKILL.md` |
| modify | `.claude/skills/epic_run/watch_list_mode.md` (status-99 after a watcher-reported merge) |
| modify | `tests/icoder/test_repo_skills.py` |
| modify | `docs/repository-setup/agent-permissions.md` |
| modify | `docs/repository-setup/claude-code.md` |
| modify | `docs/repository-setup/README.md` |
| modify | `docs/repository-setup/claude-permissions/design-concept.md` |
| modify | `docs/repository-setup/claude-permissions/tool-inventory.md` |
| modify | `docs/repository-setup/claude-permissions/how-it-works.md` |
| modify | `.claude/CLAUDE.md` ("Privileged agents" paragraph) |

New folder: `tools/hooks/` (no `__init__.py`; tests load the script by file path).

## Steps

1. Hook script + unit tests + `WATCH_LIST` entry.
2. `epic-run-operator` agent + `test_repo_agents.py`.
3. `/epic_run` switch-over + `test_repo_skills.py` (gated on the live test).
4. Docs.

## After merge (user, by hand)

1. Add `"TaskStop"` to the allow list in `.claude/settings.local.json`.
2. Restart the Claude session so the new agent's hook loads.
