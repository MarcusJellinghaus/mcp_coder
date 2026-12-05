# Step 1 — Split detection into `assess.py` (no behaviour change)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **step 1** exactly as described in
> `pr_info/steps/step_1.md`. This is a refactoring step under
> `.claude/knowledge_base/refactoring_principles.md`, with the extra allowed edits named below.
> Coordinator behaviour must not change: same label writes, cache writes, log lines (text,
> level, order) and GitHub calls. Move/rewrite the tests first (TDD), then the code. Run all
> checks listed in the summary, then make one commit.

## Precondition

`src/mcp_coder/workflows/pr_health/checks.py` still contains `_check_merge_conflict`,
`_check_ci`, `_check_alerts`, `_check_review_comments`, `_resolve_pr_target`,
`_review_comments_watermark` and `_escalate`, and `mcp_workspace.github_operations.pr_types`
defines `AlertData`. If not, write one line to `pr_info/.blocked.txt` and stop.

## Named allowed edits (beyond the refactoring principles)

- Strip `_escalate` from the `_check_*` functions; change them to the health-in / health-out
  shape below.
- New `PrHealth`, `assess_pr`, `escalation_target`; rewritten `check_pr_health` loop; untrusted
  WARNING lines moved to `checks.py`.
- The trusted-author test moves out of `_check_alerts` / `_check_review_comments` into
  `assess_pr` (computed once; `is_trusted_author` is a pure function).
- `_check_review_comments` keeps the original feedback dicts as items instead of
  `(login, assoc, ts)` tuples, so `PrHealth.untrusted_feedback` can hold them.
- Fix the "never raises" docstrings of `check_pr_health` and `_resolve_pr_target`.
- Re-export `AlertData` from `src/mcp_coder/mcp_workspace_github.py`.
- Test changes listed under **Tests**.

## WHERE

- New: `src/mcp_coder/workflows/pr_health/assess.py`
- Modified: `src/mcp_coder/workflows/pr_health/checks.py`, `.../pr_health/__init__.py`,
  `src/mcp_coder/mcp_workspace_github.py`
- Tests: see **Tests**.

## WHAT

### `mcp_workspace_github.py`
Add `AlertData` to the existing `from mcp_workspace.github_operations.pr_types import (...)`
block and to `__all__` (under `# PR`).

### `assess.py`

```python
logger = logging.getLogger(__name__)

FeedbackItem = ReviewThreadData | ChangesRequestedData | ConversationCommentData

@dataclass(frozen=True)
class PrHealth:
    """Read-only PR-health verdicts of one issue (None = not checked)."""
    issue_number: int
    branch: str | None = None
    pr_number: int | None = None
    pr_author: str | None = None
    draft: bool | None = None
    base_branch: str | None = None
    mergeable_state: str | None = None
    ci_status: str | None = None
    ci_conclusion: str | None = None
    author_trusted: bool | None = None
    alerts: tuple[AlertData, ...] | None = None
    alerts_final: bool | None = None
    trusted_feedback: bool | None = None
    untrusted_feedback: tuple[FeedbackItem, ...] | None = None

    @property
    def merge_conflict(self) -> bool | None:   # None if mergeable_state is None, else == "dirty"
    @property
    def ci_failed(self) -> bool | None:        # None if ci_status is None, else completed and conclusion != "success"
    @property
    def untrusted_logins(self) -> tuple[str, ...] | None:  # tuple(dict.fromkeys(i["author"] for i in items))

def escalation_target(health: PrHealth) -> str | None: ...
def assess_pr(issue: IssueData, *, branch_cache: BranchLookupCache, pr_cache: PullRequestCache,
              ci_manager: CIResultsManager, trusted: frozenset[str],
              review_label_name: str, created_label_name: str) -> PrHealth: ...

# moved, private
def _review_comments_watermark(events, review_label_name, created_label_name) -> str | None  # unchanged
def _resolve_pr_target(issue, branch_cache, pr_cache) -> tuple[str | None, OpenPullRequest | None]  # unchanged body
def _check_merge_conflict(health, issue, pr, pr_cache) -> PrHealth
def _check_ci(health, issue, branch, pr, pr_cache, ci_manager) -> PrHealth
def _check_alerts(health, issue, pr, pr_cache) -> PrHealth
def _check_review_comments(health, issue, pr, pr_cache, review_label_name, created_label_name, trusted) -> PrHealth
```

