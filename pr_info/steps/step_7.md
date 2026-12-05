# Step 7 — `run_launch_cycle(enabled_repos=...)` and `cleanup_stale_sessions(exclude_repos=...)`

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 7** as described in `pr_info/steps/step_7.md`. Write the tests first (`tests/workflows/vscodeclaude/test_cycle_hub.py` for the cycle and the cleanup test module for `exclude_repos`), then implement. With `enabled_repos=None` nothing changes. Run all checks. One commit.

## Goal

The hub's launch toggles (#1572). Sessions of a disabled repo are neither cleaned, restarted nor launched. They are still assessed and applied, and they still count against `max_sessions`.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`
- `tests/workflows/vscodeclaude/test_cycle_hub.py`, `tests/workflows/vscodeclaude/test_cleanup_retry.py` (or `test_cleanup.py`)

## WHAT

```python
# cycle.py
def run_launch_cycle(..., cached_issues_by_repo=None, enabled_repos: list[str] | None = None) -> LaunchCycleResult
def _repo_full_name(repo_name: str) -> str   # load_repo_config + repo_full_name_from_url; "" when no / unparseable repo_url

# cleanup.py
def cleanup_stale_sessions(workspace_base, assessments, dry_run=True, *, exclude_repos: frozenset[str] = frozenset()) -> dict[str, list[str]]
def _retry_to_be_deleted(workspace_base, assessments, exclude_repos: frozenset[str] = frozenset()) -> None
```

`enabled_repos` holds config section names (D-28 `repos.<name>`, the same name space as `repo_filter`). `exclude_repos` holds full names (`owner/repo`).

## HOW

- **Translate once**, in the cycle, only when `enabled_repos is not None`:
  ```
  full = {n: _repo_full_name(n) for n in repo_names}
  launch_names = [n for n in repo_names if n in enabled_repos and full[n]]      # unparseable repo_url = not enabled
  exclude = frozenset(f for n, f in full.items() if f and n not in launch_names) - {full[n] for n in launch_names}
  ```
  Otherwise `launch_names = repo_names` and `exclude = frozenset()`. Repos no longer in `config.toml` are never in `exclude`, so their sessions are not filtered out.
- **Assess and apply** over all sessions (unchanged). `current_count` keeps counting the active sessions of all repos (unchanged).
- **Cleanup**: `cleanup_stale_sessions(..., exclude_repos=exclude)`. Pass it only when non-empty, so the CLI call shape is unchanged.
- **Restart**: pass `{f: a for f, a in assessments.items() if repo_of.get(f) not in exclude}`, where `repo_of = {s["folder"]: s["repo"] for s in sessions_list}`. Restart already skips folders without an assessment. When `exclude` is empty, pass `assessments` itself.
- **Launch**: `_launch_for_repos(..., launch_names, ...)`. The "No repositories configured" check keeps using `repo_names`.
- **Cleanup stale pass**: skip pairs whose `session["repo"] in exclude_repos`, filtering the `get_stale_sessions` result.
- **Retry**: `_retry_to_be_deleted` receives the full assessment map plus `exclude_repos`. Only when `exclude_repos` is non-empty, it loads `{Path(s["folder"]).name: s for s in load_sessions()["sessions"]}`. It skips (DEBUG line, entry stays queued) every entry whose session repo is in `exclude_repos`. Entries without a session are retried as today. Loading only when needed keeps the existing retry tests independent of the sessions file.

## ALGORITHM (`_retry_to_be_deleted` addition)

```
by_name = {Path(s["folder"]).name: s for s in load_sessions()["sessions"]} if exclude_repos else {}
for folder_name in list(to_delete):
    session = by_name.get(folder_name)
    if session is not None and session["repo"] in exclude_repos: logger.debug(...); continue
    ... unchanged liveness / missing / guard / delete logic
```

## Tests (write first)

Cycle (`test_cycle_hub.py`, collaborators mocked on `cycle`; `load_repo_config` maps `repo1` → `owner/repo1`, `repo2` → `owner/repo2`, `bad` → `{"repo_url": "nonsense"}`):

- `enabled_repos=["repo1"]` → `process_eligible_issues` is called only for `repo1`. `cleanup_stale_sessions` gets `exclude_repos == {"owner/repo2"}`, and its `assessments` argument is the full, unfiltered map, including the `owner/repo2` session folders (`_retry_to_be_deleted` needs them to spare a disabled repo's live queued folder). Restart's assessment map has no `owner/repo2` folders. `apply_assessments` gets the full map.
- `max_sessions` counts the active `owner/repo2` sessions: with 1 active repo2 session and `max_sessions=1`, the at-capacity line is logged and `current_count == 1`.
- A session of `owner/gone`, a repo not in `config.toml`, stays in restart's map and is not in `exclude_repos`.
- `enabled_repos=["bad"]` → `bad` is not launched.

Cleanup (real `cleanup_stale_sessions` on `tmp_path`, set up like the existing tests in `test_cleanup.py` / `test_cleanup_retry.py`, with `get_sessions_file_path` patched):

- `exclude_repos={"owner/repo2"}`: a DELETE session of repo2 is neither deleted nor reported, and a DELETE session of repo1 is deleted.
- A queued `.to_be_deleted` folder whose session belongs to repo2 (inactive, confirmed) is not deleted and stays queued.
- A queued folder with no session left is still retried and deleted while `exclude_repos` is non-empty.

The fetch_missing=False SKIP for a repo no longer in `config.toml` is covered by step 3 and step 6. No extra test is needed here.

## DATA

`exclude_repos: frozenset[str]` of full names. The return values are unchanged.
