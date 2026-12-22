# Step 2 — `rendered` tool footer from `format_tool_compressed` (fixes bug 1)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> Bug fix: in `rendered` format a failed tool prints `└ done`. Write the failing test
> first, then make `RenderedPrinter` print the result body and footer with
> `format_tool_compressed`. One commit.

## WHERE

- `src/mcp_coder/llm/formatting/formatters.py` — the `ToolResult` branch of `RenderedPrinter`
- `tests/llm/formatting/test_formatters.py`

## WHAT

No new functions. `RenderedPrinter` imports `format_tool_compressed` from
`.stream_renderer`.

## HOW

Replace the hand-written body and footer in the `ToolResult` branch with:

```python
for line in format_tool_compressed(
    name=action.name,
    args={},
    output_lines=tuple(action.output_lines),
    total_lines=action.total_lines,
    truncated=action.truncated,
    duration_ms=action.duration_ms,
    is_error=action.is_error,
):
    print(line, file=self.file)
print(file=self.file)  # the blank line after the footer stays
```

`format_tool_compressed` already prefixes body lines with `│  `, so body lines don't
change.

## ALGORITHM

None beyond the call above.

## DATA

Footer is `└ done (N line[s][, truncated][, Nms])` on success and `└ error` on failure.

## TESTS

- `tests/llm/formatting/test_formatters.py`:
  - **Failing first:** `{"type": "tool_result", "output": "boom", "is_error": True}` in
    `rendered` → output contains `└ error` and not `└ done`. Run it before the fix: it
    must fail. If it passes before the fix, write one line to `pr_info/.blocked.txt` and
    stop.
  - New: one printer gets `tool_use_start` and then a `tool_result` with the same
    `name` → footer matches `└ done \(1 line, \d+ms\)`.
  - Change the old-footer expectation in `test_result_variations`: `long_result_truncated`
    expects `└ done (20 lines, truncated)`. The other two parameters keep their `└ done`
    substring check. `test_blank_line_after_footer` stays unchanged.
- Slow or integration tests: none.

## Done when

A failed tool prints `└ error` in `rendered` format, and the blank line after the footer
is still printed.
