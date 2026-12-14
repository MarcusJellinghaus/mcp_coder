# Step 2 — Render the Symbols section in Help → Legend

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) of issue #1822. Step 1 (`hub/core/legend.py` with
`SYMBOLS`) is done. Update the tests first, then the code. One commit for the
whole step. The UI legend tests carry the `hub_ui_integration` marker; run
them with `markers=["hub_ui_integration"]`.

Precondition: `src/mcp_coder/hub/core/legend.py` defines `SYMBOLS`. If it
does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/ui/legend.py`
- `src/mcp_coder/hub/ui/tree_model.py`
- `tests/hub/ui/test_legend.py`

## WHAT

`hub/ui/legend.py`:
- Delete `TASKS_TEXT` and the `marker` / `! = hover for the reason` paragraph.
  Drop the then-unused `ATTENTION_MARKER` import.
- Add the heading constant and one helper:

```python
SYMBOLS_HEADING = "<h3>Symbols</h3>"
"""Heading of the numbered symbol list; the last section of the legend."""

def _symbols_html() -> str:
    """Return the Symbols heading and an ``<ol>`` of ``SYMBOLS``, one item per entry."""
```

- `legend_html(dark)` returns the existing heading and table, then
  `_symbols_html()`. Update its docstring ("…then the numbered Symbols list")
  and the module docstring.

`hub/ui/tree_model.py`:

```python
NEXT_ACTION_HEADER_TIP = (
    f"Row colour = attention; hover a row's {ATTENTION_MARKER} for the reasons."
    " Help → Legend explains the colours and symbols."
)
```

## HOW

- `from ..core.legend import SYMBOLS` in `ui/legend.py`.
- `QTextBrowser` numbers `<ol>` items itself; the HTML carries no digits for
  the numbers and no colours (the list inherits the light / dark theme).

## ALGORITHM

```
items = []
for entry in SYMBOLS:
    items.append(f"<li><b>{escape(entry.glyph)}</b> "
                 f"({escape(entry.column.header)}): {escape(entry.meaning)}</li>")
return SYMBOLS_HEADING + "<ol>" + "".join(items) + "</ol>"
```

The separator is `": "`, not a dash, so `—` (`NO_ACTION`) appears once.

## DATA

`legend_html(dark)` → `"<h3>Row colour = attention</h3><table>…</table><h3>Symbols</h3><ol><li>…</li>×13</ol>"`.

## Tests — `tests/hub/ui/test_legend.py` (update first)

- `test_legend_text`: remove `"! = hover for the reason"` and `"(d/t)"` from
  the expected texts; add `assert "Tasks column" not in html`.
- New `test_symbols_section_counts_each_glyph(dark)` (parametrised over
  `False` / `True`):
  ```
  html = legend_html(dark)
  section = html.split(SYMBOLS_HEADING, 1)[1]   # heading present exactly once
  expected = Counter(entry.glyph for entry in SYMBOLS)
  for glyph, count in expected.items():
      assert section.count(html_escape(glyph.strip())) == count, glyph
  ```
  (`?` → 2; the order and progress glyphs come from the formatters: `#1`, `(2/5)`.)
- New `test_symbols_section_is_last_and_numbered`: `html.count(SYMBOLS_HEADING) == 1`,
  the section ends with `"</ol>"`, `section.count("<li>") == len(SYMBOLS)`,
  and every `entry.column.header` appears in the section.

`tests/hub/ui/test_tree_model_roles.py` compares the header tooltip with the
constant itself and needs no change.
