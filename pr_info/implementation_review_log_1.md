# review-implementation review log 1

## Round 1 — 2026-12-01

**Findings**:

`tools/reinstall_local.sh:47` — low — When the script is sourced and fails (no `mcp-coder` found outside the repo venv, line 47, or `setup` fails, line 52), it calls `return 1` before reaching the final `unset`. The new `_reinstall_key` function and the new `_VENV_KEY` and `_CANDIDATES` variables then stay behind in the user's shell. The issue requires the script to leave nothing behind in the shell that sources it; unset these on the failure paths too.

**Decisions**:

tasks

- In tools/reinstall_local.sh, on every failure path that calls `return 1` when sourced (no `mcp-coder` found outside the repo venv near line 47; `setup` failure near line 52), unset the `_reinstall_key` function and the `_VENV_KEY` and `_CANDIDATES` variables before returning, so a failed sourced run leaves nothing behind in the caller's shell. The simplest option is one cleanup helper, or a single exit point that runs the same `unset` as the success path.

**Changes**:

applied
applied

## Round 2 — 2026-12-01

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
