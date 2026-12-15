# Step 25 — Docs

Read `pr_info/steps/summary.md` first ("Output changes", "Files"). Documentation only.

## LLM prompt

> Implement step 25 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_25.md`.
> Update the docs listed below to the new output and module paths (`github.md` was done in step 1). One commit.

## WHERE / WHAT

- `docs/repository-setup/github.md` was fixed in step 1 (#499); only update module paths here if it names any.
- `docs/cli-details.md` (`## verify`)
  - State the contract: verify exits 1 exactly when it prints an `[ERR]` row; exit-neutral problems are `[WARN]`.
  - Name the new row "MCP SERVERS (via Claude Code): claude mcp list could not be read" (Claude active).
  - MLflow not installed / disabled, a missing package in the environment section and `--check-models` listing
    failures are `[WARN]`; a missing `langchain_core` fails verify.
  - Release note sentence: machines with an mcp-workspace older than #499 should reinstall it (otherwise failed
    warning-severity GIT / GITHUB rows exit 1).
- `docs/architecture/toolkit-interface.md` — `cli/commands/verify_toolkit_rows.py::toolkit_rows` →
  `cli/commands/verify/project_toolkit.py::toolkit_rows`.
- `docs/configuration/optional-dependencies.md` — `cli/commands/verify_sections.py` → `cli/commands/verify/environment.py`.

## HOW

Search `docs/` for `verify_sections`, `verify_toolkit_rows`, `verify_formatting`, `verify_exit_code`,
`commands/verify.py`, `commands.verify` and update every remaining path.

## ALGORITHM / DATA

None.

## Tests

None (documentation only).
