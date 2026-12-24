# Step 8 — Minimal file list

Issue point 8. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_8.md`). Implement
> step 8 only: add the minimal file list above the shared-files table and replace
> "Required Files" in `claude-code.md` with a link to it. Run the project's checks, then
> make one commit.

## WHERE

- `docs/repository-setup/README.md` — new `## Minimal File List` (anchor
  `#minimal-file-list`) directly before `## Files Shared With Other Projects` (keep that
  heading)
- `docs/repository-setup/claude-code.md` — section `## Required Files`

## WHAT

1. Setup `README.md`, "Minimal File List" — refer to the table below, don't copy its rows:
   - the rows marked mandatory in the table below
   - the toolkit table (`[tool.mcp-coder.toolkit]`)
   - the MCP file for each system used
     ([which file](claude-code.md#platform-specific-configuration))
   - setup steps, only if the default doesn't fit
2. `claude-code.md`: remove the "Required Files" table and its iCoder sentence; one line
   instead: "Minimal file list: [README.md](README.md#minimal-file-list)." (No other page
   links to `#required-files`.)

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): add a minimal file list`
