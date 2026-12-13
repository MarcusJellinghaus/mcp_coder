# Step 6 — Start-up notification: title `NOTIFY_TITLE`, summary in the body

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/tray.py` — `HubTray.on_snapshot`, the gate-open branch.
- `tests/hub/ui/test_tray.py`

## WHAT

No new functions. In `on_snapshot`:

```python
if sum(counts):
    summary = attention_text(*counts)
    self._notify(NOTIFY_TITLE, [summary, *reasons], None)
```

## HOW

- Only the title argument changes (was the summary sentence); the body stays the summary followed by the reasons, so the logged lines are unchanged.
- `NOTIFY_TITLE` docstring: "Title of every tray message: the start-up summary and the rows that turned red."
- `on_snapshot` docstring: the start-up message is titled `NOTIFY_TITLE`.

## DATA

- Start-up message: `(NOTIFY_TITLE, "2 issues need attention")` (plus reason lines when present), clipped by `TITLE_MAX` / `TEXT_MAX` as before.

## Tests (write first)

In `test_tray.py`, every start-up message assertion changes its title from the summary to `NOTIFY_TITLE` (`"mcp-coder hub"`), the body unchanged — e.g. `[(summary, summary)]` → `[(NOTIFY_TITLE, summary)]` and `("1 issue, 1 PR need attention", "1 issue, 1 PR need attention")` → `(NOTIFY_TITLE, "1 issue, 1 PR need attention")`. `test_long_messages_are_clipped` keeps its body assertion.
