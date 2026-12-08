# Step 4 — Footer items carry id and zone

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/model.py`, `footer/base.py`, `footer/basic.py`, `footer/rate_limit.py`, `footer/sessions.py`, `footer/launch_bot.py`, `footer/jenkins.py`, `footer/filters.py`, `publish.py`
- Tests: `tests/hub/core/test_publish.py`, `tests/hub/core/footer/*`
- Docs: `docs/hub/data-model.md` (add the `FooterItem` definition), `docs/hub/data-inventory/snapshot-footer.md`

## WHAT
```python
FooterZone = Literal["left", "centre", "right"]   # model.py

@dataclass(frozen=True)
class FooterItem:
    text: str
    tooltip: str | None = None
    attention: Attention = Attention.NONE
    id: str = ""
    zone: FooterZone = "left"

@dataclass(frozen=True)
class FooterSegment:
    id: str
    order: int
    render: Callable[[HubSnapshot], FooterItem | None]
    zone: FooterZone = "left"
```

## HOW
- `publish.build_snapshot`: `dataclasses.replace(item, id=segment.id, zone=segment.zone)` for each rendered item. Renderers stay unchanged.
- Segment registrations (id, order, zone):
  `last_fetch 10 left`, `engine_state 20 left`, `rate_limit 30 left`, `sessions 35 centre`, `launch_bot 40 centre`, `executors 45 centre`, `cpu 50 right`, `filters_active 60 right`.

## ALGORITHM
```
footer = tuple(
    replace(item, id=seg.id, zone=seg.zone)
    for seg in sorted(segments, key=order)
    if (item := seg.render(snapshot)) is not None)
```

## DATA
`HubSnapshot.footer` items now have `id` and `zone`; the UI still renders them as before (the three-zone widget comes in step 10).

## Tests
- Publish: every footer item carries its segment's id and zone.
- Segment orders are distinct; zones as listed.

## Commit
`feat(hub): footer items carry segment id and zone`
