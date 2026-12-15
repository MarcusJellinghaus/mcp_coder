# Step 1 — Scanner: a traceback's exception line (decision 9)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 1** as described in
`pr_info/steps/step_1.md`. Write the tests first, then the code. Only touch the files
listed under WHERE. One commit for this step.

## WHERE

- `src/mcp_coder/jenkins_operations/console_log.py`
- `tests/jenkins_operations/test_console_log.py`

## WHAT

New module-level names in `console_log.py`:

```python
TRACEBACK_HEADER = "Traceback (most recent call last):"
_TS_PREFIX = re.compile(rf"^{_TS}")
_EXCEPTION_LINE = re.compile(r"^[A-Za-z_][\w.]*(?::.*)?$")

def strip_timestamp(text: str) -> str:
    """Return the line without one leading Timestamper prefix."""
```

`scan_log(log, first=1, last=None) -> list[LogMatch]` — signature unchanged.

## HOW

- Block mode starts only when `strip_timestamp(text) == TRACEBACK_HEADER`
  (whole line). The header itself keeps being an `error` match through
  `LOG_PATTERNS`, as today.
- While in block mode, an indented line (first char whitespace, after stripping one
  timestamp prefix) continues the block and is still classified by `LOG_PATTERNS`.
- The first non-indented line ends the block. If it matches `_EXCEPTION_LINE`, it is
  an `error` match and `LOG_PATTERNS` is not consulted for it. Otherwise it is
  classified normally (this keeps the existing test where `Traceback` is followed by
  `… - ERROR - …` unchanged).
- Chained tracebacks work without extra code: the next header line starts a new block.
- Exception groups (`  + Exception Group Traceback …`) are indented, so they never
  start block mode: header only, as today.
- `IGNORED` lines stay skipped first, before any of this.
- Still one loop over the lines (decision 5).

## ALGORITHM

```
in_block = False
for each line in range (skip IGNORED):
    bare = strip_timestamp(text); kind = None
    if in_block and not bare[:1].isspace():
        in_block = False
        if _EXCEPTION_LINE.match(bare): kind = "error"
    kind = kind or first LOG_PATTERNS kind of text
    if kind: append LogMatch(kind, line_number, text)
    if bare == TRACEBACK_HEADER: in_block = True
```

## DATA

`LogMatch(kind, line_number, text)` unchanged; `text` is the original line
(timestamp kept).

## Tests (write first, in `test_console_log.py`)

- Header, two indented frame lines, `ValueError: no plan file found` →
  `[("error", 1), ("error", 4)]`; parametrized over the existing `TIMESTAMPS`
  (prefix on every line).
- Chained traceback (block, blank, `During handling of the above exception, another
  exception occurred:`, blank, second block) → both exception lines are `error`
  matches, plus both headers.
- A non-exception-shaped line after the frames (e.g. `some text here`) → only the
  header is reported.
- An exception line that would match another kind (e.g.
  `RuntimeError: Workflow failed`, a `decision` pattern) → reported as `error`.
- `  + Exception Group Traceback (most recent call last):` followed by
  `  | ValueError: x` → only the header line.
- `strip_timestamp` for each `TIMESTAMPS` prefix returns the bare line.

Existing expectations in `test_console_log.py`, `tests/jenkins_tools/test_watch_labels.py`
and `tests/jenkins_tools/test_watch.py` must stay unchanged. If one of them would have
to change, write one line to `pr_info/.blocked.txt` and stop.
