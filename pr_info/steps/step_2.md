# Step 2 — Point the agent's hook at the command; delete the script

Read `pr_info/steps/summary.md` first. Step 1 must be done: `"gh-tool epic-run-hook"` is in
`registry.ENTRIES`. If it is not, write one line to `pr_info/.blocked.txt` and stop.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`:
> the `epic-run-operator` agent's hook runs `mcp-coder gh-tool epic-run-hook`, the old hook
> script is deleted, `tests/icoder/test_repo_agents.py` accepts command hooks that exist in
> the registry, and CI's `WATCH_LIST` watches the new module. Test first; all checks pass;
> one commit.

## WHERE

- `tests/icoder/test_repo_agents.py`
- `.claude/agents/epic-run-operator.md` (frontmatter hook line only)
- Delete `tools/hooks/epic_run_operator_allow.py`, then the empty `tools/hooks/` directory
- `.github/workflows/ci.yml` (`WATCH_LIST`)

## WHAT

`test_repo_agents.py`:

```python
from mcp_coder.cli import registry

ALLOW_DECISION = '"permissionDecision":"allow"'
HOOK_COMMAND = re.compile(r"mcp-coder (gh-tool [a-z][a-z-]*)")

def _is_allow_hook(command: str) -> bool:
    """Inline allow decision, or a bare ``mcp-coder gh-tool <name>`` registry command."""
```

- Remove `HOOK_SCRIPT` and the `REPO_ROOT / match.group()` file check.
- Update the comment above `HOOKED_AGENTS` and the docstring of
  `test_hooked_agent_allow_hook`: "an inline allow or a `mcp-coder gh-tool` command".

## ALGORITHM (`_is_allow_hook`)

```
if ALLOW_DECISION in command: return True
match = HOOK_COMMAND.fullmatch(command)
return match is not None and match.group(1) in registry.ENTRIES
```

## HOW

Agent frontmatter, `hooks.PreToolUse[0].hooks[0]`:

```yaml
        - type: command
          command: "mcp-coder gh-tool epic-run-hook"
```

Matcher unchanged. Body and description unchanged in this step (step 4).

`ci.yml`: in `WATCH_LIST`, replace `/tools/hooks/` with
`/src/mcp_coder/cli/commands/epic_run_hook.py`. Nothing else in the job changes.

## DATA

None beyond the above.

## TESTS (write first)

- `tests/icoder/test_repo_agents.py` as above: `test_hooked_agent_allow_hook[epic-run-operator]`
  fails against the old script command, passes after the agent change.
- Check no other test references `tools/hooks` or `epic_run_operator_allow` (search); there
  should be none after step 1.

Slow / integration tests: none.
