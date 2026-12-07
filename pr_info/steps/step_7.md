# Step 7 — `hub/core/notify.py`

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`).
Implement step 7 only: write the tests first, then the code, then run the checks
listed in the summary until all pass. This step is exactly one commit.

## WHERE
- New `src/mcp_coder/hub/core/notify.py` (Qt-free)
- Tests: new `tests/hub/core/test_notify.py`

## WHAT
```python
GATE_TIMEOUT = timedelta(minutes=10)

@dataclass(frozen=True)
class Notification:
    issue: IssueKey
    level: Attention
    reason: str

def compared_rows(snapshot: HubSnapshot) -> dict[IssueKey, RowView]: ...
def attention_count(snapshot: HubSnapshot) -> int: ...
def worst_level(snapshot: HubSnapshot) -> Attention: ...
def diff(prev: HubSnapshot, new: HubSnapshot) -> list[Notification]: ...
def gate_open(snapshot: HubSnapshot, first_taken_at: datetime) -> bool: ...
def format_notification(note: Notification) -> str: ...
```
Module docstring: notifications are computed by diffing delivered snapshots in
the UI (the bridge is latest-wins); they are not a snapshot field.

## ALGORITHM
```
compared_rows(s)   = {row.key: row for row in s.scope_rows if not row.context}
attention_count(s) = count of compared rows with attention >= RED
worst_level(s)     = max(row.attention over compared rows, default NONE)
diff(prev, new):   old = compared_rows(prev)
    for key, row in compared_rows(new).items():   # new.scope_rows order
        before = old.get(key)
        if before and row.attention >= RED and row.attention > before.attention:
            yield Notification(key, row.attention, row.attention_reasons[0] if row.attention_reasons else "")
gate_open(s, first) = all(st.last_ok is not None or st.last_error is not None
                          for st in s.sources.values()) or s.taken_at - first >= GATE_TIMEOUT
```
`format_notification`: `f"{repo}#{number} {level}: {reason}"` with level
`"red"` / `"dark red"` and `": {reason}"` omitted when empty; `repo` is the
part after `/` of the key's full name.

## DATA
- `diff` → `list[Notification]`, in `new.scope_rows` order (priority).
- `gate_open` → `bool`.

## Tests (write first)
`test_notify.py` (use `make_row`, `make_snapshot`; `SourceState` from `model`):
- below red → red; below red → dark red; red → dark red → one notification each.
- dark red → red, red → red, none → yellow → no notification.
- key only in `new` (added) or only in `prev` (removed) → none.
- context rows ignored in `diff`, `attention_count` and `worst_level`.
- `reason` = first attention reason; empty reasons → `""`.
- `attention_count` counts red + dark red; `worst_level` with no rows → `NONE`.
- `gate_open`: a source with neither `last_ok` nor `last_error` → False; all
  sources with `last_ok` or `last_error` → True; empty sources → True;
  `taken_at - first == 10 min` with an unrun source → True; 9 min → False.
- `format_notification` texts.
