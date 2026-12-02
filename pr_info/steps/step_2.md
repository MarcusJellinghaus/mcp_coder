# Step 2: PR check helper `tools/jenkins_watch_prs.py` (TDD)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests in `tests/tools/test_jenkins_watch_prs.py` first, then the helper
> module `tools/jenkins_watch_prs.py`. Don't connect it to the watcher yet; step 3
> does that. Run pylint, mypy (strict covers `tools/` and tests), pytest (fast unit
> tests, `-n auto`). Format with `run_format_code`, then make exactly one commit.

## WHERE

- New: `tools/jenkins_watch_prs.py`
- New: `tests/tools/test_jenkins_watch_prs.py`

## HOW (imports)

```python
# Sibling scripts in tools/; resolved at runtime via sys.path[0].
from jenkins_watch_labels import (  # type: ignore[import-not-found]  # pylint: disable=import-error
    GitHubReadError, IssueRead, Labels, status_labels,
)
from mcp_coder.mcp_workspace_github import (
    BranchLookupCache, IssueBranchManager, PullRequestCache, PullRequestManager,
    create_empty_issue_data,
)
from mcp_coder.workflow_utils.rate_limit import as_rate_limit
```

Never import `jenkins_watch` or `jenkins_watch_issues` (step 3 makes
`jenkins_watch_issues` import this module). Module docstring: what the PR check does
and returns (the table in the summary), and that it is list mode only.

## WHAT

```python
# mcp-workspace's DUPLICATE_PROTECTION_SECONDS (mcp_workspace/constants.py): an open-PR
# snapshot younger than this is reused, so two reads this far apart see a fresh one.
FOLLOW_UP_SECONDS = 60
NO_PR = "no open PR"
AMBIGUOUS = "PR lookup ambiguous"

@dataclass
class PrState:
    """What the PR check remembers about one entry for the run."""
    number: int | None = None          # remembered open PR
    branch: str | None = None          # its head branch (find_pr looks up by branch)
    pending: tuple[str, float] | None = None   # (NO_PR | AMBIGUOUS, first seen, monotonic)
    verdict: tuple[str, str] | None = None     # (result, detail) for check_labels
    failing: bool = False              # "PR check failed" printed, not yet recovered

class Watched(Protocol):
    """The Entry fields the check uses (avoids importing jenkins_watch_issues)."""
    name: str
    issue: int
    pr: PrState

def follow_up_label(labels: Labels, names: list[str]) -> str | None:
    """The single status label if it has bots_follow_up, else None."""

def head_matches(issue: int, branch: str) -> bool:
    """re.search(rf"(^|/){issue}[-_]", branch) is not None"""

def check_prs(url: str, entries: Sequence[Watched],
              reads: Mapping[int, IssueRead | None], labels: Labels,
              now: float) -> list[str]:
    """Check the PRs of the entries at a bots_follow_up label; return output lines.
    Raises GitHubReadError on a rate limit."""

def pr_decision(labels: Labels, status: list[str],
                decision: tuple[str | None, str], state: PrState
                ) -> tuple[str | None, str]:
    """state.verdict where decide() keeps watching on a bots_follow_up label; else decision."""
```

Private helpers: `_failed(entry, exc, lines) -> None` and
`_verdict(entry, read, label, branches, prs, manager, now) -> tuple[str, str] | None`.

## ALGORITHM

`check_prs`:
```
due = []
for entry with read := reads.get(entry.issue) not None:
    label = follow_up_label(labels, read.names) unless read.closed
    if label is None: entry.pr.verdict = entry.pr.pending = None   # stale
    else: due.append((entry, read, label))
if not due: return []
try: branches = BranchLookupCache.load(IssueBranchManager(repo_url=url)); manager = PullRequestManager(repo_url=url); prs = PullRequestCache.load(manager)
except Exception as exc: for each due entry: _failed(entry, exc, lines); return lines
try: for each due: try verdict = _verdict(...) except Exception: _failed; continue
                   if entry.pr.failing: lines += "<name> PR check works again"; failing = False
                   entry.pr.verdict = verdict
finally: with suppress(Exception): branches.save();  with suppress(Exception): prs.save()
```

`_failed`: `as_rate_limit(exc)` not None → `raise GitHubReadError(f"PR check: {rate}") from exc`.
Otherwise, if not `entry.pr.failing` → append
`f"{entry.name} PR check failed: {str(exc) or type(exc).__name__}"` and set `failing`.
State (`number`, `branch`, `pending`, `verdict`) is untouched.

