# Step 2 — Commit the platform MCP files (docs)

Issue points 1 (docs), 2 and 13. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement
> step 2 only: document that the platform MCP files are committed, add the "who reads which
> file" table in `claude-code.md`, fix every page that names only `.mcp.json` or names
> `.mcp.windows.json`, and correct the rebase-interpreter sentence in `repo.md`. Run the
> project's checks, then make one commit.

## WHERE

- `docs/repository-setup/claude-code.md` — section "Platform-Specific Configuration" (keep
  the heading; it is the link target `claude-code.md#platform-specific-configuration`)
- `docs/repository-setup/repo.md` — section "`.gitignore` Entries"
- `docs/repository-setup/README.md` — checklist, shared-files table, contract table
- `README.md` (root) — "Set up a repository", item about `.mcp.json`; and the line about
  `mcp-workspace` "configured per repository in `.mcp.json`" (README.md:29)
- `docs/coordinator-vscodeclaude.md` — "Each repository needs a `.mcp.json` file…"
- `docs/cli-reference.md` — `vscodeclaude launch` prerequisites
- `docs/configuration/config.md` — `[mcp]` section, "named by convention…" line

## WHAT

1. `claude-code.md`, "Platform-Specific Configuration": replace the Linux/Windows/macOS/
   Generic table with:
   - Commit `.mcp.json` (Windows form), plus `.mcp.macos.json` / `.mcp.linux.json` for each
     system you use. Use `${...}` variables, no personal absolute paths.
   - `mcp-coder init` neither creates nor checks these files; it only protects them with
     read-only rules.
   - This table (verbatim from the issue):

     | Who | File used |
     |---|---|
     | `claude.sh`, `claude_local.sh` | the platform file; `.mcp.json` if it is missing |
     | VSCodeClaude | the platform file (Windows: `.mcp.json`); no fallback |
     | `claude.bat`, `claude_local.bat` | `.mcp.json` |
     | `mcp-coder` commands, including `verify` | `.mcp.json` on every system, unless `--mcp-config`, `MCP_CODER_MCP_CONFIG` or `[mcp] default_config_path` is set (#1990 changes this) |

   Keep "File location", "Reference Implementation" and "Path conventions". No
   `.mcp.windows.json` anywhere.
2. `repo.md`, "`.gitignore` Entries":
   - Remove `# MCP configuration files…` and `.mcp.*.json` from the `gitignore` block.
   - Replace the bullet "`.mcp.*.json` — add manually" with: platform MCP files are
     committed ([which file](claude-code.md#platform-specific-configuration)); existing repos
     remove the `.mcp.*.json` line from `.gitignore`.
   - Add one line, known limitation: Jenkins on Linux — AutoRunner writes its own
     `.mcp.linux.json` into the checkout, and the workflows stop on changed or untracked
     files. Jenkins on Windows is not affected. (From reading the code, not run.)
   - Check no other `.mcp.*.json` ignore advice remains in `repo.md` (step 1 replaced the
     rules note).
   - Rebase interpreter (issue point 13): replace the sentence "The automated LLM rebase
     runs pytest in the mcp-coder tool environment (`sys.executable`)…" at the end of the
     section with: the automated LLM rebase runs pytest with the interpreter of
     `VIRTUAL_ENV` when it is set, else with the mcp-coder tool environment
     (`sys.executable`); the repo's test dependencies must be installed in that
     environment. Source of truth: `_build_context` in `mcp_tools_py/toolkit.py` (read with
     `get_library_source`) — `VIRTUAL_ENV` first, `sys.executable` otherwise.
3. Setup `README.md`:
   - Checklist item "Add `.claude/CLAUDE.md`, `.mcp.json` and …": name `.mcp.json` plus the
     platform MCP file for each system you use, linking
     `claude-code.md#platform-specific-configuration`.
   - Shared-files row `.mcp.json (+ .mcp.{linux,windows,macos}.json)` →
     `.mcp.json` (+ `.mcp.macos.json`, `.mcp.linux.json`); "What to adjust" adds: one per
     system you use, commit them.
   - Contract row "ships `.mcp.json` (+ `.mcp.linux.json` on POSIX)" → "ships `.mcp.json`
     (`.mcp.macos.json` on macOS, `.mcp.linux.json` on Linux)" (point 2).
4. Root `README.md`, item 3: same wording as the checklist, link to
   `docs/repository-setup/claude-code.md#platform-specific-configuration`. Line 29
   ("configured per repository in `.mcp.json`"): name `.mcp.json` plus `.mcp.macos.json` /
   `.mcp.linux.json`, with the same link.
5. `coordinator-vscodeclaude.md` and `cli-reference.md` (vscodeclaude prerequisites): "a
   `.mcp.json` (Windows) or the platform MCP file (`.mcp.macos.json`, `.mcp.linux.json`) in
   each repository", with the same link. Add no CLI flags to `cli-reference.md`
   (`tests/docs/test_cli_reference.py` checks flags).
6. `config.md`: drop `.mcp.windows.json` from the naming line (platform files are
   `.mcp.linux.json` and `.mcp.macos.json`; Windows uses `.mcp.json`).

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

No new tests. Existing tests reading these docs: `tests/docs/test_cli_reference.py`.
Slow / integration tests: none.

## Commit

`docs(repository-setup): commit the platform MCP files, fix rebase interpreter`
