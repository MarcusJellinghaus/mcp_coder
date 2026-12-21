# Step 4 — `EVENT: done` once per entry

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` with TDD: test first, then code. Contract row: WC-99. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/epic_watch.py` — `EpicWatch._label_event`
- Test: `tests/hub/core/watch/test_scenarios_epic.py`

## WHAT

No new functions. Event key `("done", entry.key)` in the existing `_events` set via `_fresh`.

## HOW / ALGORITHM

In `_label_event`, after `self._reported.add(state_key)` and unpacking `name, detail, commands = decided`:

```
if name == "done" and not self._fresh(("done", entry.key)):
    return
```

(`done` has no `next:` line, so returning before it is safe.)

## Tests (write first)

- `test_wc99_done_once_per_entry` (epic): set up an `--issues` extra that is no sub-issue (see `test_wc86_issues_add_entries_that_are_no_sub_issue`). Close it → one `EVENT: done <entry> closed`. Then set `status-99:merged` on the closed issue → no second `EVENT: done` for it (`sum("EVENT: done <entry>" in line ...) == 1` after running on).

## DATA

None.
