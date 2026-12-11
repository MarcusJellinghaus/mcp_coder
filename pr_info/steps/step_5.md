# Step 5 — Docs for `epic-run-operator` and the script hook

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only.
> Docs only: the full explanation lives in `agent-permissions.md`; every other file gets a
> one-line edit or a link there. Run mypy, ruff and the targeted pytest (unit-marker filter
> from CLAUDE.md, `extra_args=["tests/docs", "tests/icoder/test_repo_agents.py"]`), format,
> commit once.

Precondition: `.claude/agents/epic-run-operator.md` exists and `.claude/skills/epic_run/SKILL.md`
names `epic-run-operator`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE / WHAT

### `docs/repository-setup/agent-permissions.md` (the one full explanation)

- **Agents table:** new row
  `| epic-run-operator | epic_run | Bash (merge-pr only), git_branch, git_branch_delete, github_issue_set_status | script allow | none — one operation per launch prompt | – |`.
- Line under the table: "Inline allow = … matcher = the agent's GitHub / git write tools" →
  add "Script allow = a hook script deciding per call (`epic-run-operator`); matcher = its
  extra tools, `Bash` included."
- "None has `Bash`, …" → "None has `Skill` or `permissionMode`; only `epic-run-operator` has
  `Bash`, and its hook allows a single command."
- "each of the three privileged agents reads its skill's `SKILL.md`" → "each of
  `commit-pusher`, `issue-updater`, `issue-approver` reads …" (the operator follows no skill).
