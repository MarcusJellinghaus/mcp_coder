<!--
title: Hub: per-repo extras — GitHub link, chore issues, Verify, session without an issue
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude, verify]
step: F12
depends_on: [F1]
blocks: []
-->

**Blocked by** {{F1}}. Part of epic {{EPIC}} (step F12).

## Purpose

Per-repo chores still need a terminal or a browser: opening the repo, finding its chore issues, checking its setup, opening a plain session on `main`. After this issue each repo row of the settings dialog offers these four, so day-to-day repo housekeeping starts from the hub too.

## Scope

All in H1's repo settings dialog (entries registered in `REPO_SETTINGS`, next to F1's toggles), one row per configured repo (`[coordinator.repos.*]`). Each extra is an action module plus one registration line; per-repo settings go under F12's own key in `hub.json`.

- **GitHub link** (R-101): opens the repo's `repo_url` in the browser.
- **Chore issues** (R-102): a per-repo label, default `chores`, editable in the dialog (stored in `hub.json`). "Chores (N)" opens a list of open issues with that label: number, title, status; double-click opens the issue on GitHub. Data from the issue cache (labels are in `IssueData`), no extra GitHub call. Listing only: chores get no session or dispatch from the label.
- **Verify** (R-103): runs `mcp-coder verify --project-dir <dir>` for that repo in a separate console window (or captured into the log view; settle in analysis), via `launch_process` / `execute_subprocess` from `mcp_coder.utils.subprocess_runner`. Reuses H1's global "Run verify" runner with an extra `--project-dir`.
  - Gap: `verify` checks a local checkout, and `config.toml` has only `repo_url` per repo. Recommended: use the standard no-issue session folder below (clone it first if missing). Settle in analysis.
- **Open session without an issue** (R-104): "Open session" with two choices — the standard folder (`<workspace_base>/<repo>_main`, reused, `git pull` on `main`) or a new one (`<repo>_main-2`…). IDE / assistant from F1's lookup table (defaults `vscode` / `claude`; D-06).
  - Reuse from `workflows/vscodeclaude/workspace.py`: `create_working_folder`, `setup_git_repo(folder, repo_url, None)`, `validate_setup_commands` / `run_setup_commands`, `update_gitignore`, `create_vscode_task`; `launch_vscode` from `session_launch.py`.
  - Gap: the session pipeline is issue-centric. `prepare_and_launch_session` takes `IssueData`; `get_working_folder_path`, `create_workspace_file` and `create_startup_script` require an issue number, title and status (window title, `SessionSpec`, status file, prompt). Add a no-issue variant (window title `[<repo> main]`, startup without a slash command, no status file) rather than faking an issue.
  - Such folders are not issue sessions: cleanup (F1) must never delete them; they are not counted against `max_sessions`. In the hub they are **repo-level facts** (`RepoRef` side, [data-model.md](../data-model.md) §4.1), never rows and never under an `IssueKey`. Settle in analysis whether they are recorded in the sessions file with `issue_number = None` (then every reader keyed by issue skips them) or kept out of it.

## Requirements covered

- R-101 Repo settings dialog: link to the repo on GitHub.
- R-102 Chore issues per repo, found by a configurable label.
- R-103 "Verify" per repo: runs `mcp-coder verify` for that repo.
- R-104 "Open session" per repo without an issue, in a standard folder or a new one.

## Out of scope

- The dialog itself, Show / Launch toggles, IDE / assistant lookup table: F1. An IDE / assistant setting (R-107): Phase 3.
- Global "Open config" / "Run verify": H1.
- Editing `config.toml` (by hand).

## Acceptance criteria

- [ ] Each repo row shows GitHub link, Chores (N), Verify and Open session.
- [ ] The chore label is configurable per repo, remembered in `hub.json`, default `chores`; the list comes from the cache.
- [ ] Verify runs for the chosen repo's folder without blocking the UI and its result is visible.
- [ ] Open session (standard) reuses `<repo>_main`, pulls `main`, runs the repo's setup commands and opens the IDE / assistant from F1's table; Open session (new) creates the next free folder.
- [ ] No-issue folders survive F1's cleanup cycle and do not count as issue sessions.
- [ ] Issue sessions launched by vscodeclaude behave exactly as before (existing tests green).
- [ ] One `hub_ui_integration` test: the repo dialog shows the four extras and the chores list opens, on scripted data (H1 fixtures).

## Decisions

- D-06 decided: IDE and assistant from F1's lookup table; no setting until a second option exists.
- Open, D-19 (settled here): which local folder per repo Verify and no-issue sessions use — a new per-repo config key, a folder under `workspace_base` cloned on demand (recommended above), or a no-issue variant of the session folder naming.
- Open: whether no-issue folders go into the sessions file, where Verify output is shown. Settle in analysis.
- The extras are entries in H1's `REPO_SETTINGS` (kinds `link` / `button`), so this step adds no dialog code of its own.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-101..R-104), `docs/hub/architecture.md` (§3 Extension points, §5 Persistence).
- Code: `src/mcp_coder/workflows/vscodeclaude/workspace.py`, `session_launch.py` (`prepare_and_launch_session`, `launch_vscode`), `session_setup.py`, `config.py` (`workspace_base`, `max_sessions`); `src/mcp_coder/cli/parsers.py` (`add_verify_parser`, `--project-dir`).
- Epic {{EPIC}}; depends on {{F1}} (repo settings dialog, session launch wiring).
