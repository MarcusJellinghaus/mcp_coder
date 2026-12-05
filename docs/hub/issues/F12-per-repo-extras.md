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
- **Repo folder** (D-19), one per repo, used by Verify and Open session:
  - `local_path` set in `[coordinator.repos.<name>]` (new optional `FieldDef(str)` in `_CONFIG_SCHEMA`, `utils/user_config.py`; read next to the other keys in `load_repo_config`) → that folder, the user's own clone (e.g. `local_path = 'C:\Users\Marcu\Documents\GitHub\mcp_coder'`). The hub never clones, pulls or deletes there. Checked before each use: exists, `is_git_repository`, `origin` resolves to the same `full_name` as `repo_url` (`RepoIdentifier`, casefolded, so ssh / https spellings match). Fails → error in the repo dialog, Verify and Open session disabled for that repo; no fallback to the standard folder.
  - Else the hub-owned standard folder `<workspace_base>/<sanitize_folder_name(repo short name)>`, e.g. `C:\Users\Marcu\Documents\VSCC\mcp_coder` (issue sessions stay `VSCC\mcp_coder_<n>`). Missing → cloned (`setup_git_repo(folder, repo_url, None)`, branch `main`); clone fails → error, nothing runs. Present → `git pull` of the checked-out branch; no checkout, stash or reset. Pull fails (local changes, diverged, offline) → warning in the dialog and a hub log line "pull failed: <reason>; using the folder as it is", then Verify / the session runs on the unchanged folder.
  - Collision guard: the name has no `_<n>` suffix, so `get_working_folder_path` never hands it to an issue session and `warn_orphan_folders` (`^<repo>_<n>(-folder\d+)?$`) never matches it. Cleanup (`cleanup_stale_sessions`) acts only on sessions-file entries and `.to_be_deleted` names; the hub adds the standard folder to neither. Before use the hub refuses (error, no clone / pull) when the folder exists with an `origin` of another repo, or its name is in `.to_be_deleted` (a retry would delete it) — covers repos `foo` and `foo_2` (issue 2 of `foo`) and two owners with the same repo name.
- **Verify** (R-103): runs `mcp-coder verify --project-dir <repo folder>` in a separate console window (or captured into the log view; settle in analysis), via `launch_process` / `execute_subprocess` from `mcp_coder.utils.subprocess_runner`. Reuses H1's global "Run verify" runner with an extra `--project-dir`.
- **Open session without an issue** (R-104): "Open session" opens the repo folder. IDE / assistant from F1's lookup table (defaults `vscode` / `claude`; D-06). The repo's setup commands run in the standard folder only.
  - Reuse from `workflows/vscodeclaude/workspace.py`: `create_working_folder`, `setup_git_repo(folder, repo_url, None)`, `validate_setup_commands` / `run_setup_commands`, `update_gitignore`, `create_vscode_task`; `launch_vscode` from `session_launch.py`.
  - Gap: the session pipeline is issue-centric. `prepare_and_launch_session` takes `IssueData`; `get_working_folder_path`, `create_workspace_file` and `create_startup_script` require an issue number, title and status (window title, `SessionSpec`, status file, prompt). Add a no-issue variant (window title `[<repo> main]`, startup without a slash command, no status file) rather than faking an issue. Settle in analysis which session files (`.vscode/tasks.json`, `.gitignore` entry) go into a `local_path` folder.
  - No-issue sessions are not issue sessions: cleanup (F1) never deletes their folder; they don't count against `max_sessions`. In the hub they are **repo-level facts** (`RepoRef` side, [data-model.md](../data-model.md) §4.1), never rows and never under an `IssueKey`. Settle in analysis whether they are recorded in the sessions file (recommended: not recorded; the folder is known from config). If recorded, then with `issue_number = None`, and every issue-keyed reader (`build_assessments`, `get_stale_sessions`, the orphan scan, `get_session_for_issue`, status, the `max_sessions` count) skips them.

## Requirements covered

- R-101 Repo settings dialog: link to the repo on GitHub.
- R-102 Chore issues per repo, found by a configurable label.
- R-103 "Verify" per repo: runs `mcp-coder verify` for that repo, in the repo's folder.
- R-104 "Open session" per repo without an issue, in the repo's folder.

## Out of scope

- The dialog itself, Show / Launch toggles, IDE / assistant lookup table: F1. An IDE / assistant setting (R-107): Phase 3.
- Global "Open config" / "Run verify": H1.
- Editing `config.toml` (by hand).

## Acceptance criteria

- [ ] Each repo row shows GitHub link, Chores (N), Verify and Open session.
- [ ] The chore label is configurable per repo, remembered in `hub.json`, default `chores`; the list comes from the cache.
- [ ] Without `local_path`: the first Verify / Open session clones `<workspace_base>/<sanitized repo>`; later uses pull it; a failed pull shows a warning and still runs on the unchanged folder.
- [ ] With `local_path`: that folder is used and never cloned, pulled or deleted; a missing folder, a non-git folder or another repo's clone shows an error and nothing runs (no fallback).
- [ ] The standard folder is refused (error) when it holds another repo's clone or is listed in `.to_be_deleted`.
- [ ] Verify runs in the repo folder without blocking the UI and its result is visible.
- [ ] Open session runs the repo's setup commands (standard folder only) and opens the IDE / assistant from F1's table.
- [ ] The repo folder survives F1's cleanup cycle (incl. `.to_be_deleted` retry and orphan scan), does not count against `max_sessions` and never appears as an issue session.
- [ ] Issue sessions launched by vscodeclaude behave exactly as before (existing tests green).
- [ ] One `hub_ui_integration` test: the repo dialog shows the four extras and the chores list opens, on scripted data (H1 fixtures).

## Decisions

- D-06 decided: IDE and assistant from F1's lookup table; no setting until a second option exists.
- D-19 decided: one folder per repo — `local_path` if configured (validated, never touched), else the hub-owned standard folder `<workspace_base>/<sanitized repo>` (clone on first use, pull before each use, a failed pull warns and continues). Rejected: a new numbered folder per repo (no use case); `local_path` only (needs config first); standard folder only (no own clone).
- Open: whether no-issue sessions go into the sessions file (recommended: no), where Verify output is shown, which session files go into a `local_path` folder. Settle in analysis.
- The extras are entries in H1's `REPO_SETTINGS` (kinds `link` / `button`), so this step adds no dialog code of its own.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-101..R-104), `docs/hub/architecture.md` (§3 Extension points, §5 Persistence).
- Code: `src/mcp_coder/workflows/vscodeclaude/workspace.py` (`get_working_folder_path`, `setup_git_repo`), `session_launch.py` (`prepare_and_launch_session`, `launch_vscode`), `session_setup.py`, `config.py` (`workspace_base`, `max_sessions`, `sanitize_folder_name`), `cleanup.py`, `sessions.py` (`warn_orphan_folders`), `helpers.py` (`.to_be_deleted`); `src/mcp_coder/utils/user_config.py` (`_CONFIG_SCHEMA`), `utils/repo_config.py` (`load_repo_config`); `src/mcp_coder/cli/parsers.py` (`add_verify_parser`, `--project-dir`).
- Epic {{EPIC}}; depends on {{F1}} (repo settings dialog, session launch wiring).
