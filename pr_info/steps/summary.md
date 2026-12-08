# Summary — Hub: per-repo extras (GitHub link, chore issues, Verify, session without an issue) — #1581

Part of epic #1561 (step F12). Covers R-101..R-104.

## Goal

Each repo row of the hub's repo settings dialog (`hub/ui/repo_dialog.py`) gets five entries:

| Entry | Kind | Engine action? | Busy slot? |
|---|---|---|---|
| GitHub link | `link` | no (widget calls `webbrowser.open`) | no |
| Chores (N) | `chores` | no (widget opens a list dialog) | no |
| Chore label | `text` (`hub.json` → `repo_extras.<name>.chore_label`, default `chores`) | no | no |
| Verify | `button` → action `verify_repo` | yes, `scope="repo"`, `long_running` | yes (per repo) |
| Open session | `button` → action `open_repo_session` | yes, `scope="repo"`, `long_running` | yes (per repo) |

## Design decisions (KISS review applied)

- **No `workspace.py` split — departs from the issue (Plan step 2, Decisions table "split first"); issue owner to confirm.** Reason: only one annotation changes in `workspace.py`. The issue planned a split so code could be added to `workspace.py` (731/750 lines). This plan adds no lines there: the no-issue session reuses `create_startup_script` with `issue_number=None, status=""` — only its annotation changes to `int | None`. With `status=""`, `get_vscodeclaude_config` returns `None`, so the spec gets `commands=[]`, emoji `📋`, `is_intervention=False`.
- **Shared private core stays in `session_launch.py`.** Tests patch `session_launch.setup_git_repo`, `create_working_folder`, `validate_mcp_json`, `update_gitignore`, `validate_setup_commands`, so the core must look these names up through `session_launch`'s globals. `_prepare_checkout(folder, repo_url, branch, repo_cfg)` = `setup_git_repo` → `validate_target_repo` → setup commands → `update_gitignore`, extracted from `prepare_and_launch_session`. The issue path behaves exactly as before.
- **New module `workflows/vscodeclaude/repo_session.py`** holds the no-issue launch: `get_repo_folder_path`, `prepare_and_launch_repo_session`, `open_local_clone`. Never writes the sessions file → cleanup, `max_sessions` and issue-keyed readers never see it.
- **No-issue discriminator is `SessionSpec.issue_number is None`**: new branches in `render_banner` (new `REPO_BANNER_TEMPLATE`), `_claude_settings_ok` (always scans), `orchestrate` (bare `claude`, joined with the intervention branch).
- **Repo folder rule** (D-19): `local_path` from `[coordinator.repos.<name>]` → open-only (`launch_vscode(local_path)`, nothing written, no git, no Claude start); else `<workspace_base>/<sanitize_folder_name(section)>_repo`; neither → Open session and Verify disabled with a reason. One resolver `resolve_repo_folder` in `hub/core/actions/repo_extras.py` serves the actions and the `disabled` callbacks.
- **Existing standard folder**: non-empty + git → remote check (casefolded `full_name`), rewrite session files, launch; no `setup_git_repo`, no setup commands. Non-empty + not git → `ValueError`. `rmtree` only when this launch created the folder.
- **Verify** = `[*VERIFY_COMMAND, "--project-dir", folder]`, `cwd=folder`, `VERIFY_TIMEOUT_SECONDS`; `ok` = exit code 0; output in `payload`, shown by the existing `show_verify_output` through `UI_ACTIONS["verify_repo"]`. Disabled for `local_path`. Missing standard folder → `ok=False` "Open session first". The global `run_verify` stays unchanged.
- **`--no-launch`**: `open_repo_session` returns `ok=False`; the dialog disables buttons listed in `_LAUNCH_BUTTONS = frozenset({"open_repo_session"})`.
- **UI simplifications**: `_write` takes `value: Any` (shared by toggle and text); the chores list dialog is a small `QListWidget` dialog inside `repo_dialog.py`; the GitHub link is a `QLabel` whose `linkActivated` calls `webbrowser.open`.
- **Per-repo busy slot** is H1a's existing engine mechanism; F12 only sets `scope="repo"`. No `hub/core/engine.py` edit.
- **Chores value** is resolved in the `value` callback from `HubSnapshot.issues` (repo, open, label, casefolded) with `get_issue_status`; Show off → `"–"`. Callbacks never raise (errors become a reason string / `"–"`).

