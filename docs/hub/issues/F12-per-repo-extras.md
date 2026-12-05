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
- **Chore issues** (R-102): a per-repo label, default `chores`, editable in the dialog (stored in `hub.json`). "Chores (N)" opens a list of open issues with that label (number, title, status; double-click opens the issue), from the issue cache. Listing only: no session or dispatch from the label.
- **Repo folder** (D-19), used by Verify and Open session:
  - `local_path` set in `[coordinator.repos.<name>]` (new optional key in `_CONFIG_SCHEMA`, read by `load_repo_config`) → that folder, used as is.
  - Else `<workspace_base>/<sanitized repo>` (no `_<n>` suffix, so it never collides with an issue folder).
- **Open session without an issue** (R-104): reuse `prepare_and_launch_session` (`session_launch.py`) with the issue optional. New: the folder above, no slash command at startup, no status file. Git setup (`setup_git_repo`) runs unchanged for the standard folder. **Behaviour difference (stated):** with `local_path` set, the git setup step is skipped. The folder is the user's own working copy, so the hub never checks it out or pulls it. Settle in analysis whether the session is recorded in the sessions file. If it is, cleanup, `max_sessions` and the issue-keyed readers must ignore it.
- **Verify** (R-103): H1's Run verify with `--project-dir <repo folder>`.

## Requirements covered

- R-101 Repo settings dialog: link to the repo on GitHub.
- R-102 Chore issues per repo, found by a configurable label.
- R-103 "Verify" per repo: runs `mcp-coder verify` for that repo, in the repo's folder.
- R-104 "Open session" per repo without an issue, in the repo's folder.

## Out of scope

- The dialog shell (H1); Show / Launch toggles (F1). An IDE / assistant setting (R-107): Phase 3.
- Global "Open config" / "Run verify": H1.
- Editing `config.toml` (by hand).

## Acceptance criteria

- [ ] Each repo row shows GitHub link, Chores (N), Verify and Open session.
- [ ] The chore label is configurable per repo, remembered in `hub.json`, default `chores`; the list comes from the cache.
- [ ] Without `local_path`: Open session prepares `<workspace_base>/<sanitized repo>` through the existing launch steps (incl. `setup_git_repo`) and opens it without a slash command.
- [ ] With `local_path`: that folder is used; no clone, checkout or pull runs there.
- [ ] Verify runs `mcp-coder verify --project-dir <repo folder>` without blocking the UI; its result is visible.
- [ ] The repo folder survives F1's cleanup cycle and does not count against `max_sessions`.
- [ ] Issue sessions launched by vscodeclaude behave exactly as before (existing tests green).
- [ ] One `hub_ui_integration` test: the repo dialog shows the four extras and the chores list opens, on scripted data (H1 fixtures).

## Decisions

- D-19 decided: one folder per repo: `local_path` if configured, used as is; else `<workspace_base>/<sanitized repo>`, prepared by the existing launch steps.
- Open, settle in analysis: whether no-issue sessions go into the sessions file; where Verify output is shown.
- The extras are entries in H1's `REPO_SETTINGS` (kinds `link` / `button`), so this step adds no dialog code of its own.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-101..R-104), `docs/hub/architecture.md` (§3 Extension points, §5 Persistence).
- Code: `workflows/vscodeclaude/session_launch.py` (`prepare_and_launch_session`), `workspace.py` (`setup_git_repo`), `utils/user_config.py` (`_CONFIG_SCHEMA`), `utils/repo_config.py` (`load_repo_config`).
- Epic {{EPIC}}; depends on {{F1}} (repo settings entries, session launch wiring).
