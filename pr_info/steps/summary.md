# Summary — #1975: deploy `/epic_run` and `epic-run-operator` to sibling repos

## Goal

`mcp-coder init` deploys `skills/epic_run/` and `agents/epic-run-operator.md` like every
other skill and agent. A run in a sibling repo works as it does in mcp_coder: merges, branch
switches / deletes and status writes go through `epic-run-operator` without permission
prompts.

## Architectural / design changes

| Before | After |
|---|---|
| The agent's `PreToolUse` hook runs `"${CLAUDE_PROJECT_DIR}/.venv/Scripts/python.exe" "${CLAUDE_PROJECT_DIR}/tools/hooks/epic_run_operator_allow.py"`: Windows only, and the script exists only in this repo | The hook command is a bare `mcp-coder gh-tool epic-run-hook`: no path, no interpreter, no platform difference. `mcp-coder` is already on `PATH` for `/epic_run` (`watch`, `config get`, `merge-pr`) |
| The decision logic is a stand-alone stdlib script in `tools/hooks/` | The same logic, unchanged, in `src/mcp_coder/cli/commands/epic_run_hook.py`, run as an ordinary registry command under `gh-tool` through the normal command pipeline (no early exit in `main()`) |
| `init` skips both files (`MCP_CODER_ONLY` in `init.py`) | The constant, its branch in `_source_files` and its tests are gone; both files deploy and refresh with `--update` |
| CI's `WATCH_LIST` flags `/tools/hooks/` | It flags `/src/mcp_coder/cli/commands/epic_run_hook.py` |
| A checkout edit of the hook script applies on its next call | The installed mcp-coder decides: a checkout edit applies only after the tool env is updated |

Decisions kept exactly as today: the three MCP write tools are allowed; `Bash` is allowed only
for the three `merge-pr` command shapes (`fullmatch`); every other `Bash` payload, a
malformed one included, is denied with a reason; other tools and unreadable input get no
decision; exit code is always 0, and stdout holds only the decision JSON.

Failure modes of the hook command (from the issue, unchanged by this plan):

- Installed mcp-coder too old → argparse exits 2 with `invalid choice: 'epic-run-hook'` →
  the call is blocked, never allowed. New rule in the agent and the skill: that refusal
  means "update the installed mcp-coder", then stop.
- Exit 1 / 127 (incomplete install, command missing) → non-blocking error; normal permission
  handling applies.

Files the skill points to but `init` does not deploy (`docs/hub/watch-contract.md`,
`docs/processes-prompts/processes/failure-handling.md`, `src/mcp_coder/config/labels.json`)
are read outside the mcp_coder checkout through `read_reference_file` from the mcp_coder
reference project; that reference project becomes a documented requirement.

## Command name

`mcp-coder gh-tool epic-run-hook` — registry entry `"gh-tool epic-run-hook"`, module
`epic_run_hook.py`, handler `execute_epic_run_hook`, configure `configure_epic_run_hook`.
No arguments; reads the hook payload JSON from stdin.

## Files

Created:

- `src/mcp_coder/cli/commands/epic_run_hook.py` (step 1)
- `tests/cli/commands/test_epic_run_hook.py` — moved from
  `tests/tools/hooks/test_epic_run_operator_allow.py` (step 1)

Deleted:

- `tests/tools/hooks/` (`__init__.py`, `test_epic_run_operator_allow.py`) (step 1)
- `tools/hooks/epic_run_operator_allow.py` (and the then-empty `tools/hooks/`) (step 2)

Modified:

| File | Step |
|---|---|
| `src/mcp_coder/cli/registry.py` | 1 |
| `tests/cli/test_help.py` | 1 |
| `docs/cli-reference.md` | 1 |
| `.claude/agents/epic-run-operator.md` | 2 (hook line), 4 (description, rule) |
| `tests/icoder/test_repo_agents.py` | 2 |
| `.github/workflows/ci.yml` | 2 |
| `src/mcp_coder/cli/commands/init.py` | 3 |
| `tests/cli/commands/test_init_deploy_skills.py` | 3 |
| `docs/cli-details.md` | 1 (`gh-tool epic-run-hook` section), 3 (`init` sentence) |
| `.claude/skills/epic_run/SKILL.md` | 4 |
| `.claude/skills/epic_run/watch_list_mode.md` | 4 (only if it names anything mcp_coder-only that is not qualified; see step 4) |
| `docs/repository-setup/agent-permissions.md` | 5 |
| `docs/repository-setup/README.md` | 5 |
| `docs/repository-setup/claude-code.md` | 5 |
| `docs/repository-setup/claude-permissions/design-concept.md` | 5 |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | 5 |
| `docs/repository-setup/claude-permissions/how-it-works.md` | 5 |
| `.claude/CLAUDE.md` | 5 |

## Steps

1. Add the `gh-tool epic-run-hook` command (logic moved from the script; tests moved; one
   subprocess test; registry; help test; CLI reference and CLI details).
2. Point the agent's hook at the command; delete the script; adapt `test_repo_agents.py`;
   CI `WATCH_LIST`.
3. `init` deploys both files: remove `MCP_CODER_ONLY` and its tests; fix `cli-details.md`.
4. Agent and skill text: outdated-mcp-coder rule, `read_reference_file` route, drop
   mcp_coder-only wording.
5. Docs: hook command instead of script, deployed by `init`, what a sibling repo needs.

## Out of scope (after merge, interactive only)

Updating the tool env here, the live check in a sibling repo, and refreshing mcp-workspace
(`init --just-skills --update`, deleting its hand-made `tools/hooks/` and `tests/tools/hooks/`).
`.claude/settings*.json` are protected and unchanged by this plan.