## Architectural changes

- `RepoRef` gains `local_path: Path | None = None` (last field); `_CONFIG_SCHEMA` gains `coordinator.repos.*.local_path` (`str`).
- `SessionSpec.issue_number` becomes `int | None` — a no-issue session spec is now a supported run-time shape.
- `hub/core/settings_ui.RepoSettingKind` gains `"chores"`; `REPO_SETTINGS` gains five entries (orders 40–80).
- `hub/core/actions.ACTIONS` gains two repo-scoped long-running actions.
- `hub/ui/repo_dialog.WIDGET_KINDS` gains `link`, `button`, `text`, `chores`; `UI_ACTIONS` gains `verify_repo`.
- New `hub.json` key family `repo_extras.<name>.chore_label`.

## Files

Created:
- `src/mcp_coder/workflows/vscodeclaude/repo_session.py`
- `src/mcp_coder/hub/core/actions/repo_extras.py`
- `tests/workflows/vscodeclaude/test_repo_session.py`
- `tests/hub/core/actions/test_repo_extras.py`
- `tests/hub/core/test_settings_ui_repo_extras.py`
- `tests/hub/ui/test_repo_extras_ui.py`

Modified:
- `src/mcp_coder/utils/user_config.py` (schema + template)
- `src/mcp_coder/hub/core/repos.py`
- `src/mcp_coder/workflows/vscodeclaude/types.py`
- `src/mcp_coder/workflows/vscodeclaude/templates.py`
- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`
- `src/mcp_coder/workflows/vscodeclaude/workspace.py` (annotation of `create_startup_script` only)
- `src/mcp_coder/workflows/vscodeclaude/session_launch.py` (`_prepare_checkout`)
- `src/mcp_coder/hub/core/actions/__init__.py`
- `src/mcp_coder/hub/core/settings_ui.py`
- `src/mcp_coder/hub/ui/repo_dialog.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py`
- `tests/workflows/vscodeclaude/test_session_setup_flow.py`, `test_session_spec.py`, `test_workspace_startup_script.py`
- `tests/utils/test_user_config_schema.py`, `tests/hub/core/test_repos.py`, `tests/hub/core/test_settings_ui.py`, `tests/hub/ui/test_repo_dialog.py`
- Docs: `docs/configuration/config.md`, `docs/hub/open-decisions.md`, `docs/hub/data-model.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/data-inventory/repo.md`, `docs/hub/data-inventory/session.md`, `docs/hub/requirements.md`

## Steps

1. `local_path` config + `RepoRef.local_path`
2. No-issue session spec at run time (`SessionSpec`, banner, settings scan, orchestrate)
3. Extract `_prepare_checkout` in `session_launch.py` (refactor, existing tests)
4. `repo_session.py`: no-issue launch, `local_path` open, cleanup survival
5. Hub actions `open_repo_session` / `verify_repo` + folder resolver
6. Repo settings entries (`settings_ui.py`)
7. Repo dialog widgets, chores list, `UI_ACTIONS["verify_repo"]`, `hub_ui_integration` test
8. Docs

## Checks per step

`mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_pytest_check` (fast unit set from `.claude/CLAUDE.md`, `-n auto`; plus `markers=["hub_ui_integration"]` for step 7), `mcp__mcp-tools-py__run_format_code` before the commit. No file may exceed 750 lines (`mcp__mcp-workspace__check_file_size`).
