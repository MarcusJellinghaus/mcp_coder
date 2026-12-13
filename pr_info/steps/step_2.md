# Step 2 — `build_diagnostics`: sections, Markdown and JSON

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> Step 1 (`to_jsonable`, `clean`, `row_details_text` in
> `src/mcp_coder/hub/core/diagnostics.py`) is done. Write the tests first (append to
> `tests/hub/core/test_diagnostics.py`), then add `build_diagnostics` and its
> section helpers to `diagnostics.py`. Do not touch the UI. Run the project's checks for
> the changed modules and make them pass; one commit.

## WHERE

- Modify: `src/mcp_coder/hub/core/diagnostics.py`
- Modify: `tests/hub/core/test_diagnostics.py` (builder tests added to the step 1 file)

## WHAT

```python
MAX_ROWS = 500
LOG_TAIL_LINES = 200
NO_SNAPSHOT_TEXT = "no snapshot yet"
NO_LOG_TEXT = "log buffer unavailable"
VALUE_FACTS = frozenset({"executors", "rate_limit", "cpu", "bot_summary",
                         "launch_capacity", "sessions_summary", "me"})

def build_diagnostics(
    snapshot: HubSnapshot,
    about_text: str,
    log_tail: Sequence[LogLine] | None,
    settings: Settings,
    columns: Sequence[ColumnSpec],
) -> str: ...

# private helpers, each returning plain data for the dict
def _global_facts(snapshot) -> dict[str, dict[str, object]]
def _hidden_rows(snapshot, settings, columns) -> dict[str, int]
def _rows(snapshot) -> list[object]
def _row_entry(row: RowView) -> dict[str, object]
def _links(snapshot) -> dict[str, object]
def _log_tail(lines: Sequence[LogLine] | None) -> list[str] | str
def _markdown(value: Any, depth: int = 0) -> list[str]
```

## HOW

- Imports: `json`, `logging` (level names), `time` (log stamps); `Filters`, `_passes`, `row_passes`,
  `filterable_columns` from `.filters`; `unlinked_mode` from `.sources.pr_health`;
  `OPEN_PRS` from `.sources.open_prs`; `LAUNCH_PREVIEW` from `.sources.issue_cache`;
  `WORK_ORDER` from `.assess.work_order`; `LogLine` from `.log_buffer`; `Settings` from
  `.settings`; `ColumnSpec` under `TYPE_CHECKING` from `.columns.base`.
- Still no importer in `hub/core`.

## ALGORITHM

`build_diagnostics`:
```
data = {"about": about_text,
        "overview": {taken_at, view_mode: snapshot.view_mode.id, pr_mode: unlinked_mode(settings),
                     show: Filters.from_settings(settings).to_dict(), paused_until, config_error, settings_problem},
        "sources": snapshot.sources, "cycles": snapshot.cycles, "repos": snapshot.repos,
        "global_facts": _global_facts(snapshot), "hidden_rows": _hidden_rows(...),
        "rows": _rows(snapshot), "links": _links(snapshot), "footer": snapshot.footer, "log_tail": _log_tail(log_tail)}
safe = clean(to_jsonable(data))
md = ["# mcp-coder hub diagnostics"] + for each key: ["", f"## {key}", "", *_markdown(value)]
return "\n".join(md + ["", "## json", "", "```json", json.dumps(safe, indent=1, ensure_ascii=False), "```", ""])
```

`_global_facts` (sorted by part name):
```
entry = {"fetched_at": fact.fetched_at, "error": fact.error}
if name in VALUE_FACTS: entry["value"] = fact.value
elif fact.value is not None: count = len(v.rows) for open_prs, len(v.eligible) for launch_preview,
     len(v) when Sized and not str, else no count → entry["count"] = count
```

