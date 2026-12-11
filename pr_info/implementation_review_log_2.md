# review-implementation review log 2

## Round 1 — 2026-12-11

**Findings**:

`src/mcp_coder/hub/core/engine.py:264` — medium — The launch-defaults migration runs only once, in `start()`, and `launch_notices.apply_settings_notices` skips it when `config.toml` had an error at that moment (the same happens when `registry_provider()` raises). The registry provider re-reads `config.toml` whenever its modification time changes. So if the user fixes `config.toml` while the hub is running, cycles start at once with the new per-repo default on for every repo the user never set, and the marker is still unset. With `launch.interactive` already on, sessions start in repos that never had them. Preventing exactly that is the reason for the migration. Run the migration on the first registry read without a `config_error`, for example in `tick()` while the migration is still pending.
`src/mcp_coder/hub/core/cycles/launch_bot.py:419` — low — `_track_pickup` calls `load_labels_config(get_labels_config_path())` inside `_with_warning` on every run, carry-overs included, and outside any `try`. If the labels config is broken, the dispatch's handled `failed` summary turns into an unhandled cycle exception, and that run's replacement issues are lost. Carry-over runs, which never read the config before, now fail too. Catch the `ValueError` and skip the waiting rule for that run.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/engine.py (around line 264), stop running the launch-defaults migration only once in start(). While the migration is still pending, retry it in tick() on the first registry read that has no config_error. This covers both a config.toml error and a registry_provider() exception at start. Mark the migration done only after it has actually run, so no cycle can apply the new per-repo default to repos the user never set. Add a test: start with a config_error, then fix the config, then tick. The migration must run before any launch cycle dispatches with the new default.
- In src/mcp_coder/hub/core/cycles/launch_bot.py (around line 419), wrap the load_labels_config(get_labels_config_path()) call in _track_pickup in a try/except ValueError. On failure, skip the waiting rule for that run instead of raising. The dispatch's failed summary and that run's replacement issues must not be lost, and carry-over runs must not fail. Add a test with a broken labels config that checks the cycle completes and keeps the replacement issues.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
