# Step 2 — Update the CodeQL row docs in `github.md` and `quality-and-security-checks.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Update `docs/repository-setup/github.md` so the CodeQL row, the stale paragraphs and the
> Administration row of the token table match mcp-workspace#426 as merged. In
> `docs/repository-setup/quality-and-security-checks.md`, replace the Scorecard `upload-sarif`
> note with the one-line API note. Keep the additions short, keep the generated label-action
> blocks byte for byte, run the checks and make exactly one commit.

## Precondition

Read mcp-workspace `docs/verify.md` with `read_reference_file(reference_name="mcp-workspace",
file_path="docs/verify.md")`. It must contain the heading `### GITHUB SECURITY` and the paragraph
"The `CodeQL` row:". If either is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

`docs/repository-setup/github.md`:
- the token table, `| Administration | Read (optional) | … |` row (around line 33);
- section `## Repo Security Configuration Checks` (around lines 107–164).

`docs/repository-setup/quality-and-security-checks.md`:
- section `## Security scanning` (around lines 113–122).

## WHAT — `github.md` (edits, in file order)

1. **Administration row, "Needed by" cell:** change
   `` `verify` only: branch protection, Dependabot / secret-scanning rows; `` to
   `` `verify` only: branch protection, Dependabot / secret-scanning rows, CodeQL default setup; ``.
   Keep the rest of the cell. Don't add a table row, and leave the classic-token text in item 2 alone.
2. **Example output:** replace
   `  CodeQL workflow        [ERR]  no workflow step uses github/codeql-action`
   with
   `  CodeQL                 [ERR]  no default setup and no CodeQL analyze workflow`
   ("CodeQL" padded to 22 characters, then a space, then `[ERR]` and two spaces, the same columns as the other `[ERR]` rows).
   Leave the other example rows unchanged.
3. **Local-file list:** replace the intro and the CodeQL bullet:
   ```markdown
   Two rows read local files:

   - **Dependabot config** reads `.github/dependabot.yml` (or `.yaml`) directly; no token needed.
   - **CodeQL** is `[OK]` when CodeQL default setup is configured (API, needs
     Administration: Read; lists its languages), else when a workflow step uses
     `github/codeql-action/init` or `/analyze`. `upload-sarif` doesn't count. No API access
     and no such step → `[WARN] not accessible (<reason>)`. Full rule: mcp-workspace
     [docs/verify.md](https://github.com/MarcusJellinghaus/mcp-workspace/blob/main/docs/verify.md#github-security).
   ```
4. **"Four rows are API-backed …" paragraph:** add one sentence at its end:
   `The CodeQL default-setup check needs Administration: Read too.`
5. **"Without a token, all five API-backed rows …" paragraph:** extend it to
   ```markdown
   Without a token, all five API-backed rows (the four above and code scanning) show
   `[WARN] not accessible (repository not accessible)`; so does CodeQL, unless a workflow
   step uses `init`/`analyze`.
   ```

## WHAT — `quality-and-security-checks.md`

6. **Scorecard note, "Security scanning":** replace these three lines:
   ```markdown
   Note: `mcp-coder verify` reports CodeQL `[OK]` only because Scorecard's `upload-sarif` step
   matches the `github/codeql-action/*` prefix. Default setup itself is not detected (see the
   #1163 comments).
   ```
   with this one line:
   ```markdown
   Note: `mcp-coder verify` detects default setup through the API (needs Administration: Read).
   ```
   Leave the paragraph above it (ruff `S`, CodeQL default setup, Scorecard) and the overview table unchanged.

## HOW

Use `edit_file`, with one exact-match replacement for each edit above. Leave the headings and the generated
`label-new-issues.yml` / `approve-command.yml` blocks untouched. Keep
`## Repo Security Configuration Checks` as it is, because `quality-and-security-checks.md` links to its anchor.

## ALGORITHM

```
for each edit in WHAT: edit_file(old exact text -> new text)
search_files(glob="docs/repository-setup/github.md", pattern="CodeQL workflow|codeql_workflow") -> expect none
search_files(glob="docs/repository-setup/quality-and-security-checks.md", pattern="upload-sarif") -> expect none
search_files(glob="docs/repository-setup/github.md", pattern="^## Repo Security Configuration Checks$") -> 1 match
read_reference_file(mcp-workspace, docs/verify.md) -> heading "### GITHUB SECURITY" exists (anchor #github-security)
check_file_size(max_lines=750) -> github.md not listed
```

## DATA

The `github.md` example section after the edit (7 rows, same order):
```
  Dependabot config      [OK]   .github/dependabot.yml (pip: weekly)
  Dependabot alerts      [OK]   enabled
  Dependabot security    [ERR]  disabled
  Secret scanning        [ERR]  disabled
  Secret push protection [ERR]  disabled
  CodeQL                 [ERR]  no default setup and no CodeQL analyze workflow
  Code scanning alerts   [ERR]  scope missing or Advanced Security not enabled
```

## TDD note

This step only changes docs. The existing test
`tests/cli/commands/test_define_labels_actions.py::test_doc_contains_generator_output`
guards the generated blocks in `github.md`.

## Checks (all must pass)

1. `run_pytest_check(extra_args=["-n", "auto", "tests/cli/commands/test_define_labels_actions.py"])`
2. Fast unit suite, with the marker expression from step 1.
3. `run_pylint_check`, `run_mypy_check`
4. `check_file_size(max_lines=750)`: `docs/repository-setup/github.md` must not appear.
5. Both links resolve: the `verify.md` heading `### GITHUB SECURITY` (`read_reference_file`), and
   `## Repo Security Configuration Checks` in `github.md` (`search_files`).
6. `run_format_code`

## Commit

`docs(verify): describe CodeQL row default-setup detection`
(commit with `paths=["docs/repository-setup/github.md", "docs/repository-setup/quality-and-security-checks.md"]`)
