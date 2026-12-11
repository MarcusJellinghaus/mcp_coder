# Summary — #1761 fix(tools): jenkins_watch_follow crashes on a Windows file lock when saving its cursor

## Problem

`tools/jenkins_watch_follow.py` saves its cursor after **every** consumed line with
a single `os.replace(tmp, cursor_file)`. On Windows, any open handle on the target
(likely a scanner opening the just-renamed file) makes `os.replace` raise
`PermissionError` (WinError 5). There is no retry and no handling, so one transient
lock kills the follower (exit 1) and the Monitor stops.

## Goal

- A transient lock is retried (replace and startup read).
- A persistent failure never ends the follower: one stderr message per process,
  the cursor stays in memory, the next successful save catches up.
- The cursor is saved once per burst (per poll that moved the cursor), not per line.

## Architectural / design changes

All in one stdlib-only script; no new modules, no shared helper (the follower must
stay standard-library only — sibling repos run copies with the tool env's Python).

1. **Retry helper** — new module-level `_retry(call)` plus constants
   `_RETRY_ATTEMPTS = 5`, `_RETRY_DELAY = 0.05` (pattern of `_REPLACE_RETRY_DELAY` in
   `src/mcp_coder/hub/core/settings.py`). Retries only `PermissionError`, re-raises
   after the last attempt. Uses `time.sleep` directly (tests monkeypatch
   `_RETRY_DELAY` to 0), never `main`'s injected `sleep`, whose calls tests count.
   Used by:
   - `save_cursor` — around `os.replace`; still raises on final failure.
   - the startup cursor read in `main` — around `read_text`; a final failure still
     propagates (as today; starting at 0 would replay the whole file).
2. **Single save site in `main`** — the line loop no longer saves. Both mid-burst
   exits leave the loop with `break` and an exit code:
   - stdout error on `print` → `code = 1`, cursor **not** yet advanced past that line;
   - `RESULT:` line → `code = 0`, cursor advanced past it.

   After the loop: `if cursor > start:` save once, then `if code is not None: return code`,
   then the unchanged idle check and `sleep`. This gives exactly one save per burst,
   never writes an unmoved cursor, and covers both exit paths without extra code.
   The file-gone, parent-gone and idle exits return before this point and do not save.
3. **Give-up handling** — the single save is wrapped in `try/except OSError`
   (covers the temp write and the replace). The first failure per process prints one
   `WARNING:` line to **stderr** (stdout is the Monitor's event stream), guarded by
   `contextlib.suppress(OSError)` in case stderr is closed too. `warned` is a local of
   `main` (no module-global state). No retry on quiet polls.

Trade-off (accepted in the issue): after a kill or uncaught exception a restart
repeats at most the last burst; after a give-up it repeats everything since the
last successful save. Nothing is ever skipped. The fixed `.cursor.tmp` name stays;
a leftover after a failed replace is harmless.

## Files

| File | Change |
|------|--------|
| `tools/jenkins_watch_follow.py` | modify — `_retry`, constants, `save_cursor`, startup read, loop restructure, module docstring |
| `tests/tools/test_jenkins_watch_follow.py` | modify — new tests; `_BrokenStdout` gains `ok_writes` |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | modify — line 139 mentions `<file>.cursor.tmp` |

No files created besides these plan files. No changes under `src/`.

## Steps

1. Retry `PermissionError` on the cursor replace and the startup read (`_retry`).
2. One save per burst in `main`, give-up without crashing, module docstring, and
   `tool-inventory.md` (the follower also writes `<file>.cursor.tmp`).

## Out of scope

`tools/jenkins_watch.py`, other temp-file writes in `tools/`, the follower copies in
sibling repos (re-synced by the existing chore).
