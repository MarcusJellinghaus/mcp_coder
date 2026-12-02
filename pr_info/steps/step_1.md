# Step 1 — `trusted_commenters` login form in the config template and `config.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Edit only the three locations listed below. Do not add or change tests. Run the checks,
> then make one commit.

## WHERE

- `src/mcp_coder/utils/user_config.py` — template string inside `create_default_config()`,
  `[github]` section (currently lines ~300-302).
- `docs/configuration/config.md`
  - "Configuration Template" block, `[github]` section (currently lines ~83-85)
  - `[github]` key table, `trusted_commenters` row (currently line ~158)
  - `[github]` TOML **Example** block (currently line ~167)

## WHAT

No function signatures change. `create_default_config() -> bool` keeps its behaviour; only the
template text changes.

### 1. Code template and `config.md` template block (identical edit in both)

Replace:
```toml
# Extra logins whose PR/issue comments are trusted, besides repo
# owners, members and collaborators (e.g. a CI machine user)
# trusted_commenters = ["your-ci-bot"]
```
with:
```toml
# Extra logins whose PR/issue comments are trusted, besides repo
# owners, members and collaborators (e.g. a CI machine user)
# List GitHub App bots as "<slug>[bot]"; a bare name trusts a user account
# trusted_commenters = ["your-ci-user"]
```

### 2. `config.md` key table, `trusted_commenters` row

After "...besides repo owners, members and collaborators (e.g. a CI machine user)." insert:

```
List GitHub App bots as `<slug>[bot]`, e.g. `github-advanced-security[bot]` for code scanning. A bare name such as `github-advanced-security` trusts a user account of that name. Matching is case-insensitive.
```

Keep the existing "Also decides issue-body trust ..." sentence and both links after it. Everything
stays on the one table row line.

### 3. `config.md` `[github]` TOML example

Replace `trusted_commenters = ["your-ci-bot"]` with:
```toml
trusted_commenters = ["your-ci-user", "github-advanced-security[bot]"]
```
No extra comment line here.

## HOW

Plain text edits (`edit_file`). No imports, decorators or integration points.

## ALGORITHM

```
edit user_config.py template: insert rule line, rename placeholder
apply identical edit to config.md template block
verify both [github] blocks are identical
extend config.md table row with the rule sentence
update config.md TOML example to show both forms
```

## DATA

None. The template stays valid TOML; `trusted_commenters` stays commented out in it, so it is
absent from the parsed `[github]` table.

## Tests (TDD note)

No new test (the issue forbids test changes). The existing
`tests/utils/test_user_config_create_default.py::test_create_default_config_has_trusted_commenters`
must still pass: it requires the literal `# trusted_commenters` in the template and the key absent
from the parsed `[github]` table.

## Checks and commit

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`
3. `mcp__mcp-tools-py__run_pytest_check` with
   `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`
4. Commit with `paths=["src/mcp_coder/utils/user_config.py", "docs/configuration/config.md"]`,
   message: `docs(config): trusted_commenters needs <slug>[bot] for GitHub App bots`

If `your-ci-bot` or the `trusted_commenters` block is not found where described, write one line
to `pr_info/.blocked.txt` and stop.
