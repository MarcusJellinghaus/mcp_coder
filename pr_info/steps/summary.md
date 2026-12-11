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
  - allow `Bash` only when
    `re.fullmatch(r"mcp-coder gh-tool merge-pr ([0-9]+) > \.scratch/merge_pr_\1\.log 2>&1", command)`
    (redirect form, step 3; step 1 committed the bare form);
  - anything else → no output, exit 0 → no decision (prompts; denied in a background agent).
  - Invoked as `"${CLAUDE_PROJECT_DIR}/.venv/Scripts/python.exe" "${CLAUDE_PROJECT_DIR}/tools/hooks/epic_run_operator_allow.py"`.
  - Live-editable through MCP, takes effect on its next call → `/tools/hooks/` joins CI's
    `WATCH_LIST`.
- **`/epic_run` delegates** every branch switch / delete (incl. base-branch fast-forward),
  `merge-pr` and its own status writes to the operator; `merge-pr` runs in a **background**
  operator launch (inside it, `merge-pr` itself runs with `run_in_background`, output
  redirected to `.scratch/merge_pr_<N>.log`, which the operator reads with `read_file`
  — an allow-listed tool, not an extra). A withdrawn
  merge: `TaskStop` the operator, then always `github_pr_view`. Clear-cut 04→05 / 07→08 go
  through `issue-approver` (new route; its `issue_approve/SKILL.md` already has those rows).
  Frontmatter `allowed-tools` keeps only the two watcher entries and `TaskStop`.
- **Unchanged:** `.claude/settings.local.json` (git writes stay off it; `TaskStop` is added
  by hand after merge — protected file), `merge-pr` itself, `pr_comment_triage`'s writes.

## Live-test outcome

Done after step 2, recorded on issue #1724 as `live test: redirect-fallback`:

- (a) no prompt: passed — the background operator ran `merge-pr` without a prompt.
- (b) result line reaches the agent: **failed** — a background task's completion notice
  carries only the exit code and an output-file path outside the project.
- (c) `TaskStop` ends the process: passed — the whole chain (bash → venv launcher → Python)
  was gone within 10 s.

→ Step 3 switches to the redirect form. In (a) the operator launched the command twice, so the
agent text now demands exactly one Bash call. No further live test; nothing gates a step.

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
3. Redirect fallback: hook regex + tests, agent `merge <N>` reads the log.
4. `/epic_run` switch-over + `test_repo_skills.py`.
5. Docs.

## After merge (user, by hand)

1. Add `"TaskStop"` to the allow list in `.claude/settings.local.json`.
2. Restart the Claude session so the new agent's hook loads.
