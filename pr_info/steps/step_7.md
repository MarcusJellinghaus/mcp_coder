# Step 7 — Pure planner for the interactive reconciler

Phase 3. See `pr_info/steps/summary.md`, section "3. Interactive reconciler".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement step 7 only (steps 1–6 are
> done): tests first, then the new module, then mypy, ruff and the pytest unit tests of the new test
> file. One commit. Nothing calls the new module yet (step 8 does).

## Goal
Pure, Qt-free, IO-free functions that turn the published snapshot's `STATUS_ROWS` into per-issue
operations, count occupied session slots, and compute per-issue back-off.

## WHERE
- New `src/mcp_coder/hub/core/cycles/interactive_plan.py`
- New `tests/hub/core/cycles/test_interactive_plan.py`

## WHAT
```python
OpKind = Literal["cleanup", "restart", "launch"]

class Op(NamedTuple):
    kind: OpKind
    key: IssueKey             # canonical (registry) key
    folder: str | None        # session folder; None for launch

@dataclass(frozen=True)
class Backoff:
    failures: int
    retry_at: datetime

BACKOFF_BASE = timedelta(minutes=1)
BACKOFF_MAX = timedelta(minutes=30)

def plan_ops(
    rows: Sequence[StatusRow],
    issues: Mapping[IssueKey, IssueData],
    repo_order: Mapping[str, int],              # casefolded full name -> config order, covered repos only
    canonical: Callable[[str, int], IssueKey | None],
    backoff: Mapping[IssueKey, Backoff],
    now: datetime,
) -> list[Op]

def occupied_count(assessments: Mapping[str, SessionAssessment]) -> int
def next_backoff(prev: Backoff | None, now: datetime) -> Backoff
```

## HOW
- `plan_ops` reads only `StatusRow.repo_full_name/number/folder/kind` (rows come from the engine's
  `STATUS_ROWS` global fact; the sessions source covers the shown repos).
- Mapping of row kinds:
  - session rows (`folder is not None`): `SessionAction.DELETE`, `SessionAction.REMOVE_MISSING` →
    `cleanup`; `SessionAction.RESTART` → `restart`; any other kind → no op.
  - no-session rows: `"create"`, `"create_untrusted"` → `launch`, only when no row of the same key has
    a folder (duplicate-session rule: ≥1 session row = "has a session") and the key is in `issues`;
    `"needs_branch"`, `"awaiting_merge"` → no op.
- Skip rows whose repo (casefolded) is not in `repo_order`, whose key `canonical(...)` is `None`, or
  whose key has a `Backoff` with `retry_at > now`.
- Order: all cleanups (they free slots), then restarts, then launches. Launches sorted by
  `(repo_order[repo], -stage(issue))`, stable — "repo config order, later stage first" as
  `_filter_eligible_vscodeclaude_issues`. `stage` = numeric prefix of `get_issue_status(issue)`
  (`status-07:...` → 7; no status → 0). Cleanups/restarts keep row order.
- `occupied_count`: sessions whose assessment is active or within launch grace (a just-launched
  session can assess inactive during grace; counting it prevents over-launching).
- `next_backoff`: failures = prev.failures + 1 (1 without prev); delay =
  `min(BACKOFF_BASE * 2 ** (failures - 1), BACKOFF_MAX)`; `retry_at = now + delay`.

## ALGORITHM
```
with_session = {canonical(r.repo_full_name, r.number) for r in rows if r.folder is not None}
for r in rows:
    key = canonical(r.repo_full_name, r.number); skip if key None / repo not covered / backed off
    if r.folder: kind = {DELETE: cleanup, REMOVE_MISSING: cleanup, RESTART: restart}.get(r.kind)
    elif r.kind in ("create", "create_untrusted") and key not in with_session and key in issues: kind = launch
    collect Op(kind, key, r.folder) per kind bucket
return cleanups + restarts + sorted(launches, key=(repo_order, -stage))
```

## DATA
`list[Op]`; `int`; `Backoff`.

## Tests (write first)
- each row kind → expected op / no op; uncovered repo skipped; back-off active skipped, expired
  included;
- duplicate sessions: two session rows (SKIP) plus a `create` row for the same key → no launch;
- order: cleanups before restarts before launches; launches by repo order then later stage first;
- `canonical` returning `None` skips the row; case-insensitive repo match;
- `occupied_count` counts active and within-grace sessions only;
- `next_backoff`: 1, 2, 4 min …, capped at 30 min.

## Checks
mypy, ruff, pytest (unit filter) on `tests/hub/core/cycles/test_interactive_plan.py`.
