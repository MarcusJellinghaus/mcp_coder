# Summary — #1541 Consolidate Jenkins code: dedupe `tools/` against `src/`

## Goal

Move all Python logic of the `tools/jenkins_*.py` scripts into `src/` and remove the
duplicates between `tools/` and `src/`. The scripts in `tools/` become thin launchers.
Command lines, stdout, `RESULT:` lines, exit codes, the exclusive-create `--output`
file and saved log file names stay unchanged: `/jenkins_watch`, `/epic_run` and the
Monitor depend on them. The `.sh`/`.bat` wrappers run the project `.venv` (editable
install), so `src` changes take effect without a release.

## Architectural / design changes

### New and extended homes

| Home | Gets | Why there |
|---|---|---|
| `mcp_coder/jenkins_operations/executor.py` (new) | `LABEL_SEPARATOR`, `SECTION_START_MARKER`, `SECTION_END_MARKER`, `build_jenkins_label`, `is_unnamed`, `find_waiting_build` | Conventions of the Executor job, shared by the coordinator (builds labels, prints markers, capacity gate) and the watcher/classifier (parses them). Pure Jenkins. |
| `mcp_coder/jenkins_operations/client.py` (extended) | `JenkinsCredentialsError`, `get_jenkins_credentials`, `create_jenkins_client` | One credentials path next to `get_jenkins_config`, which stays the low-level reader. |
| `mcp_coder/jenkins_operations/log_files.py` (new) | `INDEX_FILENAME`, `INDEX_COLUMNS`, `assign_filenames`, `write_index`, `save_log` | Reusable pieces of log download; `save_log` writes byte-exact (`newline=""`). `builds.py` stays I/O-free. |
| `mcp_coder/utils/repo_config.py` (extended) | `load_repo_config`, `validate_repo_config`, `configured_executor_jobs` | `[coordinator.repos.*]` readers. `user_config.py` (712 lines) has no room; `repo_config` may import `mcp_workspace_git`. |
| `mcp_coder/workflow_utils/label_transitions.py` (extended) | `LABEL_CHANGE` regex | The label-change log line pattern, next to its emitter (the other emitter is `cli/commands/set_status.py`). |
| `mcp_coder/workflow_utils/issue_helpers.py` (extended) | `ignore_reasons(label_names, blocked, ignore_labels)` | One ignore rule; `ignore_reason` delegates to it; the watcher needs every reason. |
| `mcp_coder/jenkins_tools/` (new package) | `builds`, `download_logs`, `download_log`, `classify_logs`, `watch`, `watch_cli`, `watch_labels`, `watch_issues`, `watch_prs`, `watch_since`, `watch_output` | Front-ends (argparse, formatting, `main`) and the watcher. One-to-one moves of the tools' files; only `watch_cli.py` is new (argparse/`main`/`run`, keeps `watch.py` well under 750 lines). |

### Layering

- `jenkins_operations` imports only `utils.log_utils` and `utils.user_config` (never the
  `mcp_coder.utils` package names, never `utils.repo_config`): `jenkins_independence`
  forbids the GitHub/git shims.
- `executor.py` imports `JenkinsClient` under `TYPE_CHECKING` only:
  `client -> builds -> executor -> client` would otherwise be a cycle (`builds.log_filename`
  uses `is_unnamed`).
- `jenkins_tools` sits beside `services | checks` (above `workflow_utils`) in import-linter
  `layered_architecture`, is a source module of `toolkits_isolation`, and is a tach module
  in layer `application` depending on `jenkins_operations`, `workflow_utils`, `utils`,
  `config`, `mcp_workspace_git`, `mcp_workspace_github`. `tests` gets it in `depends_on`.
- The watcher's repo-section matching stays in `jenkins_tools` (needs `RepoIdentifier`).

### Behaviour

- Unchanged: all output, exit codes (builds/download 0/1, watch 0/2/3, classify 0/1,
  `parser.error` 2), file names. Each caller keeps its own display-name matching
  semantics; the shared constants are interpolated literally (never `re.escape`d) so
  printed patterns such as `watching  - #43 -  in …` don't change.
- Intended changes:
  - Blank or whitespace Jenkins credentials give a clear message instead of a traceback.
    Builds/download exit 1; the watcher exits 3 instead of 1.
  - Tools and watcher print the same text:
    `Jenkins not configured: missing JENKINS_TOKEN. Set the environment variables or ~/.mcp_coder/config.toml [jenkins].`
    The coordinator keeps `Jenkins configuration incomplete. Missing: …`
    (documented in `docs/configuration/config.md`).
  - A `ValueError` while building `JenkinsClient` (e.g. a malformed server URL) is printed
    instead of a traceback: builds/download exit 1, the watcher exits 3 (step 2).
  - Downloaded logs are written byte-exact (`newline=""`): no `\r\r\n` on Windows, lone `\r` kept.
- `run()` in `watch_cli` does what the watcher's `__main__` block did, in order:
  `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`, `logging.disable(logging.ERROR)`,
  `sys.exit(main())`. Tests never call the real `run()` without undoing `logging.disable`.

### Credentials design

