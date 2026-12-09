# Step 7 — Tray skips unchanged snapshots (rule U5)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`). Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/ui/tray.py`
- Tests: `tests/hub/ui/test_tray.py`

## WHAT

`HubTray` gets three fields and `on_snapshot` uses them:

```python
self._level = Attention.NONE                      # last worst_level
self._count = 0                                   # last attention_count
self._icon_state: tuple[Attention, int] | None = None   # last painted (level, count)
def on_snapshot(self, snapshot: HubSnapshot) -> None
```

## HOW

- `same_rows = self._prev is not None and snapshot.scope_rows is self._prev.scope_rows` (true only for footer-only publishes: step 5 reuses rows, not the `scope_rows` tuple).
- `same_rows` → reuse `self._count` and the last level; skip `attention_count`, `worst_level` and `notify.diff`.
- Paint icon + tooltip only when `(level, count) != self._icon_state`.
- Before the start-up gate opens, `gate_open(snapshot, ...)` still runs on every snapshot (footer-only snapshots change `sources` / `taken_at`); the summary uses the cached count.
- `self._prev = snapshot` always.

## ALGORITHM

```text
if same_rows: level, count = self._level, self._count
else: level, count = worst_level(snapshot), attention_count(snapshot); store both
if icon and (level, count) != self._icon_state: setIcon(paint_icon(level, count)); setToolTip(...); store
gate: unchanged logic, summary from count
elif prev is not None and not same_rows: notes = diff(prev, snapshot) ...
self._prev = snapshot
```

## DATA

No new public API.

## Tests (write first)

In `tests/hub/ui/test_tray.py` (fake `TRAY_CLASS` recording calls, as the existing tests do):
- Two snapshots with equal `(level, count)` but new `scope_rows` → `setIcon` / `setToolTip` once.
- A snapshot made with `dataclasses.replace(prev, taken_at=...)` (same `scope_rows`) → no `diff` call (monkeypatch `tray.diff` to count) and no repaint.
- Before the gate: a same-`scope_rows` snapshot whose `sources` all have `last_ok` opens the gate and notifies the summary with the cached count.

## Checks

Format, mypy, ruff; `markers=["hub_ui_integration"]` on `tests/hub/ui/test_tray.py`; full unit suite. Commit: `perf(hub/ui): tray updates only on changed attention (#1662)`.
