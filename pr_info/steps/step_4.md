# Step 4 — Coordinator: change-detected repo-alerts log lines

## LLM prompt
Read `pr_info/steps/summary.md` (section "Coordinator") and this file. Implement step 4
only: the coordinator helper `log_repo_alerts` with its state file and the
`check_repo_alerts` flag from `run_dispatch_cycle` down to `_collect_work`, tests first.
One commit.

## WHERE
- `src/mcp_coder/workflows/coordinator/repo_alerts.py` (new)
- `src/mcp_coder/workflows/coordinator/cycle.py` — `run_dispatch_cycle`, `_run_cycle`,
  `_collect_work`
- `src/mcp_coder/cli/commands/coordinator/commands.py` — pass `check_repo_alerts=True`
- `tests/workflows/coordinator/test_repo_alerts.py` (new)
- `tests/workflows/coordinator/test_cycle.py` — flag plumbing
- `tests/cli/commands/coordinator/conftest.py` and `tests/workflows/coordinator/conftest.py`
  — autouse patch of `mcp_coder.workflows.coordinator.cycle.log_repo_alerts`
  (next to `_no_pr_health`), so no test calls GitHub or writes the real app-data dir
- `tests/cli/commands/coordinator/test_commands.py` — CLI passes `True`
- Docs: `docs/repository-setup/github.md` (move Dependabot alerts and Secret scanning
  alerts read permissions from "Required in the future" into the main table; add #1923 as
  a reader of the existing Code scanning alerts row), `docs/hub/data-model.md` §5.1 store
  table (coordinator state file).

## WHAT
```python
STATE_FILE_NAME = "coordinator_repo_alerts.json"

def repo_alerts_state_path() -> Path      # get_user_app_data_dir("mcp_coder") / STATE_FILE_NAME

def log_repo_alerts(
    repo_identifier: RepoIdentifier,
    manager: BaseGitHubManager,
    *,
    force: bool,
    enabled: bool,
) -> None
```
`cycle.py`: `run_dispatch_cycle(..., check_repo_alerts: bool = False)`,
`_run_cycle(..., check_repo_alerts: bool = False)`,
`_collect_work(..., check_repo_alerts: bool = False)` (keyword, after `records`).

## HOW
- In `_collect_work`'s `else:` (cache-success) branch, **after** `check_pr_health`
  (escalations are never lost): `log_repo_alerts(repo_identifier, issue_manager,
  force=force_refresh, enabled=check_repo_alerts)`. No `if` is added to `_collect_work`
  or `_run_cycle` (`_run_cycle` keeps its `noqa: C901` baseline, #1891).
- `IssueManager` is a `BaseGitHubManager`: reusing it shares the per-process repo GET.
- `get_repo_alerts`, `BaseGitHubManager`, `RepoIdentifier` come from
  `...mcp_workspace_github`; `summarize`, `alerts_line`, `unreadable_line` from
  `..pr_health.repo_alerts`.
- State file written with `mcp_coder.utils.fs.write_text`; read with `json.loads`; a
  missing or invalid file reads as `{}`. Writes are serialized by the dispatch lock (the
  cycle holds it).
- Never runs in the hub (flag default False), so no `BOT_PATH_LOGGERS` change.

## ALGORITHM
```
if not enabled: return
try: summary = summarize(get_repo_alerts(manager, force=force))
except Exception as exc: raise_if_rate_limited(exc); logger.info("... not read: %s", exc); return
state = load(path); key = repo_identifier.full_name
if state.get(key) == summary.signature: return
text = alerts_line(summary) or "no open alerts"  (+ "; " + unreadable_line when set)
logger.warning(...) if summary.total else logger.info(...)
state[key] = summary.signature; write (OSError → logger.info)
```

## DATA
State file: `{"owner/repo": "<signature>", ...}`. Log lines:
`Security alerts in owner/repo: 2 Dependabot (1 high), 1 secret` (WARNING),
`Security alerts in owner/repo: no open alerts; not readable: secret (403: ...)` (INFO).

## Tests (write first)
- `enabled=False` → `get_repo_alerts` not called, no file written.
- First run with alerts → one WARNING, state written; identical second run → no log.
- Severity change (medium → high) → WARNING again.
- Alerts clear → INFO; zero alerts with an unreadable kind → INFO.
- A `fetched_at` change alone → no log.
- Rate limit → re-raised; other error → INFO, state untouched.
- `force` is passed through to `get_repo_alerts`.
- `_collect_work` calls the helper after `check_pr_health` with `force=force_refresh`;
  `run_dispatch_cycle` without the flag passes `enabled=False` (hub Launch bot path);
  the CLI coordinator passes `check_repo_alerts=True`.
- State file under `tmp_path` (patch `repo_alerts_state_path`).
