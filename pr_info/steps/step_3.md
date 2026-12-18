# Step 3 — Statuses section in Help → Legend

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Add two Qt-free helpers to `hub/core/legend.py` and a Statuses section (before Symbols) to the legend HTML in
`hub/ui/legend.py`, generated from the label catalogue. Tests first. One commit.

## WHERE
- `src/mcp_coder/hub/core/legend.py` — new `ACTORS`, `statuses_in_flow_order`, `actor_text`; extend the module docstring by one sentence.
- `src/mcp_coder/hub/ui/legend.py` — new `STATUSES_HEADING`, `_statuses_html`, `_row_colour_cell`; `legend_html` inserts the section; module docstring mentions it.
- `tests/hub/core/test_legend.py` — core tests.
- `tests/hub/ui/test_legend.py` — HTML tests.

## WHAT
Core (`hub/core/legend.py`, imports `from .labels import LabelCatalogue, StatusInfo`):
```python
ACTORS: dict[str, str] = {
    "human_action": "human",
    "bot_pickup": "bot (queued)",
    "bot_busy": "bot (running)",
}
"""Who acts on a status, in words, by ``StatusInfo.category``."""

def statuses_in_flow_order(catalogue: LabelCatalogue) -> tuple[StatusInfo, ...]: ...
def actor_text(info: StatusInfo) -> str: ...
```
UI (`hub/ui/legend.py`):
```python
STATUSES_HEADING = "<h3>Statuses</h3>"
def _row_colour_cell(attention: str | None, dark: bool) -> str: ...
def _statuses_html(dark: bool) -> str: ...
```

## HOW
- `_statuses_html` calls `load_label_catalogue()` (from `..core.labels`) itself; `legend_html(dark)` keeps its signature and returns: attention table → `_statuses_html(dark)` → `_symbols_html()` (Symbols stays last).
- Row colour reuses existing tables: `LEVELS` (`..core.assess.attention`) maps `"yellow"/"red"/"dark_red"` to `Attention`; `ATTENTION_LEVELS[level]` (`.tree_model`) gives `name` and `tint`; the swatch colour goes through `_swatch(tint, dark)` (keeps `test_dark_legend_has_the_dark_swatches_only` valid).
- Chips use the raw label colour (`#` + `color`), as the Status column's chip does.
- All text through `html.escape`.
- No `—`, `!`, `?`, `✓`, `✗` concerns: the glyph-count tests only read text after `SYMBOLS_HEADING`.

## ALGORITHM
```
statuses_in_flow_order: sorted(catalogue.statuses.values(), key=(flow is None, flow or 0))  # stable → file order on ties
actor_text: "" if category is None; words = ACTORS[category]; append ", bots follow up" if bots_follow_up
_row_colour_cell: None → "<td>none</td>"; else entry = ATTENTION_LEVELS[LEVELS[a]];
                  '<td bgcolor="{_swatch(entry.tint, dark)}">{entry.name.lower()}</td>'
_statuses_html: rows = per status: chip td | <code>name minus "status-"</code> | description | actor_text | row colour
                then a "<b>Ignore labels</b>" row (colspan 5), then per catalogue.ignore_specs.values():
                chip td | <code>name</code> | description (colspan 3)
                return STATUSES_HEADING + '<table cellspacing="2" cellpadding="4">' + rows + "</table>"
```
Chip cell: `<td bgcolor="#{color}" width="16">&nbsp;</td>`.

## DATA
- `statuses_in_flow_order` → `tuple[StatusInfo, ...]` (every workflow label of `labels.json`).
- `actor_text` → e.g. `"human"`, `"bot (queued)"`, `"bot (running)"`, `"human, bots follow up"`, `""`.
- No new data classes; ignore lines read `IgnoreLabel` (`name`, `color`, `description`) directly.

## TDD
Core tests (`tests/hub/core/test_legend.py`):
1. Real catalogue (`load_label_catalogue()`): the names of `statuses_in_flow_order` are exactly `catalogue.statuses` keys; `flow` values are non-decreasing.
2. Synthetic config via `catalogue_from_config({"workflow_labels": [...]})` with labels in file order A(flow 20), B(flow 10), C(flow 10), D(no flow) → order B, C, A, D (ties keep file order, no flow last; a new label appears without code change).
3. `actor_text` parametrized over `StatusInfo` instances: each category → its words; `bots_follow_up=True` → `"human, bots follow up"`; `category=None` → `""`.

UI tests (`tests/hub/ui/test_legend.py`, both themes where cheap):
4. `STATUSES_HEADING` appears once and before `SYMBOLS_HEADING`.
5. Between the two headings, every status short name (`name.removeprefix("status-")`, escaped) appears, at increasing positions in `statuses_in_flow_order` order, and each status's escaped `description` and `actor_text(info)` (when non-empty) appear in the Statuses section; every ignore label name and description appears.
6. A red status (e.g. `status-91:pr-review-comments`) row's row-colour cell ends in `>red</td>` (not a bare `"red"` substring, which `"dark red"` also matches); a status without attention ends in `<td>none</td>`.
7. Existing tests (swatches light/dark, Symbols last and numbered, glyph counts) still pass unchanged.

Then implement core and UI until green.
