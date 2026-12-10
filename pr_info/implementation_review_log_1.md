# review-implementation review log 1

## Round 1 — 2026-12-10

**Findings**:

src/mcp_coder/hub/core/settings.py:165 — high — The branch forks from e121d035, before #1736 (#1723) merged to main. Main's `SettingsStore` already has `load_problem` as a `SettingsLoadProblem` dataclass, `log_load_problem()`, `.bak` recovery and `.corrupt-<ts>` copies. This branch's `_load`, `_corrupt` and `load_problem: str` conflict with all of that. The rebase has to (a) count a `.bak` restore as "file loaded", so migration runs when it has no marker, (b) set the marker in memory on a reset to defaults, and (c) keep a single load-problem record on main's type.
src/mcp_coder/hub/core/launch_notices.py:28 — high — Once rebased onto #1736, `logger.warning("%s", store.load_problem)` logs the `SettingsLoadProblem` repr rather than its `text()`. It also repeats the notice that main's `engine.start()` already logs through `self._store.log_load_problem()`. Log the notice once, through `.text()`, on a logger that `hub-launch.log` accepts; the acceptance criterion requires the reset notice in both hub.log and hub-launch.log.
src/mcp_coder/hub/core/cycles/launch_bot.py:146 — medium — `load_repo_config(repo)` now runs outside the `try/except ValueError`. Before, `bot_config_error` caught a ValueError from it, for example a wrong-typed `github_credentials_id` / `executor_os` (keys the registry does not check) or a config.toml edited between the registry's mtime check and this read. Now the ValueError escapes `_usable_repos` and fails the whole bot cycle for every repo instead of skipping the one repo. It also escapes `settings_ui._no_job_path_reason` / `_bot_value` in Settings → Repos…. The fix is to move the call back inside the `try`.

**Decisions**:

escalate

**Changes**:

escalate

**Escalate reason**: Two high findings need a rebase onto main past #1736 (#1723), and a rebase rewrites history, so it can't be a file-change task. Resolving the conflicts is also a design call: replace the branch's `_load`/`_corrupt`/`load_problem: str` with main's `SettingsLoadProblem`, `.bak` recovery and `log_load_problem()`. After the rebase: a `.bak` restore counts as a loaded file (so migration runs when the marker is missing), a reset to defaults sets the marker in memory, the reset notice is logged once via `.text()` to both hub.log and hub-launch.log, and the duplicate warning in `launch_notices.py:28` goes. After that, apply one medium fix: in `launch_bot.py:146`, move `load_repo_config(repo)` back inside the `try/except ValueError` so one bad repo config skips that repo instead of failing the whole bot cycle and the Settings → Repos… dialog.
