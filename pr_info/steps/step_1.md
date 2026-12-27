# Step 1: result size and format for interactive events (#2026)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
test-first: write the tests below, see them fail, then implement until they pass.
Change only the files listed under WHERE. Keep `result_text`, `user_reply` and
`classify_outcome` behaviour unchanged. One commit for the whole step.

## WHERE

- `tools/mlflow/_source_transcripts.py`
- `tools/mlflow/_permission_common.py`
- `tools/mlflow/README.md`
- `tests/tools/mlflow/test_extract_permission_events.py`

## WHAT

In `_source_transcripts.py`:

```python
def result_size(content: Any) -> tuple[int, str]:
    """Characters and format of a raw tool_result content field."""

def _pct(values: list[int], q: float) -> int:
    """q-quantile: sorted value at int(q * n), capped at the last one (as pct in
    tools/workflow_timing/analyze_llm_timing.py)."""

def _print_result_sizes(events: list[dict[str, Any]]) -> None:
    """Per-tool result-size table (top 15 by total) and a per-format count line."""
```

In `_permission_common.py`: add `"result_chars"`, `"result_format"` to
`CSV_COLUMNS`, directly after `"result_is_error"`.

## HOW

- `index_transcript`: for each `tool_result` block, compute
  `chars, fmt = result_size(b.get("content"))` and store `"chars": chars,
  "format": fmt` in the result entry. Existing keys unchanged.
- `extract_session_events`: add to the event, after `"result_is_error"`:
  `"result_chars": result["chars"] if result else None`,
  `"result_format": result["format"] if result else None`.
- `print_summary_interactive`: call `_print_result_sizes(events)` as the last
  section (after the "Executed but NOT allow-listed" list). The early return for
  no events stays.
- No change to `_source_mlflow.py` or `write_outputs`; headless rows get empty
  cells through `restval=""`.
- README, section "Analysing interactive sessions", field list: add
  - `result_chars` — length of the result text; for a list, the summed length of
    its `text` blocks. Other blocks (e.g. `image`, `tool_reference`) count as 0,
    so the summary's size table understates tools that return images. 0 for
    `empty` / `other`; `None` when no result arrived.
  - `result_format` — `string`, `list:<sorted block types>` (e.g. `list:image,text`;
    `unknown` for a block without a type), `empty` (no / `null` content or empty
    list), `other`; `None` when no result arrived.

  Add one sentence that the summary shows a per-tool result-size table.

## ALGORITHM

```
result_size(content):
    if content is None or content == []: return 0, "empty"
    if isinstance(content, str):         return len(content), "string"
    if isinstance(content, list):
        types = {b["type"] if dict with str "type" else "unknown" for b in content}
        chars = sum(len(b["text"]) for dict blocks with type "text" and str "text")
        return chars, "list:" + ",".join(sorted(types))
    return 0, "other"

_print_result_sizes(events):
    sized = [e for e in events if e["result_chars"] is not None]   # not truthiness
    print heading "Result size by tool (chars, top 15 by total):"
    if not sized: print "  (none)"; return
    group result_chars by tool_name; sort groups by (-sum, tool_name); take 15
    per row: tool, calls, total, _pct(v, 0.5), _pct(v, 0.9), max
    formats = [e["result_format"] for e in sized]   # only calls with a result
    print "  Formats: " + ", ".join(f"{c} {fmt}" for fmt, c in Counter(formats).most_common())
```

`_pct(values, q)`: `ordered = sorted(values); return ordered[min(len(ordered) - 1, int(q * len(ordered)))]`
(only called with non-empty lists).

## DATA

- `result_size` → `(int, str)`, e.g. `(5, "string")`, `(11, "list:image,text")`, `(0, "empty")`.
- Result-map entry: `{"is_error", "text", "interrupted", "chars": int, "format": str}`.
- Event: `result_chars: int | None`, `result_format: str | None`.
- Table row format, e.g. `f"  {tool:<45} {calls:6d} {total:10d} {median:8d} {p90:8d} {mx:8d}"`
  with a header line naming the columns: tool, calls, total, median, p90, max.

## TESTS

File: `tests/tools/mlflow/test_extract_permission_events.py` (use the existing
`extract` namespace).

- `test_result_size` — parametrized over:
  - `"hello"` → `(5, "string")`
  - `[{"type": "text", "text": "ab"}, {"type": "text", "text": "cde"}]` → `(5, "list:text")`
  - `[{"type": "text", "text": "ab"}, {"type": "image", "source": {...}}]` → `(2, "list:image,text")`
  - `[{"type": "tool_reference", ...}, {"type": "text", "text": "x"}, {"type": "image"}]` → `(1, "list:image,text,tool_reference")`
  - `[{"text": "x"}]` → `(0, "list:unknown")`
  - `[]` → `(0, "empty")`; `None` → `(0, "empty")`
  - `42` → `(0, "other")`
- `test_index_transcript`: also assert `results["call-1"]["chars"]` and `["format"] == "string"`.
- `test_index_transcript_missing_content`: a `tool_result` without a `content` key → `(0, "empty")` in the result map.
- `test_extract_session_events_end_to_end`: assert `result_chars == len("https://github.com/x/y/issues/1")` and `result_format == "string"`.
- `test_extract_session_events_no_result`: a transcript with a `tool_use` and no result → `result_chars is None` and `result_format is None`.
- `test_summary_result_size_table` (`capsys`): call `print_summary_interactive` on
  hand-built events (keys used by the summary: `session_id`, `outcome`,
  `tool_name`, `bash_verb`, `was_allowlisted`, `result_chars`, `result_format`).
  One tool (e.g. `Read`) has result sizes `[0, 10, 20, 30]`, one of them a
  `denied_by_user` call; it also has a call with `result_chars=None`. Two other
  tools share the same total (a tie), smaller than `Read`'s. Assert: rows ordered
  by total descending, the tied tools in `tool_name` order; for `Read` calls 4,
  total 60, median 20, p90 30, max 30 (median 20 follows the capped
  `sorted[int(q * n)]` rule, not interpolation or the lower median); the
  `denied_by_user` call and the 0-character call counted in `Read`'s calls and
  total, the `None` call not counted; and the `Formats:` line counts. The
  `None` call (`result_chars=None`, `result_format=None`) is not counted in the
  `Formats:` line, and that line has no `None` entry.
- `test_summary_result_size_top_15` (`capsys`): events for 16 distinct tools with
  distinct totals (e.g. tool `T00`…`T15` with one call of `i * 10 + 1` characters).
  Assert that the 15 tools with the largest totals appear in the table and the
  tool with the smallest total does not.
- `test_write_outputs_result_columns` (`tmp_path`): assert `"result_chars"` and
  `"result_format"` are in `CSV_COLUMNS`. Call `write_outputs` with an interactive
  event carrying `result_chars=5`, `result_format="string"` and a headless-style
  event without both keys; read `permission_events.csv` with `csv.DictReader` and
  assert `"5"` / `"string"` in the first row and empty cells in both columns of
  the second row.
- `test_summary_result_size_none` (`capsys`): events whose `result_chars` are all
  `None` → the heading is followed by `(none)`.

Slow / integration tests: none.