- **The allow hook:** after "No script, nothing extra to deploy …" add a sub-paragraph
  **Script hook (`epic-run-operator`)**: matcher = its four extras; command
  `"${CLAUDE_PROJECT_DIR}/.venv/Scripts/python.exe" "${CLAUDE_PROJECT_DIR}/tools/hooks/epic_run_operator_allow.py"`
  (single-quoted YAML); allows the three MCP tools, and Bash only for
  `re.fullmatch(r"mcp-coder gh-tool merge-pr ([0-9]+) > \.scratch/merge_pr_\1\.log 2>&1")`
  (why `fullmatch` / `[0-9]` / `\1`); anything else → no decision (prompts; denied in a
  background agent). Why the redirect: a background task's completion notice gives the agent
  only the exit code, so it reads the result from the log with `read_file` (live test,
  #1724). Why an agent and not the skill
  grant: the skill grant ends at the user's reply, an epic run spans many. Reads stdin as UTF-8
  bytes; input fields `tool_name` / `tool_input.command` per Claude Code's hooks reference.
  Unit-tested in `tests/tools/hooks/test_epic_run_operator_allow.py`.
- **What the hook does not do:**
  - "**Edits take a restart.**" → add: "The hook **script** is the exception: it is
    live-editable through MCP and applies on its next call; CI's `WATCH_LIST` flags changes
    under `tools/hooks/`."
  - "**`Bash` would be all-or-nothing.**" → reword: `tools:` can't narrow `Bash`; only a
    script hook can. `epic-run-operator` relies on it; agents with an inline allow have no
    `Bash`.
  - New bullet: **The status hook allows any status on any repo.** The transition limits
    (`from_status`, the one named transition) are launch-prompt instructions.
- **The status tool's own guard:** add: "`epic-run-operator` passes the launch prompt's
  `from_status`; one exception — `status-99:merged` after `/epic_run`'s own merge, unguarded,
  after `github_pr_view` confirms the merge."
- **Deployment:** "The allow hooks of the privileged agents run only once the folder is
  trusted." → add: "`init` also deploys `epic-run-operator`, but its hook script lives in
  `tools/hooks/` of mcp-coder only: elsewhere its tools prompt. The agent is mcp-coder-only,
  as `/epic_run` is."

### `docs/repository-setup/claude-code.md`

Agent list (lines ~94–99): add
`- epic-run-operator.md — runs /epic_run's merge, branch switch / delete and status writes (mcp-coder repository only; its hook script is in tools/hooks/)`.

### `docs/repository-setup/README.md`

Agents table: new row after `issue-approver`:
`| .claude/agents/epic-run-operator.md | I | No | Yes | Launched by /epic_run; mcp-coder only — its hook script is in tools/hooks/ of this repo. The hook allows git_branch, git_branch_delete, github_issue_set_status and Bash only for mcp-coder gh-tool merge-pr <N> redirected to .scratch/merge_pr_<N>.log, in a trusted folder |`.

Tools table: new row next to the existing mcp-coder-only `tools/` rows (`tools/mlflow/*`,
`tools/safe_delete_folder.py`):

```
| `tools/hooks/epic_run_operator_allow.py` | I | — | — | mcp-coder repo only; allow hook of the epic-run-operator agent |
```

### `docs/repository-setup/claude-permissions/design-concept.md`

- §1.1 **R8**: append "Exception: `/epic_run` sets `status-99:merged` after its own merge
  without `from_status` (PR-health may have relabelled the issue), through
  `epic-run-operator` after `github_pr_view` confirms the merge."
- §2 sentence "`mcp-coder gh-tool merge-pr` is not in `settings.local.json` on purpose:
  `/epic_run` grants it through `allowed-tools`, …" → "… `/epic_run` runs it through the
  `epic-run-operator` agent, whose hook allows exactly `merge-pr <N>` redirected to its log
  file, so merging stays out of
  the bots' sessions."
- §3 row "3 agent": "inline one-liner returning `allow` for its extras" → "inline one-liner,
  or a hook script where the decision depends on the input (`epic-run-operator`: one Bash
  command), returning `allow` for its extras".
- §3.1 new row: `| 3 agent | the hook script (tools/hooks/) is MCP-editable and applies on its next call, no restart; the status hook allows any status on any repo — transition limits are prompt instructions | CI WATCH_LIST flags tools/hooks/ |`.

### `docs/repository-setup/claude-permissions/tool-inventory.md`

- §1 row `git_branch`: `A` = `S` → `H` (step 4 removes it from `epic_run`'s `allowed-tools`,
  the only skill that granted it).
- §1 row `git_branch_delete`: `A` = `–` → `H`.
- §6 row `mcp-coder gh-tool set-status *`: add `epic-run-operator` to the "used by" list.
- §6 row `mcp-coder gh-tool merge-pr *`: "`epic_run` skill only (`allowed-tools`)" →
  "`epic-run-operator` agent only (hook script allows exactly `merge-pr <N>` redirected to
  `.scratch/merge_pr_<N>.log`)" — keep
  "deliberately not in `settings.local.json`, …".

### `docs/repository-setup/claude-permissions/how-it-works.md`

§7 row **Input**: "`agent_id`, `agent_type`, `permission_mode` → can scope per agent (tested)"
→ append "; `tool_name`, `tool_input` (e.g. `tool_input.command` for Bash) per the hooks docs,
live-tested with `epic-run-operator`". Add one line: a background Bash task's completion
notice gives the agent only the exit code and an output-file path outside the project — the
output itself must go to a file the agent can read (live-tested, #1724); `TaskStop` on an
agent ends its background command's whole process chain (live-tested).

### `.claude/CLAUDE.md` — "Privileged agents" paragraph

- "`commit-pusher`, `issue-updater` and `issue-approver` each carry …" → add
  `epic-run-operator` and "— `Bash` (only `mcp-coder gh-tool merge-pr <N>`, redirected to its
  log file), `git_branch`,
  `git_branch_delete` and `github_issue_set_status` for `epic-run-operator` (a hook script)".
- "None of the three has `Bash`." → "Only `epic-run-operator` has `Bash`, limited by its hook
  script to one command."

## Done when

`tests/docs` and `test_repo_agents.py` pass; mypy and ruff clean; one commit:
`docs(epic_run): document epic-run-operator and its script hook`.
