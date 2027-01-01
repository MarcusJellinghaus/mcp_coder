# Step 2: skip issues whose step is already running in Jenkins

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Step 1 is done. Implement
> step 2 only: write the tests first, then the code and docs, and make the project's checks
> pass.

## WHERE

- `src/mcp_coder/jenkins_operations/executor.py`
- `src/mcp_coder/workflows/coordinator/core.py`
- `src/mcp_coder/workflows/coordinator/cycle.py` (711 of 750 lines: keep additions small)
- `docs/repository-setup/jenkins.md`, `docs/hub/data-model.md`, `docs/coordinator-vscodeclaude.md`

## WHAT

```python
# executor.py
def find_waiting_build(
    jenkins_client: JenkinsClient, job_path: str, running: list[BuildInfo] | None = None
) -> BuildInfo | None:  # appends all fetched running builds to `running`

# core.py
def _workflow_label(issue: IssueData) -> str | None:  # moved from cycle.py
def _drop_running_issues(
    repo_name: str, issues: list[IssueData], builds: list[BuildInfo]
) -> list[IssueData]:
```

## HOW

- `core.py` imports `BuildName`, `parse_build` from `...jenkins_operations.executor` and
  `BuildInfo` from `...jenkins_operations.models`.
- Move `_workflow_label` to `core.py`, use it in `dispatch_workflow` step 1 too, and import it
  in `cycle.py`.
- `cycle._collect_work`: replace the `checked` set with
  `running: dict[str, list[BuildInfo]]` (job URL → builds):
  ```python
  if job_url not in running:
      running[job_url] = []
      if find_waiting_build(jenkins_client, job_paths[job_url], running[job_url]):
          blocked.add(job_url)
  ```
  Call `_drop_running_issues(repo_name, eligible_issues, running[job_url])` right after
  `_drop_issue_conversation`, so it covers cache, PR-health and direct fetch. Mention it in
  the `_collect_work` docstring.
- `_run_cycle` and `_recheck_after_delay` are not changed. No extra Jenkins request.

## ALGORITHM (`_drop_running_issues`)

```
running = {parse_build(b): b.url for b in builds}
for issue in issues:
    label = _workflow_label(issue)        # None → keep (the loop reports it)
    url = running.get(BuildName(repo_name, number, WORKFLOW_MAPPING[label]["workflow"]))
    if url is None: keep
    else: log OUTPUT "Skipping issue #N in <repo>: <step> build already running (<url>)"
```

`repo_name` is the config name, which is what the build's LABEL contains.

## DATA

`_drop_running_issues` returns a new list in input order; the issue dicts are not mutated.

## Docs

- `jenkins.md`, "Executor Capacity Gate": a short paragraph on the guard (same repo, issue and
  step; builds read when the repo is collected).
- `data-model.md` §5.2, "Launch bot cycle": one sentence that the coordinator skips such an
  issue, so it produces no dispatch record.
- `coordinator-vscodeclaude.md`, "Coordinator partial dispatch": later runs skip the issue
  while that build runs.

## TESTS

- `tests/jenkins_operations/test_executor.py`: `running` receives all fetched builds, named
  and unnamed; still exactly one `get_recent_builds` call.
- `tests/workflows/coordinator/test_core_eligibility.py`, parametrized over one build:
  same repo, issue, step → dropped (with the OUTPUT line); other repo, issue or step → kept;
  unnamed build → kept.
- `tests/workflows/coordinator/test_cycle.py`: a running build `repo_a - #1 - implement - #7`
  with issues 1 and 2 at `status-05:plan-ready` → only 2 is dispatched, no record for 1, and
  the cycle does not fail. With only issue 1: nothing dispatched, no delay slept.

Existing request-sequence tests in `test_commands_capacity_gate.py` must pass unchanged.

Slow or integration tests: none.
