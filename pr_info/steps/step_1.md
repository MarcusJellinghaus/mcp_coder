# Step 1 — Footer: hide the budget during a rate-limit pause

## LLM prompt

> Read `pr_info/steps/summary.md` (Part 1) and this file. Implement step 1 only, test first: write the tests below, see them fail, then change the two footer modules. Update the doc listed below. One commit.

## WHERE

- `src/mcp_coder/hub/core/footer/rate_limit.py`
- `src/mcp_coder/hub/core/footer/basic.py`
- `tests/hub/core/footer/test_rate_limit.py`
- `tests/hub/core/footer/test_basic.py`
- `docs/hub/data-inventory/snapshot-footer.md` (rows `engine_state` / `rate_limit`: budget hidden during a pause, its lines in the pause tooltip). Also grep `docs/hub/` for the `rate_limit` segment / pause tooltip text and align it.

## WHAT

```python
# footer/rate_limit.py
def resource_lines(snapshot: HubSnapshot) -> list[str]:
    """Return the tooltip line of each COUNTED_RESOURCES entry."""

def render_rate_limit(snapshot: HubSnapshot) -> FooterItem | None: ...
```

## HOW

- `resource_lines` wraps the existing `_resource_line` loop: `snapshot_status(snapshot)`, `now = snapshot.taken_at`.
- `render_rate_limit` calls `resource_lines` for its own lines; the "polls …" line is still appended only there.
- `basic.py` imports `resource_lines` from `.rate_limit` (no import cycle: `rate_limit.py` does not import `basic.py`).
- Update the `render_rate_limit` docstring: `None` while the engine-state segment shows the pause.

## ALGORITHM

```
render_rate_limit:
    if snapshot.paused_until is not None and snapshot.config_error is None:
        return None
    ... unchanged; lines = resource_lines(snapshot) + [stretch line]

render_engine_state, pause branch:
    tooltip = "\n".join([f"GitHub rate limit: GitHub sources and cycles resume at {until}",
                         *resource_lines(snapshot)])
```

## DATA

- `render_rate_limit` → `FooterItem | None`.
- Pause tooltip: first line unchanged, then one line per resource, e.g. `core: 3 988/5 000 · resets 23:40 · as of 2 min ago`; no "polls every …" line.

## TESTS

Write first:

- `test_rate_limit.py`
  - `paused_until` set, `core` 3 988/5 000 → `render_rate_limit` returns `None`.
  - `paused_until` and `config_error` both set → the budget item is still returned, unchanged text.
  - Existing tests: add `assert item is not None` where `.text` / `.tooltip` is read (the `_tooltip` helper accepts `FooterItem | None`). The no-pause cases, including "GitHub budget low — polls paused until HH:MM", stay as they are.
- `test_basic.py`
  - Pause tooltip lists `core` and `graphql` with values and "as of N min ago", and no "polls every" line.
  - Pause with a missing `graphql` record → `graphql: unknown`; an expired record → `budget reset`.
  - `test_engine_state_config_error` stays (config error wins).
  - Whole footer from one snapshot: render every segment of `footer.SEGMENTS` for the same snapshot (`{s.id: s.render(snapshot) for s in footer.SEGMENTS}`, as the existing `SEGMENTS` tests in this file use the registry). Parametrized over the snapshot, `core` 3 988/5 000 in each:
    - `paused_until` set → `engine_state` text is "GitHub paused until HH:MM", `rate_limit` is `None`;
    - `paused_until` and `config_error` set → `engine_state` is "config error", `rate_limit` is shown with "GitHub 3 988/5 000";
    - no pause → `engine_state` is `None`, `rate_limit` is shown with "GitHub 3 988/5 000".

Use a `RATE_LIMIT` global fact as `test_rate_limit.py` does (`make_snapshot(global_facts=..., taken_at=NOW, paused_until=...)`).

Slow / integration tests: none.
