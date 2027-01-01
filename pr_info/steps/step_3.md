# Step 3: labels on `DispatchRecord`, hub cleanup

One step: the new record fields are required, so producer and consumer change together.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/workflows/coordinator/park.py`, `cycle.py`
- `src/mcp_coder/hub/core/cycles/launch_bot_records.py`, `launch_bot.py`

## WHAT

```python
class DispatchRecord(NamedTuple):
    kind: Literal["dispatch", "park"]
    repo: str
    issue: int
    result: DispatchResult | None
    old_label: str  # intended swap; ``result`` says whether it was written
    new_label: str

def park_issues(...) -> list[ParkCandidate]:   # parameters unchanged
def _log_record(record: DispatchRecord) -> None:
```

## HOW

- `park_issues` collects and returns the parked candidates; update its docstring.
- `cycle.py` park records: `old_label=candidate.from_label`,
  `new_label=candidate.to_label`, `issue=candidate.issue["number"]`. Extending
  `records` with a generator is enough.
- `cycle._dispatch_one` records: `old_label=current_label`,
  `new_label=workflow_config["next_label"]`, for every result.
- `launch_bot_records.py`:
  - delete `_label_pair`, `LabelPair`, the promotions read, the
    `load_label_catalogue` import, the "Raises ValueError" docstring and unused
    imports;
  - log lines use the record: park → `parked: <new_label>`; dispatch →
    `<result>: <workflow of old_label>`.
- `launch_bot._dispatch_once`: drop the `try` / `except ValueError` around
  `_apply_records`.
- `launch_bot.py` module docstring: a replacement issue is built when the record's
  old label is on the snapshot issue.

## ALGORITHM (`_apply_records`, per record)

```
issue = current.get(key) or snapshot issue (None when key is None)
_log_record(record)
skip if issue is None, record.old_label not on it, or STARTED_LABEL_NOT_UPDATED
current[key] = swap_label(issue, record.old_label, record.new_label)
out[key] = Fact(current[key], _fetched_at(record, ctx))
```

The "old label on the issue" check stops a stale snapshot from showing two status labels.

## DATA

`park_issues`: parked candidates in input order. `_apply_records`: unchanged.

## TESTS

- `tests/workflows/coordinator/test_park.py`: compare the numbers of the returned
  candidates.
- `test_cycle.py`, `test_cycle_park.py`: records with the two labels.
- `tests/hub/core/cycles/test_launch_bot_records.py`:
  - record helpers pass the labels;
  - delete `test_broken_labels_file_with_a_park_record_ends_in_a_failed_summary`,
    `test_no_park_record_never_loads_the_labels`, the `labels_config` fixture and
    what only it used;
  - expected log lines now carry the workflow / blocked label, also for issues
    missing from the snapshot.
- Slow / integration: none.
