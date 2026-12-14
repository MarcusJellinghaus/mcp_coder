# Step 2 — Diagnostics: JSON only, slim rows, stall summary

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) of
issue #1848. Step 1 (`hub/core/stall_text.py`) is done. Write the tests first, then the code.
Keep it minimal (KISS). One commit: tests + implementation + docs, all checks passing.

## WHERE

- Modify `src/mcp_coder/hub/core/diagnostics.py`
- Modify `tests/hub/core/test_diagnostics.py`
- Modify `docs/hub/data-model.md` (diagnostics export paragraph, §4.11 area)

## WHAT

```python
def build_diagnostics(snapshot, about_text, log_tail, settings, columns) -> str  # signature unchanged
def _row_entry(row: RowView) -> dict[str, object]                                # new fields
def _stalls(lines: Sequence[LogLine] | None) -> dict[str, int | None] | str      # new
```

Delete `_markdown`, `_bullet`, `_scalar`. `row_details_text` stays unchanged.

## ALGORITHM

`build_diagnostics`:

~~~
data = {... as today, plus "stalls": _stalls(log_tail) inserted right before "log_tail"}
safe = clean(to_jsonable(data))
return "\n".join(["# mcp-coder hub diagnostics", "", "```json",
                  json.dumps(safe, indent=1, ensure_ascii=False), "```", ""])
~~~

`_stalls`:

```
if lines is None: return NO_LOG_TEXT
ms = [v for line in lines[-LOG_TAIL_LINES:]
      if line.logger == STALL_LOGGER and (v := stall_ms(line.message)) is not None]
return {"count": len(ms), "max_ms": max(ms, default=None)}
```

`_row_entry`:

```
skip = {"status", "repo", "issue", "work_order"}          # cells repeating other fields
entry = {key, kind, status name, category, assignment, attention (row.attention),
         attention_reasons, why, selected_by, hold_reasons=[r.text for r in row.hold_reasons],
         work_order, stale, cells={cid: r.text for cid, r in row.render.items() if cid not in skip and r.text},
         pr}
return {k: v for k, v in entry.items() if v not in (None, "") and not (isinstance(v, Sized) and not v)}
```

(Write the empty check as a small helper `_empty(value) -> bool`: `None`, `""`, or an empty
sized container; `False` and `0` are kept.) Name the skipped cell ids by a module constant
`_REPEATED_CELLS` with a comment saying which field each repeats.

## HOW

- Import `STALL_LOGGER`, `stall_ms` from `.stall_text`.
- Module docstring: "the last snapshot, settings-derived modes, the About text, a stall summary
  and the log tail as one fenced JSON block from redacted, size-capped data". Keep the paragraph
  on why core must not import this module.
- `build_diagnostics` docstring `Returns:` → the header line, then the cleaned data as one fenced
  `json` block.
- `docs/hub/data-model.md`: "renders … as one JSON block" (no Markdown); rows carry structured
  attention / why / selection / hold fields without empty values or repeated cells; a `stalls`
  summary (count and max ms of `UI stalled` records in the tail).

## DATA

```json
{"key": "owner/repo#3", "kind": "issue", "assignment": "none", "attention": "YELLOW",
 "selected_by": ["active"], "cells": {"title": "Issue 3"}}
"stalls": {"count": 2, "max_ms": 1234}
```

## TESTS first — `tests/hub/core/test_diagnostics.py`

- `_json_block`: parse the body between `` ```json\n `` and the last `` \n``` ``.
- `SECTIONS` gains `"stalls"` before `"log_tail"`.
- `test_build_section_order_and_json` → the text starts with
  `"# mcp-coder hub diagnostics\n\n```json\n"`, has no `"\n## "` line, keys equal `SECTIONS`.
  Drop the Markdown about-text assertion; `data["about"]` stays.
- `test_build_lists_yellow_rows_first`: `entry["attention"] == "YELLOW"` instead of `details`;
  `entry["cells"]["title"] == "Issue 1"` stays.
- New `test_row_entry_fields`: a row with attention reasons, why, two selectors, a hold reason, a
  `PR_CELL` with a flag and a `WORK_ORDER` cell → the structured fields hold those values,
  `"details"` absent, `pr.flags` present, `cells` has none of `status` / `repo` / `issue` /
  `work_order`.
- New `test_row_entry_omits_empty_values`: `make_row()` entry has no `why`, `hold_reasons`,
  `attention_reasons`, `stale`, `pr`, `status`, `category`, `work_order`; no cell with `""`;
  `kind` and `assignment` present.
- New `test_build_stall_summary`: log tail with two `STALL_LOGGER` lines `"UI stalled 700 ms\n…"`
  and `"UI stalled 1234 ms\n…"` plus one other logger's line → `{"count": 2, "max_ms": 1234}`;
  empty tail → `{"count": 0, "max_ms": None}`; `log_tail=None` → `NO_LOG_TEXT`.
- `test_build_caps_rows`: `"…and 9500 more rows"` still found (now only once, in the JSON).
- `tests/hub/ui/test_window_chrome.py` needs no change (header and `log buffer unavailable`
  are still in the text).
