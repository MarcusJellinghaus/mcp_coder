# Step 3 — Tray counts the window's rows, splits issues / PRs

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 1 and the tray rows of "Decisions") and this file (`pr_info/steps/step_3.md`). Implement this step only, test first. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/notify.py`
- `src/mcp_coder/hub/ui/tray.py`
- Tests: `tests/hub/core/test_notify.py`, `tests/hub/ui/test_tray.py`

## WHAT

`notify.py`:
```python
def compared_rows(snapshot: HubSnapshot) -> dict[IssueKey, RowView]
    # non-context rows of snapshot.rows (was scope_rows), in rows order
def attention_counts(snapshot: HubSnapshot) -> tuple[int, int]
    # (issues, prs) needing attention, split by row.kind; replaces attention_count
def top_reasons(snapshot: HubSnapshot) -> tuple[str, ...]
    # attention reasons of the rows needing attention, rows order, de-duplicated
```
`worst_level` and `diff` keep their signatures (they read `compared_rows`). Update docstrings (`rows`, not `scope_rows`). Remove `attention_count` and update its callers (`tray.py`, `test_notify.py`).

`tray.py`:
```python
def attention_text(issues: int, prs: int) -> str
def tooltip_text(issues: int, prs: int, reasons: Sequence[str] = ()) -> str
```
Remove `summary_text` (it would duplicate `attention_text`): drop it from `__all__`, add `attention_text`; callers and tests use `attention_text`.
`HubTray` state: `self._counts: tuple[int, int]`, `self._reasons: tuple[str, ...]`, `self._icon_state: tuple[Attention, str] | None` (level, tooltip).

`on_snapshot`:
- `same_rows = self._prev is not None and snapshot.rows is self._prev.rows`.
- When not same: `_level = worst_level`, `_counts = attention_counts`, `_reasons = top_reasons`.
- `tooltip = tooltip_text(*counts, reasons)`; repaint when `(level, tooltip) != _icon_state`: `paint_icon(level, sum(counts))`, `setToolTip(tooltip)`.
- Start-up gate: when `sum(counts)`: `title = attention_text(*counts)`; `self._notify(title, [title, *reasons], None)` (`_notify` already clips to `TITLE_MAX` / `TEXT_MAX`).
- `_build`: initial tooltip `tooltip_text(0, 0)`.

## ALGORITHM

```
attention_text(i, p):
  parts = [f"{i} issue{'s' if i != 1 else ''}" if i] + [f"{p} PR{'s' if p != 1 else ''}" if p]
  if not parts: return "nothing needs attention"
  verb = "needs" if i + p == 1 else "need"
  return f"{', '.join(parts)} {verb} attention"
tooltip_text(i, p, reasons): text = "mcp-coder hub: " + attention_text(i, p)
  for r in reasons: stop when len(text) + 1 + len(r) > TOOLTIP_MAX; text += "\n" + r
  return text[:TOOLTIP_MAX]
```

## DATA

- `attention_counts` → `(issues, prs)`, e.g. `(0, 10)` → "10 PRs need attention"; `(3, 10)` → "3 issues, 10 PRs need attention"; `(1, 0)` → "1 issue needs attention".
- Filter changes don't notify: `diff` compares only keys present in both snapshots' `rows`.

## Tests (write first)

- `test_notify.py`:
  - a red row present in `scope_rows` but not in `rows` is not counted, not in `worst_level`, not notified.
  - `attention_counts` splits by `kind`; context rows ignored.
  - `top_reasons` de-duplicates and keeps rows order.
  - adapt existing tests to `rows` / `attention_counts`.
- `test_tray.py`:
  - `attention_text` cases above and zero; existing `summary_text` tests move to `attention_text`.
  - `tooltip_text` starts with `mcp-coder hub: `, never exceeds 127 characters with long reasons, includes reasons that fit.
  - icon is repainted when only the reasons change (same level and counts).
  - a footer-only snapshot (same `rows` object) keeps counts and notifies nothing.
  - start-up message title reads the new wording and its text lists the reasons.