`_verdict`:
```
if state.branch: pr = prs.find_pr(state.branch)
    if pr and pr["number"] == state.number: state.pending = None; return None
    data = manager.get_pull_request(state.number); if not data: raise RuntimeError("PR #n not readable")
    merged → ("done", f"merged #{n} into {data['base_branch']}");  state "closed" → ("your-turn", f"{label} (PR #{n} closed)");  else None
issue = create_empty_issue_data(); issue["number"] = entry.issue; issue["updated_at"] = read.updated_at.isoformat() if read.updated_at else None
found = branches.lookup(issue); kind = AMBIGUOUS if found.status == "ambiguous" else None
if kind is None: pr = prs.find_pr(found.branch) if found.status == "found" and found.branch and head_matches(entry.issue, found.branch) else None; kind = NO_PR if pr is None
if kind is None: state.number, state.branch, state.pending = pr["number"], pr["head_branch"], None; return None
if not state.pending or state.pending[0] != kind: state.pending = (kind, now); return None
return ("your-turn", f"{label} ({kind})") if now - state.pending[1] >= FOLLOW_UP_SECONDS else None
```

`pr_decision`: return `state.verdict` if `decision[0] is None`, `state.verdict` is set
and `follow_up_label(labels, status)` is not None; else return `decision`.

## DATA

- `check_prs` → printable lines, without timestamps (the watcher's `say()` adds them).
- Verdicts: `("done", "merged #12 into main")`,
  `("your-turn", "status-10:pr-created (PR #12 closed)")`,
  `("your-turn", "status-10:pr-created (no open PR)")`,
  `("your-turn", "status-10:pr-created (PR lookup ambiguous)")`. The label comes from
  the read, not hard-coded.

## Tests (`tests/tools/test_jenkins_watch_prs.py`, fully typed)

Setup:
- Import the test module `tests.tools.test_jenkins_watch` first; it puts `tools/` on
  `sys.path`. Then `importlib.import_module("jenkins_watch_prs")`.
- Real labels: `jenkins_watch_labels.load_labels()`.
- Entries: a small `@dataclass` with `name`, `issue` and `pr: PrState`.
- `monkeypatch.setattr` the module's `BranchLookupCache`, `PullRequestCache`,
  `IssueBranchManager` and `PullRequestManager` with fakes:
  - `FakeBranches.load(...)` returns a fake whose `lookup(issue)` returns queued
    `BranchLookup` values or raises, and records the `IssueData` it received.
  - `FakePrs.load(...)` returns a fake whose `find_pr(branch)` returns queued values or
    raises, and records the branches.
  - The fake manager's `get_pull_request(n)` returns a dict or raises.
  - `save()` records that it was called.
- `BranchLookup` comes from `mcp_coder.mcp_workspace_github`.

Cases:
1. Open PR found with branch `1533-fix` → no verdict; number and branch remembered;
   no lines.
2. Remembered PR: the next call doesn't call `lookup`; it calls `find_pr("1533-fix")`.
   Same number → no verdict, pending cleared.
3. Remembered PR gone, `get_pull_request` merged → `("done", "merged #7 into main")`;
   base `feature-x` → `"merged #7 into feature-x"`.
4. Remembered PR gone, closed unmerged → `your-turn … (PR #7 closed)`.
5. `find_pr` returns another number → `get_pull_request(old)` is used.
6. `get_pull_request` returns `{}` → one `PR check failed` line, no verdict, state kept.
   The next good call prints `PR check works again` once.
7. `not_found` at t=0 and t=30 → no verdict; at t=60 → `(no open PR)`.
8. Head-branch guard: `15-x` (issue 1), `11-x` (issue 1) → no open PR;
   `feature/1_x` → accepted.
9. `ambiguous` at t=0 then t=60 → `(PR lookup ambiguous)`. `ambiguous` then
   `not_found` resets the time.
10. A failed read (`BranchLookupError`) between two `not_found` reads leaves the pending
    time alone.
11. Rate limits: `GitHubRateLimitError` from `lookup` and from `find_pr`, and a raw
    exception that `as_rate_limit` recognises from `get_pull_request` (e.g.
    `GithubException(403, {"message": "API rate limit exceeded"}, {"x-ratelimit-remaining": "0"})`;
    check with `as_rate_limit` in the test) → `GitHubReadError` raised; both `save()`
    called.
12. `ValueError` from a manager constructor → a `PR check failed` line for each due
    entry, printed once over two calls.
13. Entry whose read is `status-06:implementing`, or a closed issue → verdict and
    pending cleared; no cache loaded when no entry is due.
14. `updated_at` fingerprint: `lookup` gets `read.updated_at.isoformat()`, or `None`
    when `updated_at` is `None`.
15. `pr_decision`:
    - a keep-watching decision on `status-10:pr-created` with a verdict → the verdict;
    - `("done", "closed")` → unchanged;
    - keep watching on `status-06:implementing` → unchanged;
    - no verdict → unchanged.
