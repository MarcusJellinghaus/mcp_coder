# Step 1 — Printer classes replace `print_stream_event` (output byte-identical)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Replace `print_stream_event` with `make_stream_printer` and four printer classes;
> no wrapper stays behind. First add the two coverage tests and run them against the
> unchanged code; then refactor. Output must stay byte-identical, the old `rendered`
> footer included. One commit.

## WHERE

- `src/mcp_coder/llm/formatting/formatters.py` — the printers and the factory
- `src/mcp_coder/llm/formatting/__init__.py` — exports
- `src/mcp_coder/cli/commands/prompt.py` — `_run_streaming`
- `tests/llm/formatting/test_formatters.py`
- `tests/cli/commands/test_prompt_streaming.py` — module docstring only

## WHAT

```python
class StreamPrinter(Protocol):
    def print(self, event: StreamEvent) -> None: ...

@dataclass
class RenderedPrinter:
    file: IO[str]
    err_file: IO[str]
    renderer: StreamEventRenderer = field(default_factory=StreamEventRenderer)
    def print(self, event: StreamEvent) -> None: ...

@dataclass
class TextPrinter:      # file, err_file; print(event)
@dataclass
class NdjsonPrinter:    # file, err_file (unused); print(event)
@dataclass
class JsonRawPrinter:   # file, err_file (unused); print(event)

_PRINTERS: dict[str, type[...]] = {
    "rendered": RenderedPrinter, "text": TextPrinter,
    "ndjson": NdjsonPrinter, "json-raw": JsonRawPrinter,
}

def make_stream_printer(
    output_format: str,
    file: IO[str] | None = None,
    err_file: IO[str] | None = None,
) -> StreamPrinter:
```

`_normalize_event_to_ndjson` stays as it is. `__all__` = `["StreamPrinter",
"make_stream_printer"]`. In `formatting/__init__.py`, replace `print_stream_event` with
`StreamPrinter` and `make_stream_printer`.

## HOW

- `make_stream_printer` resolves `file or sys.stdout` / `err_file or sys.stderr` and
  returns `_PRINTERS.get(output_format, TextPrinter)(file, err_file)`.
- `prompt._run_streaming`: `printer = make_stream_printer(output_format)` before the
  loop, then `printer.print(event)` in the loop.
- Each printer's `print` holds the body of today's branch for its format, moved
  unchanged. `RenderedPrinter` uses `self.renderer` instead of a new renderer for every
  event. Split its `isinstance` dispatch into a private `_print_action(action)` method
  if needed to stay under 15.
- `RenderedPrinter` on `StreamDone`: call `self.renderer.cleanup_pending()` and discard
  the result (cancelled tools are not printed), then `print(file=self.file)` as today.
- The `ToolResult` branch keeps today's footer text in this step (`└ done` /
  `└ done (N lines, truncated to M)`) and the blank line after it.
- Errors: `rendered` and `text` print to `err_file`; `ndjson` prints its error line to
  `file`; `json-raw` prints nothing for an error event.

## ALGORITHM (RenderedPrinter.print)

```
action = self.renderer.render(event)
if action is None: return
TextChunk  -> print(text, end="", flush)        ToolStart -> format_tool_start lines
ToolResult -> body lines + old footer + blank   ErrorMessage -> err_file
StreamDone -> renderer.cleanup_pending() (discarded); print blank line
```

## DATA

`make_stream_printer` returns a `StreamPrinter`. `print` returns `None`.

## TESTS

- `tests/llm/formatting/test_formatters.py`:
  - **First, against the unchanged code**, add two tests and run them:
    1. `rendered` gets an event the renderer doesn't know (e.g. `{"type": "raw_line",
       "line": "x"}`) → stdout and stderr stay empty.
    2. `text` gets `tool_use_start` with args that are not a dict (e.g. `"oops"`) →
       prints `\n── tool: name() ──\n`.
    If either fails against the unchanged code, write one line to
    `pr_info/.blocked.txt` and stop.
  - Replace every `print_stream_event(...)` call with a local helper
    `_print(event, fmt, file=None, err_file=None)` that calls
    `make_stream_printer(fmt, file, err_file).print(event)`. Assertions stay unchanged.
  - New: one `RenderedPrinter` gets `tool_use_start` and then `done` → nothing about the
    pending tool is printed (only the blank line of `done`).
  - New: an unknown format prints as `text`.
- `tests/cli/commands/test_prompt_streaming.py`: update the module docstring's mention
  of `print_stream_event`; its tests stay unchanged and must pass.
- Slow or integration tests: none.

## Done when

`print_stream_event` and its `noqa: C901` are gone, no other source still references it,
and all tests pass with unchanged assertions.
