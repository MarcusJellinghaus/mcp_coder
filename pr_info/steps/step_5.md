# Step 5 — Permission inventory and stale "later CLI" wording

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`:
> documentation only — the `Bash(mcp-coder issue-timeline:*)` entry in the
> tool inventory and the wording that still calls the CLI future work. No code
> or test changes. One commit.

## WHERE

- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/hub/architecture.md`
- `tach.toml` (comment only)

## WHAT

`tool-inventory.md`:

- In the "Bash only as last resort" paragraph: "(6 entries in
  `settings.local.json`)" → "(7 entries in `settings.local.json`)".
- In the "Allow-lists" table (the "L rows above" the count refers to), after
  the `tools/jenkins_*.sh:*` row:
  `| \`mcp-coder issue-timeline:*\` | L | read (GitHub, Jenkins) | none | ✗ |`
- In the "Bash left" table, after the `mcp-coder config get *` row:
  `| \`mcp-coder issue-timeline\` | Issue timeline (status periods, builds) as text or JSON for LLM analysis; read-only, calls GitHub and Jenkins, no MCP tool | \`settings.local.json\` (\`Bash(mcp-coder issue-timeline:*)\`, added by a human after merge; bot sessions load it too — accepted) |`

`docs/hub/architecture.md` (the `services/issue_timeline` row):
- "table and text renderers (`render.py`)" → "table, text and JSON
  (`timeline_json`) renderers (`render.py`)".
- "used by the History dialog (R-52) and the later CLI" → "used by the
  History dialog (R-52) and `mcp-coder issue-timeline`".

`tach.toml` (comment on `mcp_coder.services`): "the issue-timeline CLI and
vscodeclaude/web (later)" → "the issue-timeline CLI (now), vscodeclaude/web (later)".

## HOW / ALGORITHM / DATA

Text edits only. `.claude/settings.local.json` is not edited (protected; the
user adds the grant after merge).

## Tests

None new; the existing suite must still pass.
