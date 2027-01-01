# Step 8: split `_collect_work`

Pure refactor: no behaviour change, log texts included.

## LLM prompt

> Read `pr_info/steps/summary.md`, `pr_info/steps/step_8.md` and
> `.claude/knowledge_base/refactoring_principles.md`. Implement step 8 only.
> Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py` only.

## WHAT

```python
class _CapacityGate(NamedTuple):
    """Capacity state shared across repos."""
    jenkins_client: JenkinsClient
    blocked: set[str]                       # the caller's set
    job_urls: dict[str, str]                # configured path -> job URL
    job_paths: dict[str, str]               # job URL -> first configured path
    running: dict[str, list[BuildInfo]]     # job URL -> running builds

def _check_capacity(gate: _CapacityGate, job_path: str) -> str:
    """Return the job URL; checks each job once and adds busy ones to blocked."""

def _read_issues(
    repo_name: str, repo_identifier: RepoIdentifier, issue_manager: IssueManager,
    force_refresh: bool, cache_refresh_minutes: int,
) -> tuple[list[IssueData], list[IssueData]] | None:
    """Return (all, eligible) issues, or None to skip the repo."""

def _collect_repo(
    config_index: int, repo_name: str, gate: _CapacityGate, labels: LabelCatalogue,
    *, force_refresh: bool, cache_refresh_minutes: int,
    records: list[DispatchRecord] | None, check_repo_alerts: bool,
) -> list[tuple[IssueData, _Repo]]:
```

`_collect_work` keeps its signature: load the catalogue and
`cache_refresh_minutes`, build the gate, extend `work` per repo.

## HOW

- Move the code unchanged; each `continue` becomes `return []`.
- Phase order in `_collect_repo`: config → capacity gate → managers → cached read
  and filter → multiple-label check → park selection → PR health and re-filter →
  alerts → issue-conversation filter → running-build filter → parking → work items.
- Split the long docstring: each helper describes its own part, briefly.
- The issue requires: `_collect_work`, `_check_capacity`, `_read_issues` and
  `_collect_repo` have ruff C901 ≤ 8 (check with rule `C901` and
  `lint.mccabe.max-complexity=8`), and `cycle.py` stays under 750 lines (check the
  file size). `_run_cycle` is not split.

## ALGORITHM (`_collect_work`)

```
for index, repo_name in enumerate(repo_names):
    work.extend(_collect_repo(index, repo_name, gate, labels, ...))
return work
```

## DATA

Unchanged.

## TESTS

- No new tests: the existing coordinator tests cover each phase and must pass
  unchanged (`tests/workflows/coordinator/`, `tests/cli/commands/coordinator/`).
- Slow / integration: none.
