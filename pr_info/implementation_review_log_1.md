# review-implementation review log 1

## Round 1 — 2026-12-24

**Findings**:

docs/repository-setup/claude-code.md:134 — low — The env-var table now says the `.sh` launchers set these variables too, but the `MCP_CODER_VENV_PATH` row still describes only Windows (`Scripts/` with `mcp-workspace.exe`). On POSIX it is `bin/` with no `.exe`. The `MCP_CODER_PROJECT_DIR` row in the same table was updated for both systems; this row was not.

**Decisions**:

tasks

- In docs/repository-setup/claude-code.md around line 134, update the `MCP_CODER_VENV_PATH` row of the env-var table so it covers both systems, the same way the `MCP_CODER_PROJECT_DIR` row does: on Windows it is the venv's `Scripts/` directory containing `mcp-workspace.exe`, and on POSIX (the `.sh` launchers) it is the venv's `bin/` directory containing `mcp-workspace` (no `.exe`).

**Changes**:

applied
applied

## Round 2 — 2026-12-24

**Findings**:

docs/repository-setup/claude-code.md:167 — low — The issue asks for the mcp-workspace `PYTHONPATH` example (`${MCP_CODER_VENV_DIR}\Lib\`) to be marked Windows-only. It is marked "(Windows form)", which suggests a POSIX version of the same path exists. There is none: on POSIX the packages sit in `lib/pythonX.Y/site-packages`. Change the label to "(Windows only)".

**Decisions**:

tasks

- In docs/repository-setup/claude-code.md around line 167, change the label on the mcp-workspace `PYTHONPATH` example (`${MCP_CODER_VENV_DIR}\Lib\`) from "(Windows form)" to "(Windows only)", as the issue requires. On POSIX the packages live under `lib/pythonX.Y/site-packages`, so this path has no POSIX equivalent.

**Changes**:

applied
applied

## Round 3 — 2026-12-24

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
