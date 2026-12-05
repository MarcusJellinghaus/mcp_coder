# Step 4 — Full mode (`first_hit_only=False`) and `approved`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **step 4** exactly as described in
> `pr_info/steps/step_4.md`. Steps 1–3 are done. Write the tests first, then the code.
> `check_pr_health` passes `first_hit_only=True` and its behaviour, including GitHub calls per
> poll, must not change. No `# type: ignore` on the `approvals` access. Run all checks listed
> in the summary, then make one commit.

## Precondition

`assess_pr` in `src/mcp_coder/workflows/pr_health/assess.py` has no `first_hit_only` parameter
yet, and `PrHealth` has `lookup_error`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py`
- `src/mcp_coder/workflows/pr_health/checks.py` (one keyword in the `assess_pr` call)
- New test file `tests/workflows/pr_health/test_assess_full_mode.py`; the `_assess` helper in
  `_review_comments_helpers.py` gets a `first_hit_only: bool = True` keyword.
- `tests/workflows/pr_health/test_assess.py`: every direct `assess_pr(...)` call gets
  `first_hit_only=True` (these tests build their own `branch_cache` / `ci_manager` / `pr_cache`
  mocks, so they don't go through `_assess`):
  - step-1 `TestResolvePrTarget` (branch-lookup error, ambiguous, `find_pr` error, no PR, PR found);
  - step-1 `TestCheckCi` (failed / cached / successful / pending / exception);
  - step-3 field-semantics tests (dirty PR, failing CI, no CI runs, in-progress run, `mergeable_state`
    `None`, `head_sha`, `branch_status`);
  - step-3 `lookup_error` tests (one per source);
  - step-3 rate-limit propagation test (parametrised over the failing `pr_cache` method);
  - step-3 log-level tests (`log_level=logging.DEBUG` and the default level).
  Any other direct `assess_pr` call in `tests/` gets the same keyword: search for `assess_pr(`
  before the commit.

## WHAT

```python
# PrHealth
approved: bool | None = None   # full mode, trusted PR author, MW3 approvals present

def assess_pr(issue, *, branch_cache, pr_cache, ci_manager, trusted, review_label_name,
              created_label_name, first_hit_only: bool, log_level: int = logging.WARNING) -> PrHealth

def _check_review_comments(health, issue, pr, pr_cache, review_label_name, created_label_name,
                           trusted, first_hit_only: bool, log_level) -> PrHealth

def _approved(approvals: object, changes_requested: list[ChangesRequestedData],
              reviews_unavailable: bool,
              ok: Callable[[str | None, str | None], bool]) -> bool | None
```

`first_hit_only` is a required keyword (no default): the coordinator passes `True`, the hub
(#1574) passes `False`.

## HOW

- `assess_pr`: every `if escalation_target(health): return health` becomes
  `if first_hit_only and escalation_target(health): return health`. The `pr is None` and
  untrusted-author returns stay unconditional (same trust gate in both modes).
- `_check_review_comments`: the trusted-thread early return applies only with
  `first_hit_only`; in full mode it remembers `trusted_thread = True` and continues.
  `label_events` is still fetched only when there are dated items (same rule in both modes).
- `approved` is filled only when `not first_hit_only`:
  `approved=_approved(feedback.get("approvals"), feedback["changes_requested"],
  "threads" in feedback["unavailable"], ok)`. When the review data could not be fetched,
  mcp-workspace sets `unavailable["threads"]` and leaves `changes_requested` (and, after MW3,
  `approvals`) empty, so `approved` is unknown (`None`), not `False`.
  `feedback.get("approvals")` on the `PRFeedback` TypedDict type-checks with strict mypy today
  (returns `object`) and after MW3 (`list[ApprovalData] | None`); narrow with `isinstance`.
- `check_pr_health`: add `first_hit_only=True` to the `assess_pr(...)` call.
- `PrHealth` docstring: `approved` is `None` before MW3, for an untrusted PR author and in
  first-hit mode. A `feedback` slot cached before MW3 keeps it `None` for up to 6 h (expected).

## ALGORITHM

`_approved`:
```
if reviews_unavailable: return None                        # review data not fetched → unknown
if not isinstance(approvals, list): return None            # MW3 not installed / old cache slot
if any(ok(r["author"], r["author_association"]) for r in changes_requested): return False   # standing trusted CHANGES_REQUESTED blocks (no watermark)
return any(ok(a["author"], a["author_association"]) for a in approvals)                     # trusted reviewers' latest APPROVED
```

`_check_review_comments` (full mode differences only):
```
trusted_thread = any(ok(t) for t in threads)
if trusted_thread and first_hit_only: return replace(health, trusted_feedback=True)
... dated / watermark / new as today ...
return replace(health, trusted_feedback=trusted_thread or any(ok(new)), untrusted_feedback=...,
               approved=None if first_hit_only else _approved(...))
```

## DATA

- Full mode: every check that applies has run; skipped fields are `None` only for real reasons:
  no branch, no PR, untrusted PR author (alerts, feedback, `approved`), or a failure (named in
  `lookup_error`).
- `escalation_target(health)` works the same on a full-mode result (fixed order).

## Tests (write first) — `test_assess_full_mode.py`

- A PR that is dirty, with failing CI, final alerts and a trusted thread plus an untrusted
  comment: `first_hit_only=False` fills `mergeable_state`, `ci_status`, `ci_conclusion`,
  `alerts`, `alerts_final`, `trusted_feedback`, `untrusted_logins`, `head_sha`, `draft`,
  `base_branch`, `branch_status`, `author_trusted`; `escalation_target == "merge_conflict"`.
  Read every field that only the hub (#1574) uses, so vulture sees them used.
- The same PR with `first_hit_only=True` → only `mergeable_state` among the check fields is set;
  `ci_status`, `alerts`, `trusted_feedback` and `approved` are `None`.
- Full mode with a trusted thread: `label_events` fetched only when dated items exist;
  `untrusted_feedback` still computed.
- Untrusted PR author in full mode: `alerts`, `trusted_feedback`, `untrusted_feedback`,
  `approved` are `None`; `pr_cache.alerts` / `feedback` not called.
- `approved` table (parametrised): no `approvals` key → `None`; trusted approval → `True`;
  only untrusted approval → `False`; trusted approval + trusted standing changes-requested →
  `False`; trusted approval + untrusted changes-requested → `True`; empty list → `False`;
  `feedback["unavailable"] = {"threads": RuntimeError()}` (with `approvals=[]`) → `None`;
  `first_hit_only=True` → `None`.
- `check_pr_health` calls `assess_pr` with `first_hit_only=True`: existing call-count tests
  (`test_all_six_queries_go_to_cache`, `test_label_events_skipped_without_feedback_items`,
  warm-cache test) keep passing unchanged.
