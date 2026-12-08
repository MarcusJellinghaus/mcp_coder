# Step 4 — `repo_session.py`: no-issue launch and `local_path` open

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only. Write the tests first, then the code. Run pylint, mypy and the fast pytest set, run the formatter, and make exactly one commit.

## WHERE

- New `src/mcp_coder/workflows/vscodeclaude/repo_session.py`
- New `tests/workflows/vscodeclaude/test_repo_session.py`

## WHAT

```python
REPO_FOLDER_SUFFIX = "_repo"

def get_repo_folder_path(workspace_base: str, section: str) -> Path:
    """<workspace_base>/<sanitize_folder_name(section)>_repo (never an issue folder name)."""

def prepare_and_launch_repo_session(
    folder: Path,
    repo_url: str,
    repo_vscodeclaude_config: RepoVSCodeClaudeConfig,
) -> int:
    """Prepare the standard repo folder and open VS Code with a bare `claude` session.

    Returns the VS Code pid. Never writes the sessions file.
    Raises ValueError for a non-empty non-git folder or a remote mismatch.
    """

def open_local_clone(local_path: Path) -> int:
    """Open VS Code on the user's clone; writes nothing, runs no git command."""
```

Private helpers: `_check_remote(folder, repo_url) -> None`, `_write_session_files(folder, repo_url) -> Path` (returns the workspace file).

Imports: `_prepare_checkout`, `launch_vscode` from `.session_launch`; `create_startup_script`, `create_vscode_task`, `create_working_folder`, `get_workspace_file_path`, `_remove_readonly` from `.workspace`; `sanitize_folder_name`, `get_repo_short_name` from `.config`; `is_git_repository`, `get_repository_identifier` from `mcp_coder.mcp_workspace_git`; `RepoIdentifier` from `mcp_coder.mcp_workspace_github`.

## ALGORITHM

```
prepare_and_launch_repo_session:
  if folder.exists() and any(folder.iterdir()):
      if not is_git_repository(folder): raise ValueError("<folder> exists with content but is not a git repository")
      _check_remote(folder, repo_url); created = False; fresh = False
  else: created = create_working_folder(folder); fresh = True
  try:
      if fresh: _prepare_checkout(folder, repo_url, None, repo_vscodeclaude_config)
      workspace_file = _write_session_files(folder, repo_url)
      return launch_vscode(workspace_file, None)
  except Exception: if created: shutil.rmtree(folder, onerror=_remove_readonly) (log a failed cleanup); raise

_check_remote: remote = get_repository_identifier(folder); expected = RepoIdentifier.from_repo_url(repo_url).full_name
               if remote is None or remote.full_name.casefold() != expected.casefold(): raise ValueError(...)

_write_session_files:
  ident = RepoIdentifier.from_repo_url(repo_url); short = get_repo_short_name({"repo_url": repo_url})
  script = create_startup_script(folder_path=folder, issue_number=None, issue_title="", status="",
                                 repo_name=short, issue_url=ident.https_url, is_intervention=False)
  create_vscode_task(folder, script)
  ws = get_workspace_file_path(str(folder.parent), folder.name)
  ws.write_text(json.dumps({"folders": [{"path": str(folder.resolve())}],
                "settings": {"window.title": f"{short} - repo session", "task.allowAutomaticTasks": "on"}}, indent=4) + "\n", "utf-8")

open_local_clone: if not local_path.is_dir(): raise ValueError("local_path <p> is not a folder"); return launch_vscode(local_path)
```

No status file, no `add_session`, no `SESSIONS_LOCK` / `DETECTION_LOCK`. The window title must not contain `[#`.

## DATA

Returns the VS Code pid (`int`). Folder name e.g. `mcp_coder_repo`; workspace file `<workspace_base>/mcp_coder_repo.code-workspace`.

## Tests (write first)

Patch on `repo_session`: `_prepare_checkout`, `launch_vscode`, `is_git_repository`, `get_repository_identifier`, `create_startup_script` (or `workspace.get_mcp_coder_install_path` + `workspace.platform.system`), `shutil.rmtree` where needed.

- `get_repo_folder_path("C:/ws", "my.repo")` → `Path("C:/ws/my-repo_repo")`.
- Missing folder → created, `_prepare_checkout(folder, url, None, cfg)` called, workspace file has absolute folder path and a title without `[#`, `launch_vscode(ws, None)` called.
- Existing empty folder → `_prepare_checkout` called; when it raises, the folder still exists (no `rmtree`).
- Missing folder + `_prepare_checkout` raises → folder removed, exception re-raised, `launch_vscode` not called.
- Existing git folder, matching remote (different case) → `_prepare_checkout` **not** called, session files written, launched.
- Existing git folder, other remote → `ValueError`, nothing launched, folder and its files untouched.
- Existing non-empty non-git folder → `ValueError`, nothing launched, folder untouched.
- Sessions file unchanged after a launch: patch `sessions.add_session` / check `load_sessions()` with the vscodeclaude conftest's sessions-file isolation.
- `open_local_clone(tmp_path)`: directory listing (recursive) identical before/after, `launch_vscode(tmp_path)` called, `is_git_repository` / `_prepare_checkout` / `shutil.rmtree` not called; missing path → `ValueError`.
- Cleanup survival (G2 functions, real calls, workspace_base = `tmp_path`, `<tmp>/coder_repo/file.txt` present, no sessions): `cleanup_stale_sessions(str(tmp_path), {}, dry_run=False)`, `_retry_to_be_deleted(str(tmp_path), {})` leave the folder in place; `warn_orphan_folders(str(tmp_path), "owner/coder", 1, set(), set())` logs no warning (caplog).
