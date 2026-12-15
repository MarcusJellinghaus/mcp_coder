# Step 2 — Scanner: multi-line `ERROR:` / `CRITICAL:` messages (decision 10)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 2** as described in
`pr_info/steps/step_2.md`. Step 1 (traceback block mode in `scan_log`) is done.
Write the tests first, then the code. Only touch the files listed under WHERE.
One commit for this step.

## WHERE

- `src/mcp_coder/jenkins_operations/console_log.py`
- `tests/jenkins_operations/test_console_log.py`

## WHAT

New module-level names in `console_log.py`:

```python
MAX_CONTINUATION_LINES = 5
ERROR_START = re.compile(rf"^{_TS}(ERROR|CRITICAL):")
_STOP = re.compile(r"^[A-Za-z]:\\[^>]*>|^\[Pipeline\]")   # on the bare line
_STEP_LINE = re.compile(r"\bstep \d+/\d+\b", re.IGNORECASE)

def _ends_continuation(text: str, bare: str) -> bool:
    """Return whether a line is on the stop list: blank, cmd prompt echo,
    [Pipeline] line, section marker, step line."""
```

`scan_log` signature unchanged.

## HOW

- **Trigger:** any line whose final kind is `error` and that matches `ERROR_START`
  arms the counter (`MAX_CONTINUATION_LINES`). This includes a traceback block's
  exception line that reads `ERROR: …` (reported once, then arms). ` - ERROR - `
  lines do not trigger. `[TS] [TS] ERROR: …` (Text Finder echo) does not match
  `ERROR_START` and does not trigger.
- **Any line with a kind** (`LOG_PATTERNS` or exception line) ends a running
  continuation and keeps its own kind; it re-arms only if it matches `ERROR_START`.
  A `Traceback …` header therefore ends the run and starts block mode.
- **A line without a kind, while armed:** a stop-list line ends the run (not
  reported); otherwise it is an `error` match and the counter drops by one.
- Stop list (`_ends_continuation`): `not bare.strip()`, `_STOP.match(bare)`,
  `SECTION_START.match(text) or SECTION_END.match(text)`, `_STEP_LINE.search(bare)`.
- `IGNORED` lines stay skipped first: they neither continue nor end a run.
- Keep `scan_log` under the project's complexity limit: extract helpers
  (`_ends_continuation`, and a small helper for the traceback check if needed).

## ALGORITHM

```
kind = exception-line kind (step 1) or LOG_PATTERNS kind
if kind:                     # own kind wins, run ends; ERROR:/CRITICAL: re-arms
    remaining = MAX_CONTINUATION_LINES if kind == "error" and ERROR_START.match(text) else 0
elif remaining:
    if _ends_continuation(text, bare): remaining = 0
    else: kind = "error"; remaining -= 1
if kind: append LogMatch(kind, line_number, text)
```

## DATA

Each continuation line is its own `LogMatch("error", line_number, text)`.

## Tests (write first, in `test_console_log.py`)

- `ERROR: Unexpected exception in workflow:   File "C:\\x\\config.toml", line 26`,
  then two plain lines, then `TOML parse error: Cannot overwrite a value` → all four
  are `error`; parametrized over `TIMESTAMPS`.
- Stops at a cmd prompt echo (`C:\\env>echo x`), at a blank line, at a step line
  (`Implement step 2/15: title`) — one case each; the lines after the stop are not
  reported.
- Cap: `ERROR: x` followed by 7 plain lines → exactly 5 continuation matches.
- A `WARNING: y` line inside a run ends it and keeps kind `warning`.
- `ERROR:` line inside a run re-arms (lines after it are continuations).
- Traceback block whose first non-indented line is `ERROR: boom` → that line once as
  `error`, the next plain line as a continuation.
- `[10:00:00] [10:00:00] ERROR: x` followed by `reason` → `scan_log(...) == []`.
- ` - ERROR - ` line followed by a plain line → the plain line is not reported.

Existing expectations in `test_console_log.py`, `tests/jenkins_tools/test_watch_labels.py`
and `tests/jenkins_tools/test_watch.py` must stay unchanged. If one of them would have
to change, write one line to `pr_info/.blocked.txt` and stop.
