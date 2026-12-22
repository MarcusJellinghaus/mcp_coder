# Step 5 — Docs: hook command, deployed by `init`, what a sibling repo needs

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 5 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_5.md`:
> update the docs that describe the epic-run-operator hook script or say `/epic_run` and the
> agent are mcp-coder-only, and document what a sibling repo needs to run `/epic_run`. Docs
> only; one commit.

## WHERE / WHAT

`docs/repository-setup/agent-permissions.md`:

- Agent table row `epic-run-operator`: "script allow" → "command allow"; the paragraph below
  it: "Script allow = a hook script deciding per call" → "Command allow = the
  `mcp-coder gh-tool epic-run-hook` command deciding per call".
- "Script hook (`epic-run-operator`)" block: rename to "Command hook"; the YAML becomes
  `command: "mcp-coder gh-tool epic-run-hook"`; it runs through the installed mcp-coder,
  so it needs `mcp-coder` on `PATH`. Keep the patterns and their explanation. Tests:
  `tests/cli/commands/test_epic_run_hook.py`. Add: an mcp-coder too old to know the command
  exits 2 with `invalid choice` — the call is blocked, never allowed; exit 1 / 127 is a
  non-blocking error, so normal permission handling applies.
- "Edits take a restart": replace the script exception — the hook logic is the installed
  mcp-coder's, also in the mcp_coder checkout: a change applies only after the tool env is
  updated, not on its next call; CI's `WATCH_LIST` flags
  `src/mcp_coder/cli/commands/epic_run_hook.py`.
- "`tools:` cannot narrow `Bash`": "only a script hook" → "only a hook that decides per call";
  "relies on its script" → "relies on its hook command".
- "Deployment": replace the closing "`init` does not deploy `epic-run-operator` or
  `/epic_run` …" with: `init` deploys both; then a list **"Running `/epic_run` in another
  repo"** with what it needs:
  - allow entries: `TaskStop`, `Bash(mcp-coder watch:*)`, `mcp__mcp-workspace__read_file`,
    `mcp__mcp-workspace__read_reference_file` (the skill reads mcp_coder's docs through it),
    `mcp__mcp-workspace__github_pr_view`, and those of the `issue-analyst` agent;
  - a `[coordinator.repos.*]` section, and Jenkins in the user config;
  - a trusted folder (frontmatter hooks don't run in an untrusted one);
  - current workflow labels, including `status-01b`;
  - token scopes for merging;
  - an mcp-workspace version with the git-write tools;
  - `mcp-coder` on `PATH` (the launchers do this), recent enough to know
    `gh-tool epic-run-hook`;
  - mcp_coder as a reference project (the skill reads its docs through
    `read_reference_file`);
  - default branch `main` (hard-coded in the skill's branch steps).

  Then: a repo that allows `Bash(mcp-coder gh-tool:*)` also allows `merge-pr` in every
  session — narrow it to `Bash(mcp-coder gh-tool checkout-issue-branch:*)`. The settings
  files are protected: the user edits them. `merge-pr` stays out of `settings.local.json`:
  headless bot sessions load the same file. The skill is user-only
  (`disable-model-invocation`), so a repo without the bot workflow gets it without anything
  starting by itself.

`docs/repository-setup/README.md`:

- Row `.claude/agents/epic-run-operator.md`: deployed by `init` (adjust the column that says
  "No"); "its hook script is in `tools/hooks/` of this repo" → "its hook runs
  `mcp-coder gh-tool epic-run-hook`".
- Row `.claude/skills/epic_run/`: deployed by `init`; link to the sibling-repo list in
  `agent-permissions.md#deployment`.
- Delete the row `tools/hooks/epic_run_operator_allow.py`.

`docs/repository-setup/claude-code.md`:

- `/epic_run` row: drop "mcp-coder only; not deployed by `init`".
- `epic-run-operator.md` bullet: "(mcp-coder repository only, not deployed by `init`; its
  hook script is in `tools/hooks/`)" → "(its hook runs `mcp-coder gh-tool epic-run-hook`)".

`docs/repository-setup/claude-permissions/`:

- `design-concept.md`: layer-3 row "inline one-liner, or a hook script where the decision
  depends on the input" → "… or a hook command (`mcp-coder gh-tool epic-run-hook`) …"; the
  risk row "the hook script (`tools/hooks/`) is MCP-editable and applies on its next call, no
  restart" → "the hook command is the installed mcp-coder's: a change applies after the tool
  env is updated"; its mitigation "CI `WATCH_LIST` flags `tools/hooks/`" → "… flags
  `src/mcp_coder/cli/commands/epic_run_hook.py`".
- `tool-inventory.md`, `mcp-coder gh-tool merge-pr *` row: "hook script allows exactly" →
  "its hook command allows exactly".
- `how-it-works.md`, "Hook command" row: keep the tested facts; add that
  `epic-run-operator` now uses a bare `mcp-coder gh-tool epic-run-hook` command hook.

`.claude/CLAUDE.md`, "Privileged agents": "for `epic-run-operator` (a hook script)" → "(the
`mcp-coder gh-tool epic-run-hook` command)"; "limited by its hook script to one command" →
"limited by its hook command to one command".

Final search: no doc or `.claude` file still names `tools/hooks`, `epic_run_operator_allow`,
"hook script" for this agent, or says `/epic_run` / `epic-run-operator` are mcp-coder-only
(`docs/hub/watch-contract.md`'s "mcp-coder repository only" for `tools/jenkins_*.sh` is
correct and stays).

## HOW / ALGORITHM / DATA

None (docs only).

## TESTS

No new tests. `tests/docs/` must pass (links and CLI reference).

Slow / integration tests: none.
