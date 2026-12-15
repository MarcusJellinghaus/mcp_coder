# Internal (mcp-coder repo only)

Files used in the mcp-coder repository itself but not relevant to target repos.

## icoder Launchers

| File | Purpose |
|---|---|
| `icoder_local.bat` | Launches iCoder using local venv for testing source changes |

## MLflow Tooling

Internal scripts for inspecting mcp-coder's own LLM call history during development:

| File | Purpose |
|---|---|
| `tools/mlflow/start_mlflow.sh` / `.bat` | Start the local mlflow tracking server |
| `tools/mlflow/get_mlflow_config.py` | Read mlflow config |
| `tools/mlflow/get_latest_mlflow_db_entries.py` | Inspect recent mlflow DB entries |
| `tools/mlflow/get_recent_mlflow_runs.py` | List recent mlflow runs |
| `tools/mlflow/inspect_mlflow_run.py` | Inspect a specific mlflow run |
| `tools/mlflow/search_mlflow_artifacts.py` | Search mlflow artifacts |
| `tools/mlflow/extract_permission_events.py` / `analyze_permission_events.py` | Harvest & analyse permission (denial) events |

See [`tools/mlflow/README.md`](../../tools/mlflow/README.md) for the full list.

## Other Internal Scripts

| File | Purpose |
|---|---|
| `tools/safe_delete_folder.py` | Safe folder deletion helper |
| `tools/jenkins_builds.py` (+ `.bat` / `.sh`) | List recent Jenkins builds with time, status, folder, job, build number and display name; defaults to the configured `executor_job_path` |
| `tools/jenkins_download_logs.py` (+ `.bat` / `.sh`) | Download console logs of recent Jenkins builds (default: failure, aborted, unstable), named by display name, plus an `index.csv` |
| `tools/jenkins_download_log.py` (+ `.bat` / `.sh`) | Download the console log of one Jenkins build, given job path and build number, to a chosen file; no default job |
| `tools/jenkins_classify_logs.py` (+ `.bat` / `.sh`) | Tag downloaded logs with issue ids from `tools/jenkins_issue_patterns.toml` and add target repo and package versions to `index.csv`; workflow in `tools/jenkins_issue_analysis.md` |
| `tools/jenkins_watch.py` (+ `.bat` / `.sh`) | Launcher; code in `mcp_coder.jenkins_tools.watch` (watch loop) and `mcp_coder.jenkins_tools.watch_cli` (command line). Watch one issue's, a list of issues' (`--issues`, also other repos as `owner/repo#N`; helper module `mcp_coder.jenkins_tools.watch_issues`) or all Executor builds and exit with one `RESULT:` line (your-turn, done, stuck, problem, stalled, idle, heartbeat, jenkins-error, unresolved, unwatched); saves and scans finished builds' logs; applies the `labels.json` label rule to the log label and the GitHub issue read (helper module `mcp_coder.jenkins_tools.watch_labels`); `--issues` also checks a `status-10` entry's PR (merged → `done … merged #<pr> into <base>`; closed / not found / ambiguous → your-turn; helper module `mcp_coder.jenkins_tools.watch_prs`); `--list` and `--inspect` modes; `--since MINUTES\|HH:MM[:SS]` (all builds or `--issues`) first reports the unresolved failures of that window (helper module `mcp_coder.jenkins_tools.watch_since`); `--output FILE` copies stdout to a new file for the follower (helper module `mcp_coder.jenkins_tools.watch_output`); `--epic N` (epic mode: watched set derived from the epic's sub-issues plus `--issues`; one `EVENT:` line per issue result, `waiting` / `heartbeat` events; ends at `RESULT: done <epic>` or `jenkins-error`; helper module `mcp_coder.jenkins_tools.watch_epic`); `--list` / `--inspect` still used by `/jenkins_watch`. Epic-mode and list-mode rules for `/epic_run`: `.claude/skills/epic_run/watch_list_mode.md` — update it with epic-mode or list-mode changes. Fallback until #1878; the skills run `mcp-coder watch` / `mcp-coder watch --follow` (`mcp_coder.utils.watch_follow`). |
| `tools/jenkins_watch_follow.py` (+ `.bat` / `.sh`) | Print the event lines (timestamped and `label:` lines) a `jenkins_watch.py --output` file gains, resuming from a `.cursor` file; exits after `RESULT:`, and with exit 3 when its parent is gone or after an idle limit. Fallback until #1878; the skills run `mcp-coder watch` / `mcp-coder watch --follow` (`mcp_coder.utils.watch_follow`). |
| `tools/jenkins_status_check.md` | Process: check recent Executor runs and decide which issues need action |

## Internal CI Workflows

| File | Purpose |
|---|---|
| `.github/workflows/langchain-integration.yml` | Tests mcp-coder's own langchain integration |
| `.github/workflows/publish.yml` | Publishes the mcp-coder package to PyPI |

## IDE Configuration

| File | Purpose |
|---|---|
| `.run/` | IntelliJ/PyCharm run configurations (IDE-specific local convenience) |