Each `_check_*` keeps its `try` / `except Exception` block, its `raise_if_rate_limited(exc)` and
its exact `logger.warning("Failed to check … for issue #%d: %s", ...)` line. On error it returns
`health` unchanged (fields stay `None` → no hit).

### `checks.py`
Keeps `PR_CREATED_LABEL`, `_escalate`, `check_pr_health`, and the setup imports. Drops imports
that only the moved code used (`is_trusted_author`, `is_marked`, `lookup_branch`, `EventData`,
`OpenPullRequest`, …). Adds `from .assess import PrHealth, assess_pr, escalation_target`.
New private `_log_untrusted(repo_name: str, health: PrHealth) -> None`.

### `__init__.py`
Export `PR_CREATED_LABEL`, `PrHealth`, `assess_pr`, `check_pr_health`, `escalation_target`.

## ALGORITHM

`escalation_target`:
```
if health.merge_conflict: return "merge_conflict"
if health.ci_failed: return "failing_ci"
if health.alerts_final and health.alerts: return "pr_review_comments"
if health.trusted_feedback: return "pr_review_comments"
return None
```

`assess_pr`:
```
branch, pr = _resolve_pr_target(issue, branch_cache, pr_cache)
health = PrHealth(issue["number"], branch=branch); if branch is None: return health
if pr: health = replace(health, pr_number, pr_author=pr["user"], draft, base_branch); health = _check_merge_conflict(...); if escalation_target(health): return health
health = _check_ci(...); if escalation_target(health) or pr is None: return health
trusted_author = is_trusted_author(pr["user"], pr["author_association"], trusted); health = replace(health, author_trusted=trusted_author); if not trusted_author: return health
health = _check_alerts(...); if escalation_target(health): return health
return _check_review_comments(...)
```

`_check_ci`: `status = pr_cache.ci_status(pr, issue) if pr else ci_manager.get_latest_ci_status(branch)`;
`run = status.get("run", {})`; return `replace(health, ci_status=run.get("status"), ci_conclusion=run.get("conclusion"))`.

`_check_alerts`: `result = pr_cache.alerts(pr, issue)`; return
`replace(health, alerts=tuple(result["alerts"]), alerts_final=result["final"])`.

`_check_review_comments` (same logic as today, no author gate, no WARNING):
```
feedback = pr_cache.feedback(pr, issue); threads = feedback["unresolved_threads"]
if any trusted thread: return replace(health, trusted_feedback=True)
dated = [(r, r["submitted_at"]) for changes_requested] + [(c, c["created_at"]) for unmarked comments]  # annotate; build with extend for mypy
watermark = _review_comments_watermark(pr_cache.label_events(pr, issue), ...) if dated else None
new = [item for item, ts in dated if ts is None or watermark is None or ts > watermark]
return replace(health, trusted_feedback=any(trusted new), untrusted_feedback=tuple(untrusted threads + untrusted new))
```
Note: when a trusted new item exists, `untrusted_feedback` may still be filled; the WARNING is
not logged because `escalation_target` is not `None`.

`check_pr_health` loop (inside the existing `try` / `finally`):
```
for issue in pr_issues:
    health = assess_pr(issue, branch_cache=..., pr_cache=..., ci_manager=..., trusted=trusted,
                       review_label_name=label_names["pr_review_comments"], created_label_name=label_names["pr_created"])
    if health.branch is None: continue
    target = escalation_target(health)
    if target is not None: _escalate(issue, issue_manager, target, label_names[target], repo_name, escalated=escalated)
    else: _log_untrusted(repo_name, health)
```

`_log_untrusted`: if `health.author_trusted is False` → the existing "untrusted PR author @%s —
review comments and alerts not checked" WARNING with `health.pr_author`; elif
`health.untrusted_logins` → the existing "untrusted PR feedback from %s — review manually"
WARNING (`", ".join(f"@{l}" ...)`). Text and level identical to today.

Docstrings: `check_pr_health` and `_resolve_pr_target` say a branch-lookup error outside
`(BranchLookupError, ValueError, GithubException)` propagates, besides `GitHubRateLimitError`.
Move the per-check docstring explanations (trusted-author rule, watermark, ❌ notes, alert
finality) to the moved functions unchanged.