`get_jenkins_credentials()` raises `JenkinsCredentialsError(ValueError)` carrying
`missing: list[str]` (setting keys `server_url` / `username` / `api_token`); its message is
the coordinator's existing text. `create_jenkins_client()` maps `missing` to env names and
raises `ValueError("Jenkins not configured: …")`. The tools' single `make_client()`
(in `jenkins_tools/builds.py`) prints that message and returns `None`.

## Files

### Created
- `src/mcp_coder/jenkins_operations/executor.py`
- `src/mcp_coder/jenkins_operations/log_files.py`
- `src/mcp_coder/jenkins_tools/__init__.py`, `builds.py`, `download_logs.py`, `download_log.py`,
  `classify_logs.py`, `watch.py`, `watch_cli.py`, `watch_labels.py`, `watch_issues.py`,
  `watch_prs.py`, `watch_since.py`, `watch_output.py` (all but `__init__`/`watch_cli` moved from `tools/`)
- `tests/jenkins_operations/test_executor.py` (moved from `tests/cli/commands/coordinator/test_core_capacity.py`)
- `tests/jenkins_operations/test_client_credentials.py`
- `tests/jenkins_operations/test_log_files.py`
- `tests/jenkins_tools/__init__.py`, `conftest.py`, `test_builds.py`, `test_download_logs.py`,
  `test_download_log.py`, `test_classify_logs.py`, `test_watch.py`, `test_watch_cli.py`,
  `test_watch_github.py`, `test_watch_issues.py`, `test_watch_labels.py`,
  `test_watch_labels_github.py`, `test_watch_list.py`, `test_watch_prs.py`, `test_watch_since.py`
  (moved from `tests/tools/test_jenkins_*.py`)
- `tests/tools/test_jenkins_launchers.py`

### Modified
- `src/mcp_coder/jenkins_operations/client.py`, `builds.py`
- `src/mcp_coder/cli/commands/coordinator/core.py`, `commands.py`, `commands_vscodeclaude.py`,
  `__init__.py`, `command_templates.py`
- `src/mcp_coder/cli/commands/verify_jenkins.py`
- `src/mcp_coder/utils/repo_config.py`
- `src/mcp_coder/workflow_utils/label_transitions.py`, `issue_helpers.py`
- `tools/jenkins_builds.py`, `jenkins_download_logs.py`, `jenkins_download_log.py`,
  `jenkins_classify_logs.py`, `jenkins_watch.py` (become launchers)
- `tach.toml`, `.importlinter`, `vulture_whitelist.py`, `docs/repository-setup/internal.md`
- `tests/tools/conftest.py`, `tests/utils/test_repo_config.py`,
  `tests/workflow_utils/test_issue_helpers.py`, `tests/workflow_utils/test_label_transitions.py`,
  `tests/cli/commands/test_verify_jenkins.py`,
  `tests/cli/commands/coordinator/test_commands_output_lines.py`

### Deleted
- `tools/jenkins_watch_labels.py`, `jenkins_watch_issues.py`, `jenkins_watch_prs.py`,
  `jenkins_watch_since.py`, `jenkins_watch_output.py` (moved to `src`)
- `tests/cli/commands/coordinator/test_core.py` (its tests move), `test_core_capacity.py` (moved)

### Unchanged on purpose
`tools/jenkins_watch_follow.py` (stdlib-only), `tools/jenkins_issue_patterns.toml`,
the `.md` playbooks, the `.sh`/`.bat` wrappers, skills, `CLAUDE.md`,
`.claude/settings.local.json`, `pyproject.toml` (the `tools/**` `DOC201` ignore stays for
the remaining tools; moved code gets real `Returns:` sections, no new per-file ignore).

## Steps

1. `jenkins_operations/executor.py`: conventions + `find_waiting_build`
2. Credentials function + client factory; blank-credential fix in tools and watcher
3. `utils/repo_config.py`: load/validate + `configured_executor_jobs`
4. `workflow_utils`: `LABEL_CHANGE` pattern
5. `workflow_utils`: `ignore_reasons`
6. Builds and download tools into `jenkins_tools` + `log_files.py`; package wiring (tach, import-linter)
7. Classifier into `jenkins_tools`
8. Watcher helper modules into `jenkins_tools`
9. Watch loop + `watch_cli` (`main`, `run`); watcher launcher

## Checks (every step, before its commit)

```
mcp__mcp-tools-py__run_format_code
mcp__mcp-tools-py__run_pylint_check
mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
mcp__mcp-tools-py__run_lint_imports_check
mcp__mcp-tools-py__run_tach_check
mcp__mcp-tools-py__run_vulture_check
mcp__mcp-workspace__check_file_size
```

Notes for every step:
- Tests in `tests/tools` and `tests/jenkins_tools` use `monkeypatch.setattr`, so a missing
  patch target fails loudly — repoint, never delete, a failing patch.
- Moved code is now seen by vulture, pylint and mypy with real types: add vulture
  whitelist entries (with a path comment) only for genuine false positives; fix mypy
  errors instead of adding `# type: ignore`.
- Remove the `# type: ignore[import-not-found]` / `# pylint: disable=import-error`
  comments of sibling imports when code moves.
- Tach passes even without the new module entry; check the `tach.toml` diff by reading it.
