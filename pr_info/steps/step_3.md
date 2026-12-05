# Step 3 — Checked-state semantics: `lookup_error`, `branch_status`, `head_sha`, log level

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **step 3** exactly as described in
> `pr_info/steps/step_3.md`. Steps 1 and 2 are done: `assess.py` exists and
> `lookup_branch_status` is in `workflow_utils/issue_helpers.py`. Write the tests first, then
> the code. `assess_pr` stays first-hit only in this step. The coordinator output (labels, log
> lines, GitHub calls) must not change. Run all checks listed in the summary, then make one commit.

## Precondition

`src/mcp_coder/workflows/pr_health/assess.py` defines `PrHealth`, `assess_pr` and the
health-in / health-out `_check_*` functions, and `issue_helpers.lookup_branch_status` exists.
If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py`
- `docs/repository-setup/github.md` (lines naming `workflows/pr_health/checks.py`)
- `docs/hub/data-inventory/pr.md` (lines 15 and 33)
- Tests: `tests/workflows/pr_health/test_assess.py` (plus small additions in the other
  `test_assess*.py` files where a case fits better)

## WHAT

### `PrHealth` additions

```python
branch_status: str | None = None     # "found" / "not_found" / "ambiguous"; None = not resolved / error
head_sha: str | None = None
lookup_error: tuple[str, ...] = ()   # names of checks that failed with a non-rate-limit error

@property
def ci_running(self) -> bool | None:  # None if ci_status is None; else ci_status not in ("none", "completed")
```

Update the class docstring: `None` = not checked, skipped by the first hit, or failed (then
named in `lookup_error`); `False` / empty tuple = checked and clean; `ci_status == "none"` = no CI
runs; `mergeable_state == "unknown"` = GitHub has no answer yet. Both are checked states.

### Signatures

```python
def assess_pr(issue, *, branch_cache, pr_cache, ci_manager, trusted, review_label_name,
              created_label_name, log_level: int = logging.WARNING) -> PrHealth

def _failed(health: PrHealth, check: str, action: str, issue: IssueData,
            exc: Exception, log_level: int) -> PrHealth:
    """Re-raise a rate limit; else log "Failed to <action> for issue #N: <exc>" and record ``check``."""

def _resolve_pr_target(health, issue, branch_cache, pr_cache, log_level) -> tuple[PrHealth, OpenPullRequest | None]
def _check_merge_conflict(health, issue, pr, pr_cache, log_level) -> PrHealth
def _check_ci(health, issue, branch, pr, pr_cache, ci_manager, log_level) -> PrHealth
def _check_alerts(health, issue, pr, pr_cache, log_level) -> PrHealth
def _check_review_comments(health, issue, pr, pr_cache, review_label_name, created_label_name, trusted, log_level) -> PrHealth
```

## HOW

- Each `except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design`
  body becomes `return _failed(health, "<check>", "<action>", issue, exc, log_level)`.

  | check | action (log text unchanged) |
  |---|---|
  | `"pr"` | `"look up PR"` |
  | `"merge_conflict"` | `"check merge conflict"` |
  | `"ci"` | `"check CI status"` |
  | `"alerts"` | `"check alerts"` |
  | `"review_comments"` | `"check review comments"` |

- `_failed`: `raise_if_rate_limited(exc)`; `logger.log(log_level, "Failed to %s for issue #%d: %s", action, issue["number"], exc)`;
  `return replace(health, lookup_error=(*health.lookup_error, check))`.
- `_resolve_pr_target` calls `lookup_branch_status(branch_cache, issue, log_level=log_level)`
  instead of `lookup_branch`. `None` → `lookup_error=("branch",)`, `branch_status=None`.
- `check_pr_health` does not change (default `log_level` = WARNING).
- Docs: `docs/repository-setup/github.md`, the Actions row and the Code scanning alerts row:
  `workflows/pr_health/checks.py` → `workflows/pr_health/assess.py`.
- Docs: `docs/hub/data-inventory/pr.md` line 15 (`branch` row: pr_health `_resolve_pr_target`
  (`checks.py:99`)) and line 33 (`trusted_feedback` row: filter in `_check_review_comments`
  (`checks.py:270`)): point both functions to `assess.py` instead of `checks.py`.

## ALGORITHM

`_resolve_pr_target`:
```
lookup = lookup_branch_status(branch_cache, issue, log_level=log_level)
if lookup is None: return replace(health, lookup_error=(*health.lookup_error, "branch")), None
health = replace(health, branch=lookup.branch, branch_status=lookup.status)
if lookup.branch is None: return health, None
try: return health, pr_cache.find_pr(lookup.branch)
except Exception as exc: return _failed(health, "pr", "look up PR", issue, exc, log_level), None
```

Normalisation and new error sources:
```
_check_merge_conflict: mergeable_state = pr_cache.mergeable_state(pr, issue) or "unknown"
_check_ci: if pr is None and status.get("lookup_failed"): return replace(health, lookup_error=(*..., "ci"))   # no log line (coordinator output unchanged); CI fields stay None
           run = status.get("run") or {}; ci_status = run.get("status") or "none"; ci_conclusion = run.get("conclusion")
assess_pr: when pr is set, also head_sha=pr["head_sha"]
_check_review_comments: right after feedback = pr_cache.feedback(...) returns, before the trusted-thread early return:
           if feedback["unavailable"]: health = replace(health, lookup_error=(*..., "feedback"))   # so a first-hit result records it too; evaluation continues with the partial data, as today
```

## DATA

- `lookup_error` is a tuple of check names in detection order, e.g. `("pr", "ci")`.
- `escalation_target` is unchanged: `"none"` / `"unknown"` are never hits.

## Tests (write first)

- Field semantics in first-hit mode: a dirty PR → `mergeable_state == "dirty"` and CI, alerts
  and feedback fields `None`; failing CI → alerts / feedback fields `None`.
- No CI runs (`{"run": {}, "jobs": []}`) → `ci_status == "none"`, `ci_failed is False`,
  `ci_running is False`; in-progress run → `ci_running is True`.
- `mergeable_state` returns `None` → `"unknown"`, `merge_conflict is False`.
- `head_sha` and `branch_status` (`found`, `not_found`, `ambiguous`; `None` on a lookup error).
- One test per `lookup_error` source: branch-lookup error → `("branch",)`; `find_pr` error →
  `"pr"` and CI still checked live; mergeable / CI / alerts / feedback exceptions →
  `"merge_conflict"` / `"ci"` / `"alerts"` / `"review_comments"`; no-PR CI
  `{"run": {}, "jobs": [], "lookup_failed": True}` → `"ci"` and `ci_status is None`;
  `feedback["unavailable"] = {"threads": RuntimeError()}` → `"feedback"`.
- Rate limits still propagate from every check (parametrised over the failing `pr_cache` method).
- `log_level=logging.DEBUG`: every assess warning ("Failed to check …", "Failed to look up PR …",
  the branch-lookup line) is logged at DEBUG; no WARNING record.
- Default level: the same lines at WARNING with today's text (existing tests keep passing).
