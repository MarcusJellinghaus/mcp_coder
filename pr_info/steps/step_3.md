# Step 3 — Readable tooltips on tinted status bar items

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only, tests
> first. Then run the project's checks and fix what they report.

## WHERE

`src/mcp_coder/hub/ui/footer.py`

## WHAT

`_style(item: FooterItem, dark: bool) -> str` — same signature.

## HOW

A stylesheet without a selector also applies to the widget's tooltip. Limit it to the label
class. A `QLabel` selector is not enough: the tooltip is itself a `QLabel` subclass.

## ALGORITHM

```
if attention is NONE: return ""
return f"_FooterLabel {{ background-color: {colour.name()}; }}"
```

If the test shows that the class selector does not match the label, use an object name on
`_FooterLabel` and the selector `QLabel#<name>` instead.

## DATA

The stylesheet string.

## TESTS

`tests/hub/ui/test_footer.py`, written first, with a dark palette and a tinted item:

- the grabbed label shows the tint colour;
- the shown tooltip (`QToolTip.showText(..., label)`, the top-level widget of class `QTipLabel`)
  does not have the tint as background.

Existing style tests stay unchanged.

Slow or integration tests: `tests/hub/ui/test_footer.py` (`hub_ui_integration`).
