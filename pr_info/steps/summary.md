# Summary — #1969 feat(watch): summarise the logs of `--since` findings and of a start-check problem

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Goal

`mcp-coder watch` prints a log block (saved log path, error counts, label change,
match lines) today only for failures it sees finish while it runs. After this
change it also downloads, saves and summarises the log of:

- each `--since` finding (`unresolved …` line), the newest 5 of them, in modes
  `all`, `issues` and `epic`;
- the build behind a start-check `problem` (the newest build had already ended
  `failure` / `unstable` / `aborted` when the watch started), in every mode.

```
[HH:MM:SS] unresolved mcp_coder #1878: Windows-Agents/Executor #3174 unstable
  log: <log-dir>/jenkins_log_1878_implement_3174_<time>.txt (<n> lines; command section: lines a-b; error 0, decision 2, warning 3)
  label: status-06:implementing → status-07:code-review
  <numbered match lines>
```

## Architectural / design changes

1. **The watch can download logs (read-only).** Until now the watch only copied
   logs the hub's `JenkinsSource` had already put into `LogCache`. It now gets a
   `fetch_log: Callable[[str, int], str]` (`WatchBase.fetch_log`, a public
   attribute like `log_cache`). Default: `jenkins_console_output()` in
   `hub/core/watch/builds.py` — a closure that creates a `JenkinsClient` through
   `create_jenkins_client()` on its first call only, then calls
   `get_console_output`. Logs are read through
   `LogCache.get(job, n, True, fetch_log)`, the same pattern `JenkinsSource` uses.
   `create_watch` passes `fetch_log` through; `run_watch` is unchanged (it uses
   the default). Tests inject `FakeJenkins.get_console_output`.
2. **One save-and-scan helper.** `save_and_scan(build, text, log_dir, saved_at)`
   is split out of `failed_log_lines`; the live path (`failed_log_lines`) and the
   new download path (`fetched_log_lines`) both call it with the text in hand —
   no re-read of the cache file after a download.
3. **One block method for both new paths.** `Watch._log_block(out, build)` wraps
   `fetched_log_lines`. It is called
   - by `Watch._finding_lines(out)` (new; prints each finding line, then its
     block for the first `FINDING_LOGS` findings, then one info line for the
     rest), used by both `Watch._open` and `EpicWatch._open`;
   - by `Watch._start_check`, directly after the `newest …` line of a build with
     a bad end (inherited by `EpicWatch`).
4. **Block `label:` line = the log's own record.** The new blocks print
   `  label: <block.change>` (scrubbed; `A → B`, `A → A` or a bare label) when
   the log has a label change. It is independent of the GitHub-read `label:`
   line: it does not set `EntryState.logged` and suppresses nothing.
5. **Limit.** `FINDING_LOGS = 5` in `hub/core/watch/since.py` (next to
   `TRUNCATION_MARGIN`). Findings past it print bare, followed by one timestamped
   line `look-back: <n> older finding(s) without a log block`.
6. **Errors.** A failed download (`JenkinsError`), a save/read failure
   (`OSError`) or missing Jenkins config (`ValueError` from
   `create_jenkins_client()`) prints the existing
   `  log download failed: <error>` line; the result line still prints and the
   watch goes on. `_download_failed` takes `Exception`.
7. **Contract change.** WX-19, WX-24 and WX-28 are reversed for the watch only;
   #1872 decision 3 (no new Jenkins requests for builds that failed before
   start) still holds for the hub.

Output order is unchanged otherwise: each result line is directly followed by
its block, all before `RESULT:` (epic mode: before the `EVENT:` lines).
`--follow` forwards only timestamped lines and `  label:` lines, so the new
`  label:` lines and the info line reach the Monitor; `  log:` headers and match
lines stay in the file.

## Files to modify

| File | Change |
|---|---|
| `src/mcp_coder/hub/core/watch/builds.py` | `save_and_scan`, `fetched_log_lines`, `jenkins_console_output`; `failed_log_lines` uses `save_and_scan`; `_download_failed(exc: Exception)`; docstring |
| `src/mcp_coder/hub/core/watch/base.py` | `WatchBase.__init__(…, fetch_log=None)`; `self.fetch_log` |
| `src/mcp_coder/hub/core/watch/epic_watch.py` | `EpicWatch.__init__` passes `fetch_log`; `_open` calls `_finding_lines` |
| `src/mcp_coder/hub/core/watch/run.py` | `create_watch(…, fetch_log=None)` |
| `src/mcp_coder/hub/core/watch/since.py` | `FINDING_LOGS = 5`; module docstring |
| `src/mcp_coder/hub/core/watch/step.py` | `_log_block`, `_finding_lines`; `_open` and `_start_check` use them; module docstring |
| `tests/hub/core/watch/harness.py` | `create_watch(…, fetch_log=self.jenkins.get_console_output)` |
| `tests/hub/core/watch/test_run.py` | lazy default fetch; `create_watch` passes `fetch_log` |
| `tests/hub/core/watch/test_scenarios_all.py` | WC-01, WC-44, WC-92, WC-93, WC-94 updated; new finding / limit / failed-download tests |
| `tests/hub/core/watch/test_scenarios_issues.py` | WC-62, WC-68 updated |
| `tests/hub/core/watch/test_scenarios_epic.py` | WC-78 updated; new epic start-check test |
| `tests/hub/core/watch/test_scenarios_start.py` | WC-01 updated; new start-check label-line test |
| `docs/hub/watch-contract.md` | Saved logs list, line-format rows, WX-19/24/28, scenario rows |
| `.claude/skills/jenkins_watch/SKILL.md` | `problem` and `unresolved <n>` rows |

No new files or modules in `src/`. No new test modules.

## Steps

1. `step_1.md` — log fetching plumbing and the save-and-scan split (no output change).
2. `step_2.md` — log blocks for `--since` findings (all modes), with the limit.
3. `step_3.md` — log block for a start-check `problem` (all modes).
4. `step_4.md` — contract doc and `/jenkins_watch` skill.
