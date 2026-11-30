# Summary — #1515 docs(verify): update CodeQL row docs after mcp-workspace#426

## Goal

mcp-workspace#426 (merged as mcp-workspace PR #427, commit `f06196b` on `origin/main`)
reworked the `CodeQL workflow` row of `verify`'s GITHUB SECURITY section. mcp_coder only
documents that row and mocks it in tests. This change updates the docs and the test mocks
to match the merged behaviour. It changes no production code.

## What #426 does (as merged — read through `reference_name="mcp-workspace"`)

The merged code matches #426's Decisions, so the docs need no deviations.

| Item | Merged behaviour |
|---|---|
| Row key / label | `codeql` / `CodeQL` (was `codeql_workflow` / `CodeQL workflow`); same position, still 7 rows |
| `[OK]` | `default setup (<languages>)` when `GET …/code-scanning/default-setup` says `configured`; else `found in <file>` when a workflow step's `uses:` (before `@`) is `github/codeql-action/init` or `/analyze` |
| Not counted | `upload-sarif` and other sub-actions; job-level `uses:` |
| `[ERR]` | `no default setup and no CodeQL analyze workflow` (default setup confirmed off, no matching step) |
| `[WARN]` | `not accessible (<reason>)` (probe couldn't read default setup, no matching step); without a token the reason is `repository not accessible` |
| Permission | Administration: Read (fine-grained); classic `repo` (`public_repo` for public repos only) |
| Full-rule doc | mcp-workspace `docs/verify.md`, heading `### GITHUB SECURITY` → anchor `#github-security` (no more specific CodeQL heading exists) |

## Architectural / design changes

None in mcp_coder's code or architecture. `verify` already gets the row from
mcp-workspace's `github_security_rows` and renders it with `format_github_security_section`.
The new key and label come through without any change in mcp_coder.

- **Docs:** `github.md` describes the CodeQL row in a few lines, links to mcp-workspace
  `docs/verify.md` for the full rules ("Full rule: …" style, as for Commenter trust), and
  does not copy #426's combine table. `github.md` is 692 lines, and the file-size limit is 750.
- **Test mocks:** the key `codeql_workflow` → `codeql`, so the mocks match the real key.
  The tests pass either way: every test mocks `github_security_rows`, and an unknown key prints
  under its raw name.

## Decisions taken in planning

- **Example row:** `[ERR]  no default setup and no CodeQL analyze workflow`. The other
  `security_and_analysis` example rows show `disabled` rather than `[WARN]`, so the hypothetical
  token has Administration: Read. Default setup is then readable, so "not configured" gives
  `[ERR]`. The Code scanning `[ERR]` row stays consistent if it means "scope missing".
- **Column spacing:** the example rows already in `github.md` came from the real formatter
  (labels padded to 22, `Secret push protection` stays widest; marker slot 6). The new row
  reuses that alignment: `[ERR]` then two spaces. It is not copied from #426's table.
- **KISS:** the existing CodeQL bullet in "Two … rows" is rewritten in place. The list is not
  restructured and no new section is added.

## Files modified

| File | Change |
|---|---|
| `tests/cli/commands/conftest.py` | `_mock_github_security_rows`: key `codeql_workflow` → `codeql` |
| `tests/cli/commands/test_verify_github_security_section.py` | `_SECURITY_KEYS`: `codeql_workflow` → `codeql` |
| `docs/repository-setup/github.md` | Example row, CodeQL bullet + link, "Four rows…" and "Without a token…" paragraphs, Administration row of the token table |
| `docs/repository-setup/quality-and-security-checks.md` | "Security scanning": Scorecard note → one-line API note |

No files are created and no folders or modules are added.

## Steps

1. `step_1.md` — rename the test-mock key (one commit).
2. `step_2.md` — update `docs/repository-setup/github.md` (one commit).
3. `step_3.md` — update `docs/repository-setup/quality-and-security-checks.md` (one commit).

## Constraints that apply to every step

- Read mcp-workspace code and docs only through the reference tools (`reference_name="mcp-workspace"`).
  Don't use the installed package or `get_library_source`.
- Keep the generated blocks in `github.md` (`label-new-issues.yml`, `approve-command.yml`)
  byte for byte. Keep the heading `## Repo Security Configuration Checks`, because its anchor is linked.
- Before each commit: `run_format_code`, then pylint, pytest (fast unit set, `-n auto`) and mypy.
  All must pass.
