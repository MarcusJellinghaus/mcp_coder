# Summary — #1646: jenkins_watch_follow exits when its Monitor is gone

## Problem

`tools/jenkins_watch_follow.py` (the Monitor command behind `tools/jenkins_watch_follow.sh`) keeps polling after its Monitor ends:

- On Windows, ending the Monitor kills the wrapper's Git Bash, but the venv launcher and the interpreter keep running. The launcher is the follower's parent; the bash is its grandparent.
- `main()` returns only on `RESULT:` (0), on its file disappearing after a read (1) or on a stdout error (1). A watcher stopped with `TaskStop` never writes `RESULT:`, so the follower polls forever, and it keeps advancing the shared `<FILE>.cursor` while nobody reads its output.

## Design changes

Two new exits, both returning **exit code 3**:

1. **Parent liveness (primary exit).** `main()` takes a new injected `parent_alive: Callable[[], bool] | None = None`, next to `sleep`. When it is `None`, `main()` builds the default once at start with `make_parent_alive()`:
   - **Windows:** one `CreateToolhelp32Snapshot` builds a pid → parent-pid map. The ancestor is `os.getppid()`; if `sys.executable != sys._base_executable`, that parent is the venv launcher, so the ancestor moves one level up. The ancestor is opened once with `SYNCHRONIZE`, and each poll checks `WaitForSingleObject(handle, 0) == WAIT_TIMEOUT`. Ancestor not found or not openable → always True; the idle limit still ends the follower.
   - **POSIX:** `os.getppid()` is saved at start; the parent is alive while `os.getppid()` hasn't changed.
   - `make_parent_alive` is defined twice in a module-level `if sys.platform == "win32": … else: …`, so `ctypes` code exists only in the win32 branch. `mypy --strict` on Linux (CI) never sees it.
   - The check runs at the top of every poll, **before** reading. An orphan then exits without printing and without advancing the cursor.
2. **Idle limit (fallback exit).** A new module constant `IDLE_LIMIT_SECONDS = 35 * 60`. It must stay above every Monitor timeout: the skill's `timeout_ms` (30 min) and the 10-min cap under `-p`. A poll that doesn't advance the cursor adds one to an idle count; a poll that does resets it to 0. The count starts at the follower's own start, never from the file's mtime. When the count reaches `int(IDLE_LIMIT_SECONDS / POLL_SECONDS)`, `main()` returns 3. The limit is read inside `main()`, so tests can monkeypatch the constant.

No other behaviour changes. The wrappers `tools/jenkins_watch_follow.sh` and `.bat` stay unchanged. The module stays stdlib-only.

The skill treats exit 3 like any other non-zero follower exit: re-arm once.

## Files

| File | Change |
|---|---|
| `tools/jenkins_watch_follow.py` | modify: `IDLE_LIMIT_SECONDS`, `make_parent_alive()`, `parent_alive` parameter and idle counter in `main()`, docstring (exit 3, cursor note) |
| `tests/tools/test_jenkins_watch_follow.py` | modify: five new tests, a smoke test for `make_parent_alive()`, `parent_alive=lambda: True` passed in every existing test |
| `.claude/skills/jenkins_watch/SKILL.md` | modify: notices-table row for follower exit 3; `IDLE_LIMIT_SECONDS` note at step 1.4 |
| `docs/repository-setup/internal.md` | modify: the `tools/jenkins_watch_follow.py` row adds exit 3 |

No files are created or deleted. Unchanged: `tools/jenkins_watch_follow.sh`, `tools/jenkins_watch_follow.bat`, `pyproject.toml`.

## Steps

- [Step 1](./step_1.md): follower exits 3 when its parent is gone or after the idle limit, with tests and docs (one commit).
