# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

`src/mcp_coder/llm/claude_settings.py:177` — medium — `path.is_file()` is called outside any `try`. On Python 3.11, `Path.is_file` re-raises `PermissionError` (EACCES); it only ignores ENOENT, ENOTDIR, EBADF and ELOOP. So a settings file whose parent directory the user can't traverse (e.g. a root-only `/etc/claude-code/`) crashes the scan instead of giving the "warning naming the file, never a crash" the issue requires. Every Claude provider call would then fail, and `setup --check` would exit 2, which `claude.sh` treats as fail-closed. Fix: catch `OSError` around the `is_file()` check and add a `Cannot read Claude settings …` warning, as the `read_text` branch already does.

**Decisions**:

tasks

- In src/mcp_coder/llm/claude_settings.py around line 177, wrap the `path.is_file()` check in a `try/except OSError` so an unreadable or untraversable settings path (e.g. PermissionError on a root-only parent directory) produces a `Cannot read Claude settings …` warning naming the file and skips it, the same way the `read_text` branch already does. The scan must never crash. Add a unit test that makes `Path.is_file` raise `PermissionError` for one settings path and asserts that the scan returns a warning naming that file, does not raise, and still processes the other settings files.

**Changes**:

applied
applied

## Round 2 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