`_hidden_rows` — re-run the filters over `scope_rows`:
```
filters = Filters.from_settings(settings); lookups = filterable_columns(columns)
active = {cid: frozenset(ex) for cid, ex in snapshot.column_filters.items()}
show = sum(1 for r in scope_rows if not _passes(r, filters))
cols = sum(1 for r in scope_rows if _passes(r, filters) and not row_passes(r, active, lookups))
return {"scope_rows": len(scope_rows), "rows": len(rows), "show": show, "column_filters": cols}
```

`_rows`:
```
ordered = [r for r in rows if r.attention >= Attention.YELLOW] + [r for r in rows if r.attention < Attention.YELLOW]
entries = [_row_entry(r) for r in ordered[:MAX_ROWS]]
if len(ordered) > MAX_ROWS: entries.append(f"…and {len(ordered) - MAX_ROWS} more rows")
```
`_row_entry`: `key` (`key_text`), `kind`, `status` (`status.name` or None), `category`,
`assignment`, `work_order` (`cell.order` of `WORK_ORDER` or None), `stale`,
`details` (`row_details_text`), `cells` (`{cid: r.text for cid, r in row.render.items()}`),
`pr` (`row.cells.get(PR_CELL)`, encoded generically).

`_links`: counts of `links.blocking`, `links.epics`, `links.open_blockers`;
`open_blockers` as `"<key> ← <k1>, <k2>"` strings; `epic_progress` as
`"<key>: done/total"` strings; `groups` = `snapshot.groups` (generic; rows become key text).
`clean` caps the lists.

`_log_tail`: `None` → `NO_LOG_TEXT`; else for the last `LOG_TAIL_LINES` lines:
`f"{time.strftime('%H:%M:%S', time.localtime(line.time))} {logging.getLevelName(line.level)} {line.logger}: {line.message}"`
(`LogLine.time` is a float, as in `hub/ui/log_view.py`) plus
`"\n" + exc_text` when set (cut by `MAX_TEXT` in `clean`).

`_markdown(value, depth)` — generic, indent `"  " * depth`:
```
dict: "- k: v" for scalars / empty; "- k:" then _markdown(v, depth+1) for non-empty dict/list
list: "- v" for scalars; "-" then _markdown(item, depth+1) for dict/list
str with "\n": first line on the bullet, following lines indented one level deeper
top-level str (e.g. about): its lines as they are
```

## DATA

- Return: one `str` — `# mcp-coder hub diagnostics`, one `## <section>` per data key in
  the order above, then `## json` with one fenced `json` block of the same cleaned dict.

## Tests (added to `tests/hub/core/test_diagnostics.py`, written first)

Use `make_row`, `make_snapshot`, `NOW` from `tests/hub/builders.py`, `COLUMNS` from
`mcp_coder.hub.core.columns`, `Settings({...})`, `LogLine(...)`.
- Section order: the `## ` headings appear in the order above; the JSON block parses with
  `json.loads` and its top-level keys are in the same order.
- Secrets: a `SourceState(last_error="… token=ghp_<36> …")`, a `LogLine` message with
  `Authorization: Bearer abc.def` and `exc_text` with `password=hunter2` → none of the
  secrets in the output; a 40-hex `head_sha` in a row's `PR_CELL` survives.
- Size: 10 000 rows (`make_row(key=(repo, n))`) → output contains `"…and 9500 more rows"`
  and `len(text)` stays below a fixed bound (e.g. 3 000 000). Assert on length, not time.
- Row order: a yellow row after plain rows in `snapshot.rows` is listed first.
- Hidden rows: `Settings({"filters": {"show_human": False}})`, a `column_filters` entry on
  `status`, scope rows with: a human row, a row failing only the column filter, a human
  row failing both, a visible row → `show == 2`, `column_filters == 1`.
- Global facts: `cpu` value shown; `open_prs` and `status_rows` as counts; a marker
  string inside `STATUS_ROWS` and inside a `LaunchPreview` issue body never appears.
- Log tail: `None` → `"log buffer unavailable"`.
