# Step 3 — Records → log lines and replacement issues (R-72, R-83)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> Write the tests first, then the code. Run pylint, mypy, lint-imports, the fast
> pytest set; format; one commit.

## WHERE

- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `tests/hub/core/cycles/test_launch_bot.py` (from step 2; the one test file of
  `cycles/launch_bot.py`)

## WHAT

```python
LabelPair = tuple[str, str]   # (old label, new label)

def _label_pair(
    record: DispatchRecord,
    issue: IssueData,
    promotions: list[tuple[str, str, str | None]],
) -> LabelPair | None:
    """dispatch: WORKFLOW_MAPPING label -> next_label; park: promotes_to -> promotes_to_when_blocked."""

def _swap(issue: IssueData, old: str, new: str) -> IssueData:
    """Copy of ``issue`` with ``old`` replaced by ``new``; never mutates the input."""

def _log_record(record: DispatchRecord, pair: LabelPair | None) -> None:
    """One line on ``mcp_coder.hub.bot``: ``<repo>#<n> <kind>[: reason]``."""

def _apply_records(
    records: list[DispatchRecord], ctx: CycleContext
) -> dict[IssueKey, Fact[IssueData]]:
    """Log every record; return the replacement issues (cache patches mirrored)."""
```

## HOW

- Imports: `WORKFLOW_MAPPING` from `workflows/coordinator/workflow_constants.py`;
  `get_promotions`, `get_labels_config_path`, `load_labels_config` from
  `config/label_config.py`; `DispatchResult` from `workflows/coordinator/core.py`;
  `IssueData` from `mcp_coder.mcp_workspace_github`; `copy`.
- In `LaunchBotCycle.run`, add a `finally` to the `try` of step 2:
  `issues = _apply_records(records, ctx)`; return `CycleResult(..., issues=issues)`
  on every handled path: normal, rate limit, and the handled errors
  (`JenkinsError`, `DispatchLockError`, `ValueError`). The coordinator has
  already patched the cache for every record collected before the error, so the
  hub mirrors them. A re-raised exception still logs the records collected so far
  (no `CycleResult`, so no replacements).
- Labels config is loaded only when a park record exists.

## ALGORITHM

```
promotions = get_promotions(load_labels_config(get_labels_config_path())) if any park record else []
current = {}; out = {}
for rec in records:
    key = ctx.registry.canonical_key(rec.repo, rec.issue); issue = current.get(key) or ctx.snapshot.issues.get(key)
    pair = _label_pair(rec, issue, promotions) if issue else None; _log_record(rec, pair)
    if pair is None or rec.result is STARTED_LABEL_RATE_LIMITED: continue
    current[key] = _swap(issue, *pair); out[key] = Fact(current[key], <ctx.snapshot.repos[ref.name].last_fetched or None>)
return out
```

- `_label_pair`, dispatch: first label in `issue["labels"]` that is a
  `WORKFLOW_MAPPING` key → `(label, WORKFLOW_MAPPING[label]["next_label"])`.
  Park: first `(_, to, blocked)` in `promotions` with `blocked` and
  `to in issue["labels"]` → `(to, blocked)`. Otherwise `None` (e.g. an issue
  escalated from `status-10` and dispatched in the same run: no replacement; the
  next `issue_cache` poll shows it).
- `_swap`: `copy.copy(issue)`, `labels = [l for l in issue["labels"] if l != old]`,
  then `labels if new in labels else [*labels, new]` (as `_apply_escalations`).
- `_log_record`:
  - park → INFO `"%s#%d parked: %s"` with `pair[1]`; without a pair `"%s#%d parked"`;
  - dispatch → kind `rec.result.value` (`started`, `not_started`,
    `started_label_rate_limited`), reason = `WORKFLOW_MAPPING[pair[0]]["workflow"]`
    when a pair exists; INFO for `STARTED`, WARNING otherwise (failure line).
- `fetched_at`: `ref = ctx.registry.by_full_name(rec.repo)`, then
  `ctx.snapshot.repos.get(ref.name)`'s `last_fetched`; `None` when unknown.
  Never `now`: the next poll must win the newer-read merge.

## DATA

`dict[IssueKey, Fact[IssueData]]` → `CycleResult.issues`. `CycleResult.log_lines` stays `()`.

## Tests (first) — added to `tests/hub/core/cycles/test_launch_bot.py`

Reuse that file's `FakeDispatch` and config fixtures. Snapshot built with `make_snapshot(issues=..., repos={RepoName("a"): RepoState(last_fetched=EARLIER)})`,
registry `make_registry("a")` (full name `owner/a`), `FakeDispatch` appending records.
Patch `launch_bot.load_labels_config` / `get_labels_config_path` with a config whose
`status-01` promotes to `status-02:awaiting-planning`, blocked target
`status-01b:analysed-awaiting-blocker`.

- `STARTED` on a `status-02:awaiting-planning` issue → replacement with
  `status-03:planning`, other labels kept, snapshot dict and its label list unchanged
  (identity / equality checks), `fetched_at == EARLIER`.
- `NOT_STARTED` → replacement too; `STARTED_LABEL_RATE_LIMITED` → none.
- Park record → `status-02` swapped for `status-01b`.
- Park then dispatch of one issue apply in sequence.
- Issue missing from the snapshot / label not in `WORKFLOW_MAPPING` → no
  replacement, line still logged without reason.
- Log lines (caplog on `mcp_coder.hub.bot`): exact text and level per record kind,
  repo spelled `owner/a`.
- Dispatch fake appends one record then raises `RuntimeError` → the line is logged
  and the exception propagates.
- Rate limit after one record → `CycleResult.rate_limit` set and the replacement present.
- Records collected, then `JenkinsError` (parametrized) → summary `"failed: …"` and
  the replacements present:
  - a `STARTED` dispatch record, then `JenkinsError` (as from `_recheck_after_delay`
    or the trust gate) → the dispatch replacement;
  - park records of repo `a`, then `JenkinsError` (as from repo `b`'s capacity
    check; registry `make_registry("a", "b")`) → the park replacements.
- Merge check: `EngineState.merge` of the replacement and then a poll fact read
  later than `EARLIER` → the poll wins.
