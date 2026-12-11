# Step 1 — Run fakes via one fake requester; count only per-PR CI calls

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Only `tests/workflows/pr_health/test_checks_warm_cache.py` changes: no production code.
> This is a test-only change, so TDD means: change the test, run it, make it pass against the installed mcp-workspace.
> Then run the quality checks listed below and make one commit.

## WHERE

`tests/workflows/pr_health/test_checks_warm_cache.py` (only file changed).

## WHAT

New imports:

```python
from github.PaginatedList import PaginatedList
from github.WorkflowRun import WorkflowRun
```

(Tests may import PyGithub. `tests/workflows/create_pr/test_repository.py` already does. The import-linter `github_library_isolation` contract covers `mcp_coder.**` only.)

New module-level helpers (replacing `_gh_run()`):

```python
_RUN_UPDATED_AT = "2024-07-01T00:05:00Z"   # fixed, never now()

def _run_payload(number: int) -> dict[str, object]:
    """JSON of a completed, successful workflow run on PR ``number``'s head."""

_RUNS = [_run_payload(n) for n in (1, 2, 3)]

def _fake_requester() -> MagicMock:
    """A PyGithub requester that answers workflow-run listings from ``_RUNS``."""
```

Renamed test:

```python
def test_second_run_makes_no_per_pr_requests(self, tmp_path, monkeypatch) -> None
```

## HOW

Inside the test, replace `repo.get_workflow_runs.return_value = [_gh_run()]` with:

```python
requester = _fake_requester()
repo.url = "https://api.github.com/repos/owner/repo"
repo.get_workflow_runs.side_effect = lambda *a, **kw: PaginatedList(
    WorkflowRun, requester, f"{repo.url}/actions/runs", dict(kw), list_item="workflow_runs"
)
```

After `pr_manager` is created, attach the requester everywhere #479 might read it, in one chained assignment:

```python
repo._requester = repo.requester = pr_manager._github_client.requester = (
    pr_manager._github_client._Github__requester
) = requester
```

Assertions:

- First run: replace `assert repo.get_workflow_runs.call_count == 3` with
  `assert sum("head_sha" in c.kwargs for c in repo.get_workflow_runs.call_args_list) == 3`
- Second run: replace `repo.get_workflow_runs.assert_not_called()` with the same expression `== 0`.
- Keep every other assertion unchanged. Add none on listing calls or on `requester`.

Docstrings:

- Module: `"""Call-count acceptance: a warm second check_pr_health run makes no per-PR GitHub requests."""`
- Class: `"""With warm PR and branch caches, check_pr_health makes no per-PR GitHub requests."""`
- Comments say what the fake does and why: it serves both listing shapes, and its `updated_at` is fixed so the second run's listing matches the first. No issue numbers.

## ALGORITHM

`_fake_requester()`:

```text
requester = MagicMock(); requester.per_page = 30; requester.is_not_lazy = False
def request(verb, url, parameters=None, headers=None, **kw):
    if "actions/runs" not in url: raise AssertionError(f"unexpected request {url}")
    p = parameters or {}
    runs = [r for r in _RUNS if all(str(p[k]) == str(r[f]) for k, f in
            (("head_sha","head_sha"),("status","status"),("branch","head_branch")) if k in p)]
    return {}, {"total_count": len(runs), "workflow_runs": runs}
requester.requestJsonAndCheck.side_effect = request
```

`per_page = 30` (PyGithub's default) stops `PaginatedList` adding a Mock `per_page`. `is_not_lazy = False` only stops the eager `complete()` when the `WorkflowRun` is constructed. A `WorkflowRun` can still complete itself lazily through the fake: reading an attribute missing from the payload triggers a GET of the run's `url`, which contains `actions/runs`, so the fake answers it with a listing body. That is why `_run_payload` carries every field the code reads. The code comment on these two lines says exactly this. The `AssertionError` is a guard. `assess.py` swallows it, so a wrong endpoint shows up as wrong counts or a "Failed to check CI status" warning, not as an exception.

## DATA

`_run_payload(n)` returns (all JSON-serialisable; ISO strings, not datetimes):

```python
{
    "id": n,
    "name": "CI",
    "head_branch": f"{n}-fix",
    "head_sha": f"sha{n}",           # equals _gh_pr(n).head.sha
    "run_attempt": 1,
    "status": "completed",
    "conclusion": "success",
    "event": "pull_request",
    "path": ".github/workflows/ci.yml",
    "created_at": "2024-07-01T00:00:00Z",
    "updated_at": _RUN_UPDATED_AT,
    "url": f"https://api.github.com/repos/owner/repo/actions/runs/{n}",
    "html_url": f"https://github.com/owner/repo/actions/runs/{n}",
}
```

`repo.get_workflow_runs(head_sha="sha2")[:25]` → `[WorkflowRun(id=2)]`. `repo.get_workflow_runs()` → all three. `repo.get_workflow_runs(status="in_progress")` → `[]`.

## Precondition

If the first run does not reach 3 `head_sha=` calls, the fake is wrong (for example `WorkflowRun` construction fails on the Mock requester). Debug with `extra_args=[..., "-v", "-s"]`. If it still fails after fixing the fake, write one line to `pr_info/.blocked.txt` and stop.

## Probe: #479's own listing (acceptance criterion 3)

The real test reaches the requester only through the `side_effect` closure, so it never reads the attached `pr_manager._github_client.requester`. Check that path once with a throwaway probe, `.scratch/test_probe_1743.py`:

```python
from unittest.mock import MagicMock

from github.PaginatedList import PaginatedList
from github.WorkflowRun import WorkflowRun

# Verbatim copies of _RUN_UPDATED_AT, _run_payload, _RUNS and _fake_requester
# from tests/workflows/pr_health/test_checks_warm_cache.py: pytest's
# pythonpath is ["src"] only, so the probe does not import from `tests.`.
...


def test_requester_based_listing_yields_fake_runs() -> None:
    requester = _fake_requester()
    pr_manager = MagicMock()
    pr_manager._github_client.requester = requester  # attached as in the test
    url = "https://api.github.com/repos/owner/repo/actions/runs"
    runs = PaginatedList(
        WorkflowRun, pr_manager._github_client.requester, url,
        {"per_page": 100}, list_item="workflow_runs",
    )
    page = runs.get_page(0)
    assert [r.head_sha for r in page] == ["sha1", "sha2", "sha3"]
    assert all(r.updated_at is not None and r.run_attempt == 1 for r in page)
    assert [r.id for r in runs] == [1, 2, 3]
```

Run it with `run_pytest_check(extra_args=["-p", "no:cacheprovider", ".scratch/test_probe_1743.py"])`. If it passes, delete it with `delete_this_file`; it is never committed. If it fails with an assertion or a PyGithub error, fix `_fake_requester()` in the test, copy it into the probe again, and re-run both the probe and the targeted test. If it fails with `ModuleNotFoundError`/`ImportError`, the probe still imports something from `tests.` or a helper is missing: copy that helper in verbatim, then re-run. Don't change pytest config or `sys.path`.

## Quality checks (all must pass)

1. Targeted:
   `run_pytest_check(markers=[<unit filter from CLAUDE.md>], extra_args=["tests/workflows/pr_health/test_checks_warm_cache.py"])`
2. Full unit suite, once: `run_pytest_check(markers=[<unit filter>])`
3. `run_mypy_check`, `run_ruff_check`
4. `run_format_code`, then commit.

## Commit

`test(pr_health): count only per-PR CI calls in warm-cache test`, with body: run fakes go through a requester-backed `PaginatedList` so a repo-wide run listing doesn't break the test.
