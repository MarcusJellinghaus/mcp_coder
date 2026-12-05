# Step 11 — `run_launch_cycle(outcomes=...)`, HOLD outcomes and hub docs

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 11** as described in `pr_info/steps/step_11.md`. Write `tests/workflows/vscodeclaude/test_cycle_outcomes.py` first, then add the `outcomes` keyword to `run_launch_cycle` / `_launch_for_repos` and the HOLD emitter. Update the two hub docs. Run all checks. One commit.

## Goal

The hub passes one caller-owned `outcomes` list to `run_launch_cycle`. Outcomes recorded before a rate limit survive the raise because the caller owns the list. The cycle threads the list into the emitters of steps 9 and 10 and records HOLD itself.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cycle.py`: `outcomes` keyword, HOLD emitter
- `tests/workflows/vscodeclaude/test_cycle_outcomes.py`: new
- `docs/hub/data-model.md` §4.8, `docs/hub/data-inventory/session.md`

## WHAT

```python
run_launch_cycle(..., log_level=None, outcomes: list[LaunchOutcome] | None = None) -> LaunchCycleResult
_launch_for_repos(..., outcomes=None)
```

| Action | Emitter | Kind, reason |
|---|---|---|
| HOLD | `run_launch_cycle`, from the assessments, sessions not in `exclude` | `skipped`, decision reason |

## ALGORITHM (cycle)

```
run_launch_cycle(..., outcomes=None):
    after assessments are built: for s in sessions_list: a = assessments.get(s["folder"])
        if a and a.decision.action == HOLD and s["repo"] not in exclude: record_outcome(outcomes, s["repo"], s["issue_number"], "skipped", a.decision.reason)
    pass outcomes=outcomes to cleanup_stale_sessions, restart_closed_sessions, _launch_for_repos -> process_eligible_issues
    (only when not None, keeping the CLI call shapes)
```

## Tests (write first)

`test_cycle_outcomes.py` (collaborators mocked on `cycle`):

- A HOLD session of an enabled repo → one `skipped` outcome; a HOLD session of a disabled repo (`enabled_repos`) → none.
- `outcomes` is passed through to cleanup, restart and `process_eligible_issues`.
- Rate limit: the `process_eligible_issues` mock records an outcome into the received list, then raises `_rest_rate_limit()` (own copy in this file). The cycle raises, and the caller's list still holds the outcome.
- Every outcome has `at` set (a `datetime` with `tzinfo`) and `repo` in `owner/repo` form.
- With `outcomes=None`, the CLI path passes no `outcomes` keyword to the mocks.

## Docs

- `docs/hub/data-model.md` §4.8, `LaunchOutcome` row:
  - Type: `(repo, issue \| None, kind, reason, at)`, with kinds `started | restarted | deleted | would_delete | removed_missing | skipped`.
  - Source: the caller-owned `outcomes` list passed to G2's `run_launch_cycle(..., outcomes=...)`, filled by the deciding functions, one emitter per action; outcomes recorded before a rate limit survive the raise.
  - HOLD and capacity are `skipped`; capacity is repo-level (`issue=None`).
  - Replace the mention of `LaunchCycleResult.outcomes`.
- `docs/hub/data-inventory/session.md`:
  - `launch_outcome` row: same correction (no `LaunchCycleResult.outcomes`; it is the `outcomes` sink, with the kinds).
  - `session_capacity` row: G2's `LaunchCycleResult` carries `current_count` / `max_sessions`.
  - Line 3 status sentence ("G2 has not landed …"): drop it or replace it with the delivered names.
  - Line 6 ("Only G2's changes are missing: the strict loader, `fetch_missing=False`, and outcomes"): rewrite to match line 3 and rows 48–49 — the pipeline plus G2's `load_sessions_strict`, `build_assessments(..., fetch_missing=False)` and the `outcomes` sink give the hub every per-session field it needs.

## DATA

`list[LaunchOutcome]`, owned by the caller and appended in place.
