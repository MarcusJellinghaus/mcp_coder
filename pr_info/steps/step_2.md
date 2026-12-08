# Step 2 — Rules and docs: pylint not per change

See [summary.md](./summary.md).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_2.md`. Implement step 2 only: the wording changes below in `.claude/CLAUDE.md`, `.claude/knowledge_base/python.md`, `docs/architecture/architecture.md` and `docs/repository-setup/quality-and-security-checks.md`. Change only the lines named here.
>
> If any "Before" text below is not found in its file, write one line to `pr_info/.blocked.txt` and stop.
>
> Run the quality checks the project's rules require (the existing tests `tests/cli/commands/test_init_deployed_neutral.py` and `test_init_deployed_paths.py` cover `python.md`), fix all issues, and prepare the commit message.

## WHERE

- `.claude/CLAUDE.md`, section `## Code quality checks`
- `.claude/knowledge_base/python.md`, section `## Tools by purpose`
- `docs/architecture/architecture.md`, the `**Quality gates.**` bullet
- `docs/repository-setup/quality-and-security-checks.md`, the `pylint` row of the `## CI events` table

## WHAT

### `.claude/CLAUDE.md`

In the fenced list after "After making code changes, run:":
- Before (three lines): `run_pylint_check`, `run_pytest_check`, `run_mypy_check`
- After (three lines, `mcp__mcp-tools-py__` prefix as now):

```
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
mcp__mcp-tools-py__run_pytest_check
```

After the line "All checks must pass before proceeding.", insert a blank line and then:

```
**Pylint:** not run per change. It runs in the `implement_final` gate, in `mcp-coder rebase` and in CI. Run `mcp__mcp-tools-py__run_pylint_check` only when one of these reports a pylint finding, or when the issue or the user asks for it. A check list in a plan step or tracker sub-task does not count as asking.
```

Keep the `**Ruff:**` line ("Do not call `ruff` directly.") and the whole `**Pytest:**` part unchanged.

### `.claude/knowledge_base/python.md`

- Before: `- **Checks:** pylint, mypy, ruff (`run_pylint_check`, `run_mypy_check`, `run_ruff_check`).`
- After:

```
- **Checks:** pylint, mypy, ruff (`run_pylint_check`, `run_mypy_check`, `run_ruff_check`). pylint is not run per change: the final check gate and CI run it. Run it yourself only when either reports a pylint finding, or when the issue or the user asks for it.
```

Write no CI job names, no mcp-coder-specific names and no `docs/` or `tools/` paths: the file is deployed to other repos.

### `docs/architecture/architecture.md`

- Before: `- **Quality gates.** pylint, pytest and mypy must pass after every change, run through the MCP tools.`
- After: `- **Quality gates.** mypy, ruff and pytest must pass after every change, run through the MCP tools. pylint runs in the `implement_final` gate, in `mcp-coder rebase` and in CI.`

Keep the rest of that bullet ("The CI matrix runs …", the link) unchanged.

### `docs/repository-setup/quality-and-security-checks.md`

In the `pylint` row of the CI events table:
- Before: `pylint also runs locally per task and in `mcp-coder rebase``
- After: `pylint also runs in the `implement_final` gate and in `mcp-coder rebase``

Leave the `## Pylint` and `## Architecture` sections and `docs/architecture/enforcement.md` unchanged.

## HOW

Plain text edits. No code, bindings, CI workflow or `.claude/settings*.json` changes.

## ALGORITHM

None.

## DATA

None.
