# Step 3 — `dry_run.py::start_test_job`; thin `execute_coordinator_test`

## LLM prompt

> Read `pr_info/steps/summary.md`, `.claude/knowledge_base/refactoring_principles.md` and this file. Implement step 3 only (steps 1–2 are done).
>
> Extract the Jenkins part of `execute_coordinator_test` into `workflows/coordinator/dry_run.py::start_test_job(repo_name, branch_name, log_level) -> DryRunJob`. The CLI keeps config creation, output formatting and the exception mapping. Retarget the `TestExecuteCoordinatorTest` patches.
>
> No behaviour change: the same OUTPUT lines and exit codes, and a repo config error is still reported before a credentials error. Run all checks and make one commit.

## WHERE

- New: `src/mcp_coder/workflows/coordinator/dry_run.py`
- `src/mcp_coder/cli/commands/coordinator/commands.py` (`execute_coordinator_test` only)
- `tests/cli/commands/coordinator/test_commands.py` (`TestExecuteCoordinatorTest` patches only)

## WHAT

```python
# workflows/coordinator/dry_run.py
"""Start the Jenkins integration-test job for a repo and branch (coordinator --dry-run)."""

class DryRunJob(NamedTuple):
    """The started test job."""
    job_path: str          # executor job path from the repo config
    queue_id: int          # Jenkins queue id returned by start_job
    url: str | None        # build URL, None if not known yet

def start_test_job(repo_name: str, branch_name: str, log_level: str) -> DryRunJob:
    """Start the executor job with the OS-specific test command.

    Raises:
        ValueError: If the repo config is missing or invalid.
    """
```

The name must not start with `Test`: pytest would try to collect it.

## HOW

1. Create `dry_run.py` with a module docstring and `logger = logging.getLogger(__name__)`.
2. Cut from `execute_coordinator_test` everything after the `create_default_config` block, up to and including the `try: status = client.get_job_status(...) / except: logger.debug(...); job_url = None` block, and paste it into `start_test_job`. The order stays: `load_repo_config` / `validate_repo_config` → asserts / `validated_config` → `get_jenkins_credentials()` → `JenkinsClient(...)` → template → params → `start_job` → status poll. Only these edits:
   - `args.repo_name` → `repo_name`, `args.branch_name` → `branch_name`, `args.log_level` → `log_level`.
   - End with `return DryRunJob(validated_config["executor_job_path"], queue_id, job_url)`.
3. Imports of `dry_run.py`:
   - `JenkinsClient`, `get_jenkins_credentials` from `...jenkins_operations.client`
   - `build_jenkins_label` from `...jenkins_operations.executor`
   - `load_repo_config`, `validate_repo_config` from `...utils.repo_config`
   - `TEST_COMMAND_TEMPLATES` from `.command_templates`
   - `NamedTuple`, `logging`
4. `execute_coordinator_test` becomes:

   ```python
   try:
       <create_default_config block, unchanged>
       job = start_test_job(args.repo_name, args.branch_name, args.log_level)
       output = format_job_output(job.job_path, job.queue_id, job.url)
       logger.log(OUTPUT, "%s", output)
       return 0
   except ValueError as e: (unchanged)
   except Exception as e: (unchanged: logger.error(f"Unexpected error: {e}"); raise)
   ```

   - Import with `from ....workflows.coordinator.dry_run import start_test_job`.
   - Remove `TEST_COMMAND_TEMPLATES` and `build_jenkins_label` from the `commands.py` imports if they are no longer used there (`build_jenkins_label` is used only by the test path).
   - `load_repo_config`, `validate_repo_config`, `JenkinsClient` and `get_jenkins_credentials` stay imported: `_collect_work` and `execute_coordinator_run` still use them until step 4.
5. `workflows/coordinator/__init__.py`: no change. The CLI imports `start_test_job` from the submodule.

## Tests (retarget only)

In `test_commands.py`, add `_DRY_RUN = "mcp_coder.workflows.coordinator.dry_run"` next to the existing constants.

In `TestExecuteCoordinatorTest`, both tests:
- `commands.JenkinsClient` → `f"{_DRY_RUN}.JenkinsClient"`
- `commands.get_jenkins_credentials` → `f"{_DRY_RUN}.get_jenkins_credentials"`
- `commands.load_repo_config` → `f"{_DRY_RUN}.load_repo_config"`
- `commands.create_default_config` stays on `commands`.

Leaving `commands.JenkinsClient` / `commands.get_jenkins_credentials` would be a silent no-op: `commands.py` still imports them, so the patch succeeds but replaces nothing.

`test_coordinator_test_error_logged_without_traceback` keeps `COMMANDS_LOGGER`: the "Unexpected error: …" line is still written by the CLI logger.

`test_execute_coordinator_run_creates_config_if_missing` is unchanged.

## ALGORITHM

```
CLI: if create_default_config(): log hints; return 1
     job = start_test_job(repo_name, branch_name, log_level)    # ValueError -> 1
     log OUTPUT format_job_output(job.job_path, job.queue_id, job.url); return 0
start_test_job: config = load + validate (ValueError first) -> credentials -> client
                -> command = TEST_COMMAND_TEMPLATES[os].format(log_level) -> start_job
                -> url = get_job_status(queue_id).url or None (debug log) -> DryRunJob
```

## DATA

`DryRunJob(job_path: str, queue_id: int, url: str | None)`.

## Verify

- Run all checks. The test count is unchanged.
- `TestExecuteCoordinatorTest` passes with patches on `dry_run`. Temporarily revert one patch to `commands.JenkinsClient` and confirm the test then fails (proof the patch is live); undo before committing.
- Commit message: `refactor(coordinator): extract start_test_job into workflows/coordinator/dry_run`.
