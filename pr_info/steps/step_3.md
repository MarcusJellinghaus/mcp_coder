# Step 3 — Replace the Scorecard note in `quality-and-security-checks.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> In `docs/repository-setup/quality-and-security-checks.md`, "Security scanning", replace the
> note that `verify` reports CodeQL `[OK]` only because of Scorecard's `upload-sarif` step with
> the one-line API note below. Run the checks and make exactly one commit.

## WHERE

`docs/repository-setup/quality-and-security-checks.md`, section `## Security scanning` (around lines 113–122).

## WHAT

Replace these three lines:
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

Make one exact-match `edit_file` replacement.

## ALGORITHM

```
edit_file(old 3-line note -> new 1-line note)
search_files(glob="docs/repository-setup/quality-and-security-checks.md", pattern="upload-sarif") -> expect none
search_files(glob="docs/repository-setup/github.md", pattern="^## Repo Security Configuration Checks$") -> 1 match (link target still valid)
```

## DATA

There is no code data. The section ends with the single note line.

## TDD note

This step only changes docs, so there is no test to add.

## Checks (all must pass)

1. Fast unit suite, with the marker expression from step 1.
2. `run_pylint_check`, `run_mypy_check`
3. `run_format_code`

## Commit

`docs(security): verify detects CodeQL default setup via API`
(commit with `paths=["docs/repository-setup/quality-and-security-checks.md"]`)
