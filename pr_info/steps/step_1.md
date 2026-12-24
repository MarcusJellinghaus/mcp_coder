# Step 1 — Template rules for the platform MCP files

Issue point 1, code part. See [summary.md](summary.md).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement
> step 1 only: write the test first, then add the two read-only rules to
> `FILE_ACCESS_TEMPLATE_RULES`, then update the documented rule lists. Run the project's
> checks, then make one commit.

## Precondition

The drift test requires every template rule to be in this repo's `.mcp-file-access`, which
MCP tools cannot edit. If `.mcp-file-access` lacks `read-only   /.mcp.linux.json` or
`read-only   /.mcp.macos.json`, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/cli/commands/init_file_access.py` — `FILE_ACCESS_TEMPLATE_RULES` and the
  comment above it
- `tests/cli/commands/test_init_file_access.py`
- Docs: `docs/repository-setup/repo.md`, `docs/repository-setup/claude-code.md`,
  `docs/repository-setup/README.md`, `docs/cli-details.md`

## WHAT

No new function. Data change only:

```python
# Platform MCP files are committed; read-only keeps MCP tools from editing them.
FILE_ACCESS_TEMPLATE_RULES: tuple[tuple[str, str], ...] = (
    ("read-only", "/.vscodeclaude_status.txt"),
    ("read-only", "/.mcp.json"),
    ("read-only", "/.mcp.linux.json"),
    ("read-only", "/.mcp.macos.json"),
    ("read-only", "/.claude/settings.json"),
    ("read-only", "/.claude/settings.local.json"),
    ("read-write", "/.scratch/"),
)
```

Order mirrors this repo's `.mcp-file-access`. Replace the current comment ("Not
.mcp.linux.json / .mcp.macos.json: target repos gitignore them…") with the one line above.

## HOW

Nothing else changes: `file_access_template()` and `_append_missing_rules()` iterate the
tuple, so new repos get the rules on creation and existing repos on their next `init`.

## ALGORITHM

None (data only).

## DATA

`FILE_ACCESS_TEMPLATE_RULES`: 7 `(level, pattern)` tuples instead of 5.

## TESTS (write first)

In `tests/cli/commands/test_init_file_access.py`, add one test (e.g. a small class
`TestTemplateRules` next to `TestTemplateDrift`):

```python
def test_template_protects_platform_mcp_files(self) -> None:
    """The committed platform MCP files are read-only for MCP tools."""
    assert ("read-only", "/.mcp.linux.json") in FILE_ACCESS_TEMPLATE_RULES
    assert ("read-only", "/.mcp.macos.json") in FILE_ACCESS_TEMPLATE_RULES
```

No existing test should break (they compare against `file_access_template()` or iterate the
tuple). Also run `tests/cli/commands/test_init_gitignore.py`, which uses the template.
Slow / integration tests: none.

## Docs

- `repo.md`, section "MCP file access rules": add the two lines to the `text` rule block.
  Replace the bullet "No `.mcp.linux.json` / `.mcp.macos.json` rules: they are gitignored…"
  with a warning: a repo that still gitignores `.mcp.*.json` gets its ignored platform files
  readable for MCP tools through these rules — remove the ignore line.
- `docs/cli-details.md`, `init` → "Rules file": add `/.mcp.linux.json`, `/.mcp.macos.json`
  to the listed `read-only` rules. Also: existing repos get missing rules on their next `init`
  (already said: "An existing file gets only the template rules whose pattern it lacks").
- `claude-code.md`, paragraph "File access rules (`.mcp-file-access`)": replace the inline
  rule list with "creates the file with the template rules
  ([repo.md](repo.md#mcp-file-access-rules-mcp-file-access))", keeping "commit it" and the
  mcp-workspace version note.
- `README.md`, shared-files row `.mcp-file-access`: replace "(template rules, a subset of
  this repo's: no `.mcp.linux/macos.json`)" with "(template rules:
  [repo.md](repo.md#mcp-file-access-rules-mcp-file-access))".

## Commit

`feat(init): protect platform MCP files with read-only rules`
