# Step 2 — `dependabot[bot]` login form in `docs/repository-setup/github.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> This is a one-token docs edit. Do not change any other file. Run the checks, then make one commit.

## WHERE

`docs/repository-setup/github.md`, section "Accepting an external issue", bullet
"**Bots and machine authors**" (currently line ~404).

## WHAT

Replace:
```
(`github-actions[bot]`, dependabot)
```
with:
```
(`github-actions[bot]`, `dependabot[bot]`)
```
The rest of the bullet stays unchanged.

## HOW

One `edit_file` call. No code, imports or integration points.

## ALGORITHM

```
find the "Bots and machine authors" bullet
replace bare dependabot with `dependabot[bot]` in backticks
```

## DATA

None.

## Tests (TDD note)

Docs-only; no test applies and the issue forbids test changes.

## Checks and commit

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`
3. `mcp__mcp-tools-py__run_pytest_check` with
   `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`
4. Commit with `paths=["docs/repository-setup/github.md"]`,
   message: `docs(github): write dependabot[bot] in trusted_commenters bot example`

If the bullet with `` (`github-actions[bot]`, dependabot) `` is not found, write one line to
`pr_info/.blocked.txt` and stop.
