# Step 10 — Bot trigger

Phase 4. See `pr_info/steps/summary.md`, section "4. Bot trigger".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_10.md`. Implement step 10 only (steps 1–9 are
> done): tests first, then code, then mypy, ruff, lint-imports and the pytest unit tests of the
> changed modules. One commit.

## Goal
`LaunchBotCycle` runs on snapshot changes in bot-relevant data of its bot-enabled repos, plus on its
1-minute timer **only while bot work is pending in those repos**; lock-skipped runs are retried with back-off. *Whether* to run changes,
not *what* runs: `run_dispatch_cycle`, its own `get_all_cached_issues` read inside the dispatch lock
(double-dispatch protection, D-01) and the lock itself stay unchanged.

## WHERE
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- Tests: `tests/hub/core/cycles/test_launch_bot.py`

## WHAT
```python
LOCK_BACKOFF_BASE = timedelta(minutes=1)
LOCK_BACKOFF_MAX = timedelta(minutes=8)

def bot_signature(issues: Mapping[IssueKey, IssueData], covered: frozenset[str]
                  ) -> frozenset[tuple[IssueKey, frozenset[str], bool]]
def bot_work_pending(issues: Mapping[IssueKey, IssueData], covered: frozenset[str]) -> bool
# covered = casefolded full names of the bot-enabled repos (repo_full_names from step 4);
# issues whose key[0].casefold() is not in covered are ignored.

class LaunchBotCycle:
    ...
    self._lock_skips: int = 0
    self._retry_at: datetime | None = None
    def signature(self, snapshot: HubSnapshot, repos: tuple[RepoName, ...],
                  registry: RepoRegistry) -> object
        # -> bot_signature(snapshot.issues, repo_full_names(repos, registry))
    def run(self, ctx: CycleContext) -> CycleResult         # timer-run gate added at the top
```

## HOW
- `bot_signature`: per issue `(key, frozenset(status-* labels), has_open_blocker(issue))` — status
  labels drive dispatch/escalation, the blocker flag drives parking (D-23). Own label swaps come back
  as replacement issues (`CycleResult.issues`) and trigger one follow-up run — accepted (issue
  decision "Bot self-trigger").
- Both functions look only at issues of the bot-enabled repos (`covered`): `snapshot.issues` holds
  every shown repo, and a shown repo with `bot` off must neither trigger bot runs nor keep the
  1-min timer dispatching (each dispatch costs an incremental GitHub list per bot repo).
- `bot_work_pending`: any open issue of a covered repo with a label in `WORKFLOW_MAPPING` or equal to
  `PR_CREATED_LABEL` (`mcp_coder.workflows.pr_health.checks`). The timer covers PR-health escalations
  without a label change, executor jobs becoming free and lock-skipped retries.
- `run`: at the top, with `covered = repo_full_names(ctx.repos, ctx.registry)`,
  `if not ctx.requested and (not bot_work_pending(ctx.snapshot.issues, covered) or
  (self._retry_at is not None and now < self._retry_at)):` return the previous `BOT_SUMMARY`
  (`ctx.snapshot.global_facts.get(BOT_SUMMARY)`, as `{}` when absent) without dispatching and
  without log lines. Requested runs always dispatch.
- After a dispatch: `summary.kind == "lock_held"` → `self._lock_skips += 1`,
  `self._retry_at = now + min(LOCK_BACKOFF_BASE * 2 ** (skips - 1), LOCK_BACKOFF_MAX)`; any other
  kind → reset both.
- No `min_gap` attribute (default `DEBOUNCE`); interval stays 1 min (budget policy as today).
- Module docstring: runs on snapshot changes and, while bot work is pending, on the 1-min timer.
- Precondition: if `lint-imports` rejects importing `PR_CREATED_LABEL` from
  `mcp_coder.workflows.pr_health.checks` into `hub.core.cycles`, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
run(ctx):
    now = datetime.now(UTC)
    if not ctx.requested:
        covered = repo_full_names(ctx.repos, ctx.registry)
        if not bot_work_pending(ctx.snapshot.issues, covered) or (self._retry_at and now < self._retry_at):
            return _carry_summary(ctx)                     # previous BOT_SUMMARY, no dispatch
    ... existing dispatch body ...
    update _lock_skips / _retry_at from summary.kind
```

## DATA
- Signature: `frozenset[tuple[IssueKey, frozenset[str], bool]]`.
- Carry-over result: `CycleResult(global_facts={BOT_SUMMARY: previous_fact})` (or empty).

## Tests (write first)
- `bot_signature`: unchanged when only non-status labels/assignees/titles change; changes on a status
  label swap and on the open-blocker flag;
- `bot_work_pending`: true for `status-05:plan-ready` and `status-10:pr-created`, false for
  `status-06:implementing` / closed issues;
- non-bot repo: a `status-05:plan-ready` (or `status-10:pr-created`) issue of a shown repo that is not
  in `ctx.repos` / `repos` → `bot_work_pending` false, a timer run does not dispatch, and a status
  label swap on that issue leaves the signature unchanged;
- timer run without pending work → dispatch fake not called, previous summary returned;
- timer run with pending work → dispatched; requested run without pending work → dispatched;
- lock-skipped run → next timer run within 1 min skipped, after it dispatched; second skip → 2 min;
  a normal run resets;
- `isinstance(cycle, TriggeredCycle)`.

## Checks
mypy, ruff, lint-imports, pytest (unit filter) on `tests/hub/core/cycles/test_launch_bot.py`.
