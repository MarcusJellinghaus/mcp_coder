# Summary — #1513 jenkins_watch: end the watch when the next step is a human's or the issue is done

## Goal

`tools/jenkins_watch.py` ends the watch as soon as the issue's status label says the next
step is a human's (`your-turn`), the issue is done (`done`), or a bot label sits unchanged
for the coordinator timeout (`stuck`). Today it ignores the label and idles 20 min.

New results (all exit 0):

| Result | When |
|---|---|
| `your-turn <label>` | human step: 01, 04, 07, 91, any `failure: true` label, 10 after the timer, an ignore label, several status labels, an unknown `status-*` label, no status label (two reads) |
| `done <label or closed>` | `internal_id` `merged`, or the issue is closed |
| `stuck <label>` | `bot_pickup` / `bot_busy` unchanged for `COORDINATOR_IDLE_MINUTES` (10) |

`problem`, `idle`, `stalled`, `heartbeat`, `jenkins-error` are unchanged; `problem` wins.

## Architecture / design changes

**One helper module next to the watcher: `tools/jenkins_watch_labels.py`.** It holds
- the log parsing moved out of the watcher unchanged (`LOG_PATTERNS`, `scan_log`,
  `command_section`, `label_change`, `log_filename`, `inspect_log`, ...), so the watcher
  ends below 600 lines; `inspect_log` now returns `(saved, label)`;
- the label rule, read at runtime from `labels.json` (no hard-coded labels):
  `load_labels()`, `status_labels()`, `ignore_labels()`, `decide()`, `next_commands()`,
  `timeout_result()` — pure functions over the raw `workflow_labels` entries;
- the GitHub read: `github_setup()` returns a `GitHubCheck` (or a note explaining why the
  watch runs on logs only); `GitHubCheck.read()` returns an `IssueRead` or raises
  `GitHubReadError`; `GitHubCheck.waiting_build()` wraps `find_waiting_build()`;
  `current_status()` merges the log label and the GitHub read (`updated_at` guard).

**Watcher (`tools/jenkins_watch.py`)** keeps the polling loop and the CLI. Additions:
- first check downloads the newest finished build's log even on success, then applies the
  label rule (skipped with `--watch-only`);
- after builds finish: inspect each, `problem` first, then GitHub read, then `decide()`;
- one quiet timer: the existing `last_active` check. Limit = `COORDINATOR_IDLE_MINUTES`
  while the GitHub check works and a label is known, else `--idle` (as today). When the
  10-min limit fires, a waiting executor build restarts it, else `stuck` / `your-turn`;
- one 5-min GitHub schedule serves both "read every 5 min while nothing runs" and
  "retry every 5 min after a failed read";
- all-builds mode: each finished build's log label goes through `decide()`; only a
  `failure: true` label ends the watch, others print a line;
- `next: <commands>` line before `RESULT:` for `your-turn`; `RESULT:` stays last
  (`logging.disable(logging.ERROR)` silences library logs);
- `watch(..., github=None)`: loop tests pass a fake object with `read()` / `waiting_build()`
  and `executor_job`, so only the helper's own tests fake `load_repo_config`,
  `IssueManager`, the cache functions, the token lookup and `find_waiting_build`.

**`labels.json`:** new attribute `bots_follow_up: true` on `status-10:pr-created` only
(keeps watching, prints `PR created`; becomes `your-turn` when the timer fires).

**Imports:** the helper imports `mcp_coder.mcp_workspace_github`,
`mcp_coder.config.label_config`, `mcp_coder.utils.user_config`,
`mcp_coder.cli.commands.coordinator.core` (module-level, accepted). The watcher imports the
helper like `tools/jenkins_download_log.py` imports `jenkins_builds`
(`# type: ignore[import-not-found]  # pylint: disable=import-error`). Tests patch the helper
through the module object imported by bare name (`importlib.import_module("jenkins_watch_labels")`).

## Decisions

- One helper module (log parsing + labels + GitHub), not two.
- Label rule order exactly as in the issue: closed → ignore label → merged (any status label
  with `internal_id` `merged`) → several labels → pickup/busy/follow-up keep watching → else
  `your-turn`.
- No status label: `your-turn none` only after two consecutive good reads without one;
  with an ignore label at once (`your-turn none (blocked)`).
- `docs/repository-setup/claude-permissions/design-concept.md` is not changed: it has no
  jenkins_watch description, only the allow-list entry `jenkins_watch.sh`, which stays valid.

## Files

Created:
- `tools/jenkins_watch_labels.py`
- `tests/tools/test_jenkins_watch_labels.py` (moved log tests + label rule + GitHub read)
- `tests/tools/test_jenkins_watch_github.py` (watch loop with a fake GitHub check)

Modified:
- `tools/jenkins_watch.py`
- `tests/tools/test_jenkins_watch.py`
- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/labels_schema.md`
- `tests/config/test_label_config.py`
- `.claude/skills/jenkins_watch/SKILL.md`
- `docs/repository-setup/internal.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/processes-prompts/claude_cheat_sheet.md`

## Steps

1. `labels.json`: `bots_follow_up` on status-10 (+ schema doc, test)
2. Move log parsing into `tools/jenkins_watch_labels.py`; `inspect_log` returns `(saved, label)`
3. Label rule in the helper (`load_labels`, `decide`, `next_commands`, `timeout_result`, ...)
4. GitHub read in the helper (`github_setup`, `GitHubCheck`, `IssueRead`, `current_status`)
5. Watcher: log-label results (first check, `your-turn` / `done`, `next:`, all-builds mode)
6. Watcher: GitHub check, quiet timer, `stuck`, `main` wiring and notes
7. Docs, skill and module docstring

## Size limits

Every touched Python file stays below 600 lines (CI fails above 750; no allowlist entry):
watcher ≈ 560, helper ≈ 450, each test file below 600.
