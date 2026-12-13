# Summary — #1810 feat(hub): Help → Copy diagnostics

## Goal

Help → Copy diagnostics… opens a read-only text dialog with a Copy button. It shows the
hub's current state (the last applied `HubSnapshot`, settings-derived modes, About text,
log tail) as Markdown sections plus one fenced JSON block, redacted and size-capped, so an
AI can diagnose the hub. The Qt-free `row_details_text(row)` built here is reused by #1808's
row Details… dialog.

## Architectural / design changes

- **New Qt-free core module `hub/core/diagnostics.py`** — a leaf: only `hub/ui` imports it;
  nothing in `hub/core` does (an import cycle through `publish` would follow, because
  `columns/basic.py` imports `publish`). It holds:
  - `to_jsonable(obj)` — one recursive converter (no `JSONEncoder.default`): enum → name,
    NamedTuple → `_asdict()`, dataclass → its fields (so `PrCell` / `GroupNode` fields added
    by sibling issues appear without edits), mapping keys `IssueKey` → `owner/repo#N`,
    `PartKey` → `.name`, else `str`; datetime → ISO; set / frozenset → `sorted(key=str)`;
    a nested `RowView` → its key text (keeps `GroupNode.row` / `children` small);
    anything else → `str`.
  - `clean(obj)` — **one walk** over the JSON-safe structure that does all safety work:
    key redaction (key contains a `SENSITIVE_KEY_PATTERNS` entry, case-insensitive →
    `REDACTED_VALUE`), token scrubbing of **every** string (`scrub_text`), string cap
    (`MAX_TEXT`) and list cap (`MAX_ITEMS`, then `"…and K more"`).
  - `scrub_text(text)` — new regex: `ghp_` / `gho_` / `ghs_` / `ghu_` / `github_pat_`
    tokens, `Bearer …`, and `key=value` / `key: value` pairs whose key matches
    `SENSITIVE_KEY_PATTERNS`. No bare-hex rule → 40-hex commit SHAs survive.
  - `row_details_text(row)` — the row Details list: attention level + reasons, why-lines,
    listed-because, PR flags, hold reasons.
  - `build_diagnostics(snapshot, about_text, log_tail, settings, columns) -> str` — builds
    **one** dict of sections → `to_jsonable` → `clean` → renders Markdown (one generic
    recursive renderer, no per-section formats) and the fenced JSON block from that same
    cleaned dict.
- **Hidden-row counts** are computed in the builder from `snapshot.scope_rows` with two
  buckets: `show` (fails `filters._passes` with `Filters.from_settings(settings)`) and
  `column_filters` (passes Show but fails `row_passes` with `snapshot.column_filters` and
  `filterable_columns(columns)`). A row failing both counts under Show.
- **Global facts**: every fact with `fetched_at` / `error`; `value` only for the whitelist
  `executors`, `rate_limit`, `cpu`, `bot_summary`, `launch_capacity`, `sessions_summary`,
  `me`; other facts get a `count` when sized (`open_prs` → `len(rows)`, `launch_preview` →
  `len(eligible)`), otherwise nothing. `LAUNCH_PREVIEW` / `STATUS_ROWS` values never appear.
- **Rows**: attention ≥ yellow first, then `snapshot.rows` order, up to `MAX_ROWS` (500),
  then `"…and K more rows"`. Entry: key, kind, status, category, assignment, work order,
  stale parts, `row_details_text`, cell texts (`render[col].text` only) and the generic
  `pr` cell (keeps `head_sha` for diagnosis).
- **UI**: `WindowChrome.show_diagnostics()` collects the inputs (`self.model.snapshot`,
  ring-buffer tail, `current_about().text`, `engine.settings.snapshot()`, `self._columns`)
  and opens `show_text_dialog(..., copy=True)` for review before copying. Help menu order:
  Legend, Copy diagnostics…, About….

Constants in `diagnostics.py`: `MAX_TEXT = 2000`, `MAX_ITEMS = 1000`, `MAX_ROWS = 500`,
`LOG_TAIL_LINES = 200`, `VALUE_FACTS`, `NO_SNAPSHOT_TEXT = "no snapshot yet"`,
`NO_LOG_TEXT = "log buffer unavailable"`.

## Files

Created:
- `src/mcp_coder/hub/core/diagnostics.py`
- `tests/hub/core/test_diagnostics.py` (step 1: conversion, redaction, row details)
- `tests/hub/core/test_diagnostics_build.py` (step 2: the builder)

Modified:
- `src/mcp_coder/hub/ui/window_chrome.py` (Help → Copy diagnostics…, `show_diagnostics`)
- `tests/hub/ui/test_window_chrome.py` (menu order, diagnostics dialog)
- `docs/hub/data-model.md` (diagnostics export note after §4.11)

## Steps

1. `to_jsonable`, `clean` / `scrub_text`, `row_details_text` + unit tests.
2. `build_diagnostics` (sections, global facts, hidden counts, rows, links, log tail,
   Markdown + JSON) + unit tests.
3. Help → Copy diagnostics… in the window, UI test update, docs note.
