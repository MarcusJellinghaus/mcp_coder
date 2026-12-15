# Summary — #1899 feat(hub): headless, read-only engine setup for `mcp-coder watch`

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Goal

A factory in `hub/core/app.py` that builds a headless, read-only `HubEngine` for a set of
watched issues: sources and assessment only — no cycles, no actions, no log handlers, no
writes to `hub.json`. No CLI command here (that is #1876).

## Architectural / design changes

1. **D-27 amended by D-31.** A read-only headless engine is allowed for `mcp-coder watch`
   only (no cycles, no actions, no writes to `hub.json` / `hub.log`). `hub --headless`
   stays forbidden. `architecture.md` §1, §7 and D-26's rationale follow.

2. **Settings that never persist.** `MemorySettingsStore(SettingsStore)` in
   `hub/core/settings.py` overrides `_persist_locked` and `start_writer` with no-ops. It
   loads the real `hub.json` once (launch toggles come from it); every update, the
   launch-defaults migration and `close()` stay in memory.

3. **Source switches as constructor parameters** (defaults = today's behaviour, so the
   registered `sources.SOURCES` instances and the hub window are unchanged):
   - `IssueCacheSource(keys=None, launch_preview=True)` — the watched numbers of each repo
     are added to `extra_issues` (a closed watched issue stays in `snapshot.issues` after
     a full refresh); `launch_preview=False` skips `LAUNCH_PREVIEW`.
   - `BuildRefreshSource(keys=None)` — `keys()` replaces `ctx.active_keys`.
   - `PrHealthSource(keys=None, select=None)` — `keys()` replaces the displayed keys as
     candidates; `select(key, issue)` is applied next to `is_assessed` on every poll.
   - `keys` is `Callable[[], frozenset[IssueKey]]`, so sources always read the current
     watched set.

4. **`WatchScope`** (in `app.py`): the single, lock-protected holder of the watched keys.
   `set_keys(keys)` canonicalises them through the registry, returns the keys of repos
   that are not configured, and — only when the canonical set changed — writes
   `favourites.local` and the per-repo Show settings through `store.update`. The engine's
   existing settings-change handler then refreshes the issue cache for newly shown repos.
   An empty set is all-builds mode: Show on only for repos with an `executor_job_path`,
   `favourites.local = []`.

5. **`watch_sources(scope, *, clock)` + `build_watch_engine(...)`** next to `build_engine`
   in `app.py`. Fresh source instances (no `CpuSource`; `RateLimitSource` and
   `BudgetIntervalPolicy` kept), `cycles=[]`, `actions=[]`, no log handlers,
   `HubOptions()` (`no_launch=False`). Fixed in-memory overrides (`view_mode=active`, all
   `filters.show_*` on, `column_filters={}`, `prs.unlinked="none"`) are applied before the
   engine is constructed. Returns `(engine, scope)`; the caller calls
   `scope.set_keys(keys)` (gets the unknown keys) and then `engine.start()`.

No new modules in `src/`; nothing in `hub/core` imports Qt or Textual. `JenkinsSource` is
built in exactly one place (`watch_sources`) so #1876 / #1873 can add the stall threshold
there.

## Files

Modified:

- `src/mcp_coder/hub/core/sources/issue_cache.py` (step 1)
- `src/mcp_coder/hub/core/sources/build_refresh.py` (step 2)
- `src/mcp_coder/hub/core/sources/pr_health.py` (step 3; must stay ≤ 750 lines)
- `src/mcp_coder/hub/core/settings.py` (step 4)
- `src/mcp_coder/hub/core/app.py` (steps 5, 6)
- `docs/hub/open-decisions.md`, `docs/hub/architecture.md` (step 7)

Created:

- `tests/hub/core/sources/test_issue_cache_watch.py` (step 1)
- `tests/hub/core/sources/test_build_refresh_watch.py` (step 2)
- `tests/hub/core/sources/test_pr_health_watch.py` (step 3)
- `tests/hub/core/test_settings_memory.py` (step 4)
- `tests/hub/core/test_watch_scope.py` (step 5)
- `tests/hub/core/test_app_watch.py` (step 6)

## Steps

1. `IssueCacheSource`: `keys` and `launch_preview` switches.
2. `BuildRefreshSource`: `keys` switch.
3. `PrHealthSource`: `keys` and `select` switches.
4. `MemorySettingsStore`.
5. `WatchScope`.
6. `watch_sources` and `build_watch_engine`.
7. Docs: D-31 and the `architecture.md` edits.
