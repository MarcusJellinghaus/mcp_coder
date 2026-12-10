# Step 2 — `epic-run-operator` agent and its frontmatter test

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> TDD: update `tests/icoder/test_repo_agents.py` first (it fails until the agent exists),
> then add `.claude/agents/epic-run-operator.md`.
> Run mypy, ruff and the targeted pytest (unit-marker filter from CLAUDE.md, `extra_args=[
> "tests/icoder/test_repo_agents.py", "tests/cli/commands/test_init_deployed_neutral.py",
> "tests/cli/commands/test_init_deployed_paths.py"]`), format, commit once.

Precondition: `tools/hooks/epic_run_operator_allow.py` exists (step 1). If it does not, write
one line to `pr_info/.blocked.txt` and stop.

## WHERE

- create `.claude/agents/epic-run-operator.md`
- modify `tests/icoder/test_repo_agents.py`

## WHAT — tests (`tests/icoder/test_repo_agents.py`)

1. `HOOKED_AGENTS` gains:

   ```python
   "epic-run-operator": {
       "Bash",
       "mcp__mcp-workspace__git_branch",
       "mcp__mcp-workspace__git_branch_delete",
       "mcp__mcp-workspace__github_issue_set_status",
   },
   ```

   Update the comment above it: extra tools granted by an allow hook — inline or a script.
2. `test_hooked_agent_allow_hook`: keep the one-entry and `set(matcher) == extra` checks.
   Replace the per-command `ALLOW_DECISION in command` assertion with a helper:

   ```python
   HOOK_SCRIPT = re.compile(r"tools/hooks/[\w.]+\.py")

   def _is_allow_hook(command: str) -> bool:
       """Inline allow decision, or a script under ``tools/hooks/`` that exists."""
   ```

   ALGORITHM:
   ```
   ALLOW_DECISION in command -> True
   match = HOOK_SCRIPT.search(command); match is None -> False
   return (REPO_ROOT / match.group()).is_file()
   ```
   Update the test docstring: "an inline allow or an existing hook script".

## WHAT — agent (`.claude/agents/epic-run-operator.md`)

Frontmatter:

```yaml
---
name: epic-run-operator
description: Runs one privileged operation for /epic_run — merge-pr, a branch switch or delete, or a status write. Launched by /epic_run; mcp-coder repository only.
tools:
  - Bash
  - mcp__mcp-workspace__git_branch
  - mcp__mcp-workspace__git_branch_delete
  - mcp__mcp-workspace__github_issue_set_status
  - mcp__mcp-workspace__github_pr_view
hooks:
  PreToolUse:
    - matcher: "Bash|mcp__mcp-workspace__git_branch|mcp__mcp-workspace__git_branch_delete|mcp__mcp-workspace__github_issue_set_status"
      hooks:
        - type: command
          command: '"${CLAUDE_PROJECT_DIR}/.venv/Scripts/python.exe" "${CLAUDE_PROJECT_DIR}/tools/hooks/epic_run_operator_allow.py"'
---
```

Body (short; prose tests: no "python", ".py", "pytest"; no backticked `tools/…` path).
Content, in this order:

- **Role:** you run exactly one operation, named in your launch prompt, and report. Nothing
  else; no other tool call, no other Bash command.
- **`merge <N>`:** run Bash with exactly `mcp-coder gh-tool merge-pr <N>` — no `cd`, no
  redirect, nothing added — with `run_in_background`; wait for its completion notice. Report:
  the line starting `merged PR #` or `refused: `, the exit code, and on exit 2 (or when
  neither line appears) the last log line, verbatim. A line with `invalid choice: 'merge-pr'`
  → report it.
- **`switch <branch>`:** `git_branch(name=<branch>)`, plus `update=True` when the prompt says
  "update". Never `create`. Report the result verbatim.
- **`delete <branch>`:** `git_branch_delete(name=<branch>)`. Report the result verbatim.
- **`status`:** `github_issue_set_status` with the number, status, `from_status` and
  `reference_name` exactly as the prompt gives them. No `from_status` is allowed only for
  `status-99:merged` after the session's own merge: first `github_pr_view` on the PR the prompt
  names; not merged → don't call, report. Any other status without `from_status` → don't call,
  report. Report the result verbatim.
- If a call prompts, is refused or fails: stop and report. Never retry another way.

## DATA

Agent report (free text consumed by `/epic_run`): operation, result line / tool result
verbatim, exit code for `merge`.

## Done when

`test_repo_agents.py`, `test_init_deployed_neutral.py`, `test_init_deployed_paths.py` pass;
mypy and ruff clean; one commit: `feat(epic_run): add epic-run-operator agent`.

## Note for the user (not a task of this step)

After this step: restart a Claude session on the branch and run the live test (summary,
"Live-test gate"); record the outcome on issue #1724 as step 3's precondition describes.
