# Repo Conventions

Generic, language-agnostic repo-level files and conventions.

## Line Endings (`.gitattributes`)

- **Why:** Prevents git conflicts and ensures consistent file formats
- **Reference:** See `.gitattributes` in this repository

## File Size Management

> **Customize (`.large-files-allowlist`):** List files exempt from size limits.

**Principle:** Keep files within LLM context limits for optimal reasoning.

**Why critical:**
- Large files consume LLM context budget
- Smaller files enable more focused analysis
- Better context utilization for reasoning

**Tool: mcp-coder file size check**
```bash
mcp-coder check file-size --max-lines 750
# rewrite the allowlist: add new violations, drop entries no longer needed
mcp-coder check file-size --update-allowlist --max-lines 750
```
- **Example config:** See `.large-files-allowlist` in this repository

## `.gitignore` Entries

Files that MCP Coder workflows expect to be gitignored:

```gitignore
# VSCodeClaude session files (auto-generated)
.vscodeclaude_status.txt
.vscodeclaude_analysis.json
.vscodeclaude_session.json
.vscodeclaude_start.bat
.vscodeclaude_start.sh

# mcp-coder session logs
/.mcp-coder/*
/logs/

# Scratch files for LLM sessions: MCP-writable via .mcp-file-access, never committed
.scratch/
```

- **`.vscodeclaude_*` — written automatically.** `mcp-coder init` appends any
  missing entries to `<project_dir>/.gitignore`; commit the result. A
  VSCodeClaude session launch re-appends them as a safety net, so an uncommitted
  block shows up as a dirty `.gitignore` in every session folder.
- **`.scratch/` — written by `mcp-coder init`** (not by the session launch),
  only once `.mcp-file-access` keeps it writable for MCP; see below.
- **Platform MCP files are committed**, not ignored
  ([which file](claude-code.md#platform-specific-configuration)). Existing repos
  remove the `.mcp.*.json` line from `.gitignore`.
  Known limitation: on Jenkins on Linux, AutoRunner writes its own
  `.mcp.linux.json` into the checkout, and the workflows stop on changed or
  untracked files. Jenkins on Windows is not affected.
- **`/.mcp-coder/*` and `/logs/` — written by `mcp-coder init`**, missing lines
  only. Another spelling of the whole folder (e.g. `.mcp-coder/` or `logs`)
  counts as present; a narrower line such as `logs/claude-sessions/` does not.
  Required for the automated LLM rebase: review and fix-conflict hand off to a
  human instead of running it when `.mcp-coder/` is not ignored.

The automated LLM rebase runs pytest with the interpreter of `VIRTUAL_ENV` when
it is set, else with the mcp-coder tool environment (`sys.executable`). The
repo's test dependencies must be installed in that environment.

## MCP file access rules (`.mcp-file-access`)

mcp-workspace reads `.mcp-file-access` at the project root (one
`<level> <gitignore pattern>` per line, last match wins) and lets its rules
override `.gitignore` for the MCP file tools. `mcp-coder init` creates it, or
appends the template rules it lacks:

```text
read-only   /.vscodeclaude_status.txt
read-only   /.mcp.json
read-only   /.mcp.linux.json
read-only   /.mcp.macos.json
read-only   /.claude/settings.json
read-only   /.claude/settings.local.json
read-write  /.scratch/
```

- **Commit it**, together with the `.gitignore` change. MCP tools can't edit
  it (always read-only for them); edit it by hand.
- `read-write /.scratch/` keeps the gitignored `.scratch/` usable for scratch
  probes, issue body files and Jenkins logs.
- **Warning:** a repo that still gitignores `.mcp.*.json` gets its ignored
  platform files readable for MCP tools through these rules — remove the
  ignore line.
- **Needs mcp-workspace ≥ `f626cf8`** in every environment that runs the MCP
  server for the repo (tool env, Jenkins executors, sibling-repo envs). An older
  server ignores `.mcp-file-access` and silently hides the gitignored
  `.scratch/` — breaking scratch probes, `.scratch/` issue body files, Jenkins
  log reads and the `verify` smoke test. Check: `mcp-coder verify` → MCP edit
  smoke test.
- **An invalid file** (unknown level, unparsable line, not UTF-8, a directory
  at the path) makes mcp-workspace refuse every MCP write. `mcp-coder verify`
  shows it as `[ERR]` in the FILE ACCESS section (workspace and reference
  projects) and exits 1.
