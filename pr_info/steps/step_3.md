# Step 3 — Shared level table, legend dialog, Next Action header tooltip

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 3** from `pr_info/steps/step_3.md`.
> Write the tests first, then the code, and make all checks pass. One commit for this step.

## Goal

- One shared attention level table: names, row tints and "!" colours.
- Help → Legend becomes an HTML dialog with theme-aware swatches.
- `ATTENTION_LEGEND` is split into a one-line Next Action header tooltip and the Help text
  (`legend_html`).

## WHERE

- `src/mcp_coder/hub/core/notify.py` — `ATTENTION_MARKER = "!"` (the glyph is a plain string
  constant in core, Decision 18), with a one-line docstring
- `src/mcp_coder/hub/ui/tree_model.py` — `AttentionLevel`, `ATTENTION_LEVELS`, derived
  `ATTENTION_COLOURS`, `NEXT_ACTION_HEADER_TIP` (replaces `ATTENTION_LEGEND`), `__all__`
- `src/mcp_coder/hub/ui/legend.py` — **new**: `legend_html`, `show_legend_dialog`
- `src/mcp_coder/hub/ui/window_chrome.py` — `show_legend` calls `show_legend_dialog(self)`;
  drop the `ATTENTION_LEGEND` import and, if no longer used, the `QMessageBox` import

## WHAT

```python
# tree_model.py
class AttentionLevel(NamedTuple):
    """Name and colours of one attention level; the one table the legend and the "!" read."""
    name: str          # "Yellow", "Red", "Dark red"
    tint: str          # light row background, #rrggbb (dark: theme.background maps it)
    marker: str        # "!" colour in a light palette
    dark_marker: str   # "!" colour in a dark palette

ATTENTION_LEVELS: dict[Attention, AttentionLevel] = {
    Attention.YELLOW: AttentionLevel("Yellow", "#fff4c2", "#8a5a00", "#ffd54f"),
    Attention.RED: AttentionLevel("Red", "#f9c9c9", "#c62828", "#ff8a80"),
    Attention.DARK_RED: AttentionLevel("Dark red", "#e39a9a", "#6d0000", "#ffcdd2"),
}
ATTENTION_COLOURS: dict[Attention, QColor] = {
    level: QColor(entry.tint) for level, entry in ATTENTION_LEVELS.items()
}
NEXT_ACTION_HEADER_TIP = (
    "Row colour = attention; hover a row's ! for the reasons. Help → Legend explains the colours."
)

# legend.py
def legend_html(dark: bool) -> str: ...
def show_legend_dialog(parent: QWidget | None) -> QDialog: ...
```

The tint values must stay exactly as today: `DARK_BACKGROUNDS` keys and many tests depend on
them. The marker colours are suggestions; any values work if the "!" stays readable on its own
level's tint in the same theme.

## HOW

- `headerData`: return `NEXT_ACTION_HEADER_TIP` where it returned `ATTENTION_LEGEND`.
- `legend.py` imports only `html`, PySide6, `..core.model.Attention`,
  `..core.columns.jenkins` (`WAITING_BG`, `RUNNING_BG`, `SUCCESS_BG`, `FAILED_BG`),
  `..core.notify.ATTENTION_MARKER`, `.keep_alive.keep_until_finished`,
  `.theme` (`background`, `is_dark`), and
  `.tree_model` (`ATTENTION_LEVELS`, `GREY`).
- Swatch colour: `background(QColor(hex), dark).name()`. This is the same mapping the tree
  uses, so the swatches match the rows in both themes.
- Swatches are table cells with `bgcolor`, which `QTextBrowser`'s HTML subset supports.
  Escape all text with `html.escape`.
- `show_legend_dialog(parent)`:
  - Creates a non-modal `QDialog` titled "Legend" with `WA_DeleteOnClose`.
  - Adds a `QTextBrowser` (`setOpenLinks(False)`), with
    `setHtml(legend_html(is_dark(dialog.palette())))`, and a Close `QDialogButtonBox`.
  - Resizes to about 640×520, shows the dialog and returns it.
  - Without a parent it calls `keep_until_finished(dialog)`, as `show_text_dialog` does.
- `WindowChrome.show_legend`: `show_legend_dialog(self)`. Update its docstring.

## ALGORITHM

```
legend_html(dark):
    rows = []
    for level in (YELLOW, RED, DARK_RED):
        rows += swatch_row(ATTENTION_LEVELS[level].tint, name, SENTENCE[level], EXAMPLES[level])
    rows += grey-text row; Jenkins rows for WAITING/RUNNING/SUCCESS/FAILED_BG
    return heading + table(rows) + "<p>! = hover for the reason</p>" + tasks-vs-progress paragraph
```

## DATA — legend content (module-level constants in `legend.py`)

| Level | Sentence | Examples |
|---|---|---|
| Yellow | automation handles it | status 71/72/81/82; nobody assigned; session folder missing; "all sub-issues closed" |
| Red | needs you, a process exists | failed steps (03f/06f/09f/14f/17f, 73/74/83/84); status-91 review comments; review feedback not yet escalated; "PR #N: behind base" |
| Dark red | nothing covers it, look | 99f merge failed; two or unknown status labels; "status-10 but branch not_found / ambiguous"; untrusted author; Jenkins/label mismatch; two sessions on one issue |

- Grey text: "dimmed by the view mode, or data that is out of date". The sample text is coloured
  `GREY.name()`.
- Jenkins cell: waiting (`WAITING_BG`), running (`RUNNING_BG`), success (`SUCCESS_BG`), failed
  (`FAILED_BG`), each through `background(…, dark)`.
- `f"{ATTENTION_MARKER} = hover for the reason"`.
- "Tasks column = open / total checkbox tasks in the issue body; (d/t) after a parent row's
  title = done / total sub-issues of the epic."
- Not included: "The reasons are listed …" and the link explanation.

## Tests (write first)

- `tests/hub/ui/test_legend.py` (new; `hub_ui_integration` marker + `importorskip`):
  - Light: the HTML contains each `ATTENTION_LEVELS` tint and the four Jenkins colours,
    lower-case `#rrggbb`.
  - Dark: it contains the `DARK_BACKGROUNDS` value of each of those, and no light tint.
  - It contains "Yellow", "Red", "Dark red", "all sub-issues closed", "behind base", "99f",
    "Grey", "! = hover for the reason" and "(d/t)".
  - It contains neither "The reasons are" nor "Underlined".
  - `show_legend_dialog(None)` returns a visible dialog whose `QTextBrowser` plain text
    contains "Dark red". Close it in the test.
- `tests/hub/ui/test_window_chrome.py::test_help_legend_is_the_last_menu_and_shows_the_legend`:
  monkeypatch `mcp_coder.hub.ui.window_chrome.show_legend_dialog` with a spy that records the
  parent. Assert it was called once with `window`. Drop the `QMessageBox` / `ATTENTION_LEGEND`
  parts.
- `tests/hub/ui/test_tree_model_roles.py::test_next_action_header_tooltip_is_the_legend`:
  rename it and assert `NEXT_ACTION_HEADER_TIP`.
- Add a test that `ATTENTION_COLOURS[level].name() == ATTENTION_LEVELS[level].tint` for every
  level. The existing `ATTENTION_COLOURS` users (footer, tray, theme tests) must pass unchanged.