## DATA

- `assess_pr` → `PrHealth`; fields skipped by the first hit stay `None`.
- `escalation_target` → `"merge_conflict" | "failing_ci" | "pr_review_comments" | None`
  (internal label ids; `label_names[target]` gives the label name).
- `check_pr_health` → unchanged `dict[int, str]`.

## Tests (write / move first)

Use `move_file` for moved test files to keep history. Keep every existing case; compare the
collected test count of `tests/workflows/pr_health` before and after (must not drop).

- `_review_comments_helpers.py`: add `ASSESS = "mcp_coder.workflows.pr_health.assess"` and
  ```python
  def _assess(feedback: dict[str, Any] | None = None, *, pr: OpenPullRequest | None = PR,
              events: list[EventData] | None = None, trusted: frozenset[str] = frozenset(),
              issue: IssueData | None = None) -> tuple[PrHealth, MagicMock]
  ```
  building a `pr_cache` MagicMock with clean defaults (`find_pr` → `pr`, `mergeable_state` →
  `"clean"`, `ci_status` → completed/success, `alerts` → `{"alerts": [], "skipped": None,
  "final": True}`, `feedback` → given or `_empty_pr_feedback()`, `label_events` → `events or []`),
  a `branch_cache` returning `BranchLookup("found", "1-fix")` and a `ci_manager` MagicMock, then
  calling `assess_pr` with `REVIEW_LABEL` / `CREATED_LABEL`. Returns `(health, pr_cache)`.
- `test_checks.py`:
  - remove `TestResolvePrTarget` and `TestCheckCi` (moved);
  - move `test_pr_lookup_raises_still_checks_ci_via_check_pr_health` into `TestCheckPrHealth`;
  - rewrite `test_failed_label_update_logs_no_output_line` via `_setup` + `_run`: dirty PR,
    `transition_issue_label.return_value = False` → no OUTPUT line, `ci_status` not called;
  - drop the private imports.
- New `test_assess.py`:
  - `TestResolvePrTarget` rewritten against `assess_pr`: branch-lookup error → `branch is None`
    and warning on the `issue_helpers` logger, `find_pr` not called; ambiguous → `branch is None`;
    `find_pr` error → `branch == "3-fix"`, `pr_number is None`, warning on the `ASSESS` logger,
    CI still checked live; no PR → `pr_number is None`; PR found → `pr_number`, `draft`,
    `base_branch`, `pr_author` filled.
  - `TestCheckCi` rewritten against `assess_pr` (assert `ci_failed`, `ci_status`,
    `ci_conclusion`, which CI source was called; exception → `ci_failed is None`).
  - `TestEscalationTarget`: parametrised table over `PrHealth(...)` values covering every target,
    the fixed order (conflict beats CI beats alerts beats feedback), not-final alerts and `None`.
  - `test_assess_writes_nothing`: the `assess` module has no attribute `IssueManager`,
    `update_workflow_label` or `update_issue_labels_in_cache`; the conftest cache-write mock is
    not called.
- Move `test_checks_review_comments.py` → `test_assess_review_comments.py`:
  `TestReviewCommentsWatermark` imports `_review_comments_watermark` from `assess`;
  `TestCheckReviewComments` uses `_assess(...)` and asserts `health.trusted_feedback` instead of
  the bool return; keep every `label_events` / `feedback` call assertion.
- Move `test_checks_review_comments_trust.py` → `test_assess_review_comments_trust.py`: each
  case asserts `trusted_feedback`, `untrusted_logins`, `author_trusted` and `pr_cache` calls via
  `_assess(...)`; no WARNING assertions here.
- New `test_checks_untrusted_warnings.py` (`check_pr_health` level, `_setup` + `_run`, exact
  WARNING texts): untrusted thread only; same login on thread + comment listed once; old untrusted
  items log nothing; untrusted thread listed despite old items; mixed trusted + untrusted escalates
  without the feedback WARNING; untrusted PR author line; **no untrusted WARNING when an
  escalation happens** (dirty PR with untrusted author; dirty PR with untrusted thread).
- `test_checks_alerts.py`: `test_error_warns_and_review_comments_still_run` uses
  `logger=ASSESS`; update the module docstring name (`_check_alerts` → alerts check).
