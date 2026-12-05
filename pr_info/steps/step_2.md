# Step 2 — Split `issue_stats.py`: logic to `workflows/coordinator`, thin CLI handler

## LLM prompt

> Read `pr_info/steps/summary.md`, `.claude/knowledge_base/refactoring_principles.md` and this file. Implement step 2 only (step 1 is done).
>
> Move the issue-stats helpers into `workflows/coordinator/issue_stats.py` with `move_symbol`. Extract `run_issue_stats(project_dir, *, filter_category, show_details) -> None` from the body of `execute_coordinator_issue_stats`. Reduce the CLI handler to `resolve_project_dir` → `run_issue_stats` → exit code. Move `test_issue_stats.py` with `move_file` and retarget the patch strings and logger names in `test_issue_stats_cli.py`.
>
> No behaviour change, no assertion changes. Run all checks and make one commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/issue_stats.py` (keeps only `execute_coordinator_issue_stats`)
- New: `src/mcp_coder/workflows/coordinator/issue_stats.py`
- `tests/cli/commands/coordinator/test_issue_stats.py` → `tests/workflows/coordinator/test_issue_stats.py` (`move_file`)
- `tests/cli/commands/coordinator/test_issue_stats_cli.py` (stays; retargeted)

## WHAT

`workflows/coordinator/issue_stats.py`:

```python
# moved unchanged (move_symbol)
def validate_issue_labels(issue: IssueData, valid_status_labels: set[str]) -> tuple[bool, str]: ...
def filter_ignored_issues(issues: list[IssueData], ignore_labels: list[str]) -> list[IssueData]: ...
def group_issues_by_category(issues, labels_config) -> dict[str, dict[str, list[IssueData]]]: ...
def truncate_title(title: str, max_length: int = 80) -> str: ...
def format_issue_line(issue: IssueData, repo_url: str, max_title_length: int = 80) -> str: ...
def display_statistics(grouped_issues, labels_config, repo_url, filter_category="all", show_details=False) -> None: ...

# new (extracted)
def run_issue_stats(project_dir: Path, *, filter_category: str, show_details: bool) -> None:
    """Print the issue statistics of the repository at project_dir.

    Raises:
        ValueError: If the GitHub repository URL cannot be determined.
    """
```

CLI `issue_stats.py`:

```python
def execute_coordinator_issue_stats(args: argparse.Namespace) -> int: ...  # same signature
```

## HOW

1. `move_symbol(source_file="src/mcp_coder/cli/commands/coordinator/issue_stats.py", symbol_names=[the six helpers], dest_file="src/mcp_coder/workflows/coordinator/issue_stats.py")`. If it errors, write one line to `pr_info/.blocked.txt` and stop.
2. New module boilerplate: a module docstring and `logger = logging.getLogger(__name__)`.
3. Cut the body of `execute_coordinator_issue_stats` after `logger.info(f"Project directory: {project_dir}")`, up to and including the `display_statistics(...)` call, and paste it into `run_issue_stats`:
   - This covers the repo identifier with its `raise ValueError`, the labels config, ignore labels, `IssueManager(project_dir).list_issues`, filter and "Filtered to" log, group, and display.
   - Only two edits inside it: `filter_category=args.filter` → `filter_category=filter_category`, and `show_details=args.details` → `show_details=show_details`.
4. Imports of the workflow module: `get_repository_identifier` (`mcp_coder.mcp_workspace_git`), `get_ignore_label_names`, `get_labels_config_path`, `load_labels_config`, `IssueData`, `IssueManager`, `BLOCKED_BY_DEPENDENCY`, `ignore_reason`, `Path`, `Any`. Use relative imports matching the package depth (`...config.label_config` etc.). No `argparse`.
5. The CLI handler becomes:

   ```python
   try:
       logger.info("Starting coordinator issue-stats command execution")
       project_dir = resolve_project_dir(args.project_dir)
       logger.info(f"Project directory: {project_dir}")
       run_issue_stats(project_dir, filter_category=args.filter, show_details=args.details)
       logger.info("Issue statistics command completed successfully")
       return 0
   except ValueError as e: (unchanged)
   except Exception as e: (unchanged, exc_info=True)
   ```

   - Import with `from ....workflows.coordinator.issue_stats import run_issue_stats`.
   - Remove imports that are now unused. Keep `argparse`, `logging` and `resolve_project_dir`.
   - Fix the module docstring: it describes only the CLI handler now (stale-name edit).
   - Keep the `Raises:` docstring section only if pydoclint still requires it (the handler catches `ValueError`). Drop it if ruff/pylint no longer flag its absence.
6. `cli/main.py` keeps `from .commands.coordinator.issue_stats import execute_coordinator_issue_stats` (unchanged).

## Tests (retarget only)

- `test_issue_stats.py`: `move_file` to `tests/workflows/coordinator/`. Import from `mcp_coder.workflows.coordinator.issue_stats`.
  - Extra allowed edit (the file is one directory shallower after the move): in the `test_labels_config` fixture, change `Path(__file__).parent.parent.parent.parent / "workflows" / "config" / "test_labels.json"` to `Path(__file__).parent.parent / "config" / "test_labels.json"`. Both resolve to `tests/workflows/config/test_labels.json`.
- `test_issue_stats_cli.py`:
  - Keep `ISSUE_STATS = "mcp_coder.cli.commands.coordinator.issue_stats"` for the CLI handler import.
  - Add `ISSUE_STATS_LOGIC = "mcp_coder.workflows.coordinator.issue_stats"`.
  - Patches of `get_repository_identifier`, `get_labels_config_path`, `load_labels_config`, `IssueManager` and `display_statistics` (both the literal strings and the `f"{ISSUE_STATS}.…"` forms) go to `ISSUE_STATS_LOGIC`.
  - `caplog.at_level(logging.INFO, logger=ISSUE_STATS)` in the three "Filtered to" tests becomes `logger=ISSUE_STATS_LOGIC`, because that line moved.
  - `test_returns_one_on_error` is unchanged: `resolve_project_dir` raises `ValueError` in the CLI.

## ALGORITHM

```
CLI: project_dir = resolve_project_dir(args.project_dir)
     run_issue_stats(project_dir, filter_category=args.filter, show_details=args.details)
     return 0   # ValueError -> 1; other Exception -> "Unexpected error" (exc_info) -> 1
run_issue_stats: identifier or raise ValueError -> labels config -> list open issues
                 -> filter + log -> group -> display_statistics(...)
```

## DATA

`run_issue_stats` returns `None` and prints via `display_statistics`, as today.

## Verify

- Run all checks. The test count is unchanged.
- `lint-imports` (`argparse_free_logic`) passes.
- A search for `cli.commands.coordinator.issue_stats.(get_repository_identifier|load_labels_config|IssueManager|display_statistics|get_labels_config_path)` in `tests` finds no matches.
- Commit message: `refactor(coordinator): move issue-stats logic to workflows/coordinator`.
