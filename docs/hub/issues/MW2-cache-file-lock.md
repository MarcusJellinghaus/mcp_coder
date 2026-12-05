<!--
title: Cross-process file lock on the GitHub cache files
repo: MarcusJellinghaus/mcp-workspace
labels: [enhancement, github]
step: MW2
depends_on: []
blocks: [H1b, G6]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step MW2).

## Purpose

Several processes write the cache files in `<user app data>/mcp_coder/coordinator_cache/<repo>.{issues,prs,branches}.json`:
- the mcp-coder hub, including its Launch bot;
- `mcp-coder coordinator`;
- Jenkins jobs that set labels (`github_issue_set_status` → `issues/status.py` → `set_issue_labels_in_cache`);
- the MCP server itself.

`_save_cache_file` (`caching/_store.py`) is atomic (unique temp file + `os.replace`), so no file is ever torn. But each read-modify-write is unguarded, and the last writer wins. After this issue, concurrent writers no longer lose each other's updates.

## Where updates get lost today

1. **`get_all_cached_issues`** (`issues/cache.py`) loads in step 1, makes network calls for seconds or minutes, then saves its whole `cache_data` in step 6. That overwrites any label write or single-issue refresh made in between. A lock around the save alone doesn't fix this: the save must reload and merge under the lock.
2. **`update_issue_labels_in_cache` / `set_issue_labels_in_cache`** (`issues/cache_labels.py`): load → modify → save. Short, but unguarded.
3. **`_save_fetched_issues`** (`issues/cache.py`): reload → merge → save, unguarded.
4. **`PullRequestCache.save()`** (`caching/pull_requests.py`), **`BranchLookupCache.save()`** and **`invalidate_branch_entry`** (`caching/branches.py`): reload → merge → save, unguarded.
5. **Label-definition cache** (`caching/labels.py`): writes the whole entry without merging, so concurrent writers store the same data. Locking it is optional.

`_store.py` itself has no read-modify-write; it only offers `load_json` / `_save_cache_file`. The lock goes there, and the sites above use it.

## Scope

- **Lock primitive:**
  - mcp-coder-utils has no lock helper, and `filelock` is not a dependency.
  - mcp-workspace already has one: `traffic_log._try_lock` / `_unlock` (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere, non-blocking with retries).
  - Extract it into a stdlib-only module, e.g. `mcp_workspace/utils/file_lock.py`, with a context manager `file_lock(path, timeout)`. `traffic_log` reuses it; it must stay stdlib-only.
  - Public API: mcp-coder uses the same helper, through its `mcp_workspace` shim, for its dispatch lock (G6, held for a whole coordinator cycle) and single-instance lock (H1b) (D-29). So it supports a non-blocking acquire (`timeout=0` → raises or returns "not acquired" at once) and is not limited to cache saves; "never across network calls" is a rule for the cache sites, not for the helper.
  - Alternative: add `filelock`. Settle in analysis.
- **Sidecar lock file** `<cache file>.lock`: locking the data file itself conflicts with `os.replace` on Windows. OS locks are released when a process dies, so there are no stale-lock PIDs to clean up.
- **Threads:** the hub calls from worker threads. The lock must exclude other threads of the same process too: a per-path `threading.Lock` in front of the OS lock.
- **`_store.py`:** add `cache_lock(path)`, which wraps `file_lock` with the shared timeout. `_save_cache_file` stays lock-free; callers hold the lock around reload → merge → save.
- **Never hold the lock across network calls.** Only the final reload-merge-save runs under it.
- **Merge rule for `get_all_cached_issues` step 6:**
  - Under the lock, reload the file.
  - Keys this call wrote (incremental / open list, additional issues, re-reads, MW1 link fetches) take this call's version.
  - Every other key takes the disk version. That keeps label writes and single-issue refreshes made in between.
  - On a full refresh, keys missing from the open list (and not put back) are dropped, as today.
  - Metadata (`last_checked`, cursor, `last_full_refresh`, `version`) comes from this call.
  - A label write on a key this call fetched is lost until the next incremental refresh. Labelling moves `updated_at`, so that refresh picks it up.
  - The rule needs one "keys written this call" set, threaded through steps 2–5b2.
- **Timeout:** short, e.g. 5 s, as one constant. When it runs out:
  - the label helpers log a warning and skip (they never raise);
  - `get_all_cached_issues` returns its result unsaved and logs a warning;
  - the PR and branch `save()` skip.
- **MW1:** `refresh_issue_in_cache` (MW1) writes through the same locked helper. Whichever of MW1 and MW2 lands second adapts.

## Requirements covered

- **W-2**: cross-process lock on cache files. Needed for R-63 (hub and `mcp-coder coordinator` together) and for the hub writing labels into the cache (F4).

## Out of scope

- Dispatch lock and single-instance lock themselves: mcp_coder G6 and H1b (architecture, Concurrency); they use this helper.
- Schema or content changes to the caches: MW1.

## Acceptance criteria

- [ ] One lock helper, stdlib-only (or `filelock`, as decided), public and exported. `traffic_log` uses it, and `tests/github_operations/test_traffic_log.py` passes unchanged. A non-blocking acquire on a held lock fails at once; a killed holder's lock is free again.
- [ ] Every read-modify-write in `issues/cache.py`, `issues/cache_labels.py`, `caching/pull_requests.py` and `caching/branches.py` runs under `cache_lock`.
- [ ] No network call runs while a cache lock is held (asserted in a test with a mocked manager).
- [ ] A label written between the load and the save of `get_all_cached_issues` survives the save, for an issue this call did not fetch.
- [ ] Two processes (`multiprocessing`) each set labels on 50 different issues of one cache file. All 100 updates are present.
- [ ] Lock timeout: label helpers and `save()` skip with a warning; `get_all_cached_issues` returns unsaved. Nothing raises.
- [ ] Tests: `tests/github_operations/caching/test_store.py` (acquire, release, timeout, sidecar path), `issues/test_cache_update.py`, `issues/test_cache_refresh.py`, `caching/test_pull_requests_snapshot.py`, `caching/test_branches.py`.
- [ ] Merged to `main` (mcp_coder installs mcp-workspace unpinned from GitHub, no version bump).

## Decisions

- Architecture "Concurrency": the dispatch lock lives in mcp-coder; the cache file lock lives here.
- Open, for analysis:
  - stdlib helper vs. `filelock`;
  - timeout value;
  - whether the label-definition cache is locked too.

## Dependencies / references

- Read first (mcp_coder repo): `docs/hub/mcp-workspace-improvements.md` (W-2), `docs/hub/architecture.md` (Concurrency, Risks).
- Code: `caching/_store.py`, `issues/cache.py` (`get_all_cached_issues`, `_save_fetched_issues`), `issues/cache_labels.py`, `caching/pull_requests.py` (`save`), `caching/branches.py`, `traffic_log.py` (`_try_lock`, `_unlock`).
- Epic {{EPIC}}. Blocks {{H1b}} (single-instance lock) and {{G6}} (dispatch lock). Pairs with {{MW1}} (`refresh_issue_in_cache`).
