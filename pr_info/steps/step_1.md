# Step 1 — Follower `tools/jenkins_watch_follow.py` with wrappers and tests

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement only this
> step, test first: write `tests/tools/test_jenkins_watch_follow.py`, then
> `tools/jenkins_watch_follow.py`, then replace the two placeholder wrappers. Run pylint, pytest
> (fast unit tests) and mypy as described in `.claude/CLAUDE.md`; all must pass. Run
> `run_format_code`, then make one commit.

## WHERE

- `tools/jenkins_watch_follow.py` (new)
- `tools/jenkins_watch_follow.sh`, `tools/jenkins_watch_follow.bat`: replace the placeholders
- `tests/tools/test_jenkins_watch_follow.py` (new)

## WHAT

```python
EVENT = re.compile(r"^(?:\[\d\d:\d\d:\d\d\] |  label: )")
RESULT = re.compile(r"^\[\d\d:\d\d:\d\d\] RESULT: ")
POLL_SECONDS = 1.0

def save_cursor(cursor_file: Path, cursor: int) -> None: ...
def main(argv: list[str] | None = None,
         sleep: Callable[[float], None] = time.sleep) -> int: ...
```

- Module docstring:
  - purpose: print the event lines a `jenkins_watch.py --output` file gains, for the Monitor tool;
  - which lines are events;
  - the cursor file `<file>.cursor`;
  - exit codes 0 / 1 / 2;
  - stdlib only;
  - `Usage: python tools/jenkins_watch_follow.py FILE`.
- `argparse` with one positional `file` (type `Path`).
- `__main__` block, as in `tools/jenkins_watch.py`:
  ```python
  sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
  sys.exit(main())
  ```

## HOW

- Imports: stdlib only (`argparse`, `os`, `re`, `sys`, `time`, `collections.abc.Callable`,
  `pathlib.Path`). No `mcp_coder` import.
- Wrappers: copy `tools/jenkins_watch.sh` / `.bat`. Change the comment to "Print the event lines
  of a jenkins_watch --output file (for the Monitor tool). Usage: tools/jenkins_watch_follow.sh
  FILE" and the script name to `jenkins_watch_follow.py`.
- Tests import the module like `tests/tools/test_jenkins_watch.py` does
  (`importlib.import_module("jenkins_watch_follow")`; `tests/tools/conftest.py` already puts
  `tools/` on `sys.path`).

## ALGORITHM

```
cursor_file = file + ".cursor"; cursor = int(cursor_file text) if it exists else 0
loop:
    try: open file "rb", seek(cursor), data = read()          # closed again at once
    except FileNotFoundError: if cursor > 0: print reason to stderr, return 1; data = b""
    for raw in data[: data.rfind(b"\n") + 1].split(b"\n")[:-1]:
        line = raw.decode("utf-8", "replace").rstrip("\r"); cursor += len(raw) + 1
        if EVENT.match(line): try print(line, flush=True) except OSError: return 1   # cursor not saved
        save_cursor(cursor_file, cursor); if RESULT.match(line): return 0
    sleep(POLL_SECONDS)
```

`save_cursor`: write `str(cursor)` to `<cursor_file>.tmp`, then `os.replace(tmp, cursor_file)`.

## DATA

- Cursor file: decimal byte offset of the first unread byte, ASCII.
- Return codes: `0` after `RESULT:`, `1` when the file is gone while cursor > 0 or a stdout
  `OSError` happened. Argparse errors exit 2 (`SystemExit`).

## Tests (`tests/tools/test_jenkins_watch_follow.py`)

The injected `sleep` drives each test: it appends to the file, deletes it, or raises a local
`Stop` exception to end a run that would otherwise poll forever.

1. **Filter** (one file, one run): the file holds a timestamped line, `  label: a → b`, a scan
   line `      12: ERROR x`, `  log download failed: x`, a line with invalid UTF-8 bytes
   (`[10:00:01] bad \xff`), all CRLF-terminated, then `[10:00:02] RESULT: idle\r\n`. Asserts:
   - `main([str(file)]) == 0`;
   - captured stdout is exactly the timestamped, label, invalid-UTF-8 (with `\ufffd`) and RESULT
     lines;
   - no `\r` is printed.
2. **Cursor across runs:**
   - Run 1: two event lines plus a half line without `\n`; `sleep` raises `Stop`. Stdout holds
     the two lines.
   - Then complete the half line, append a RESULT line, and start run 2. It prints only the
     completed line and RESULT and returns 0: nothing skipped, nothing repeated.
3. **Exits only after `RESULT:`:** the file is missing at the start.
   - `sleep` call 1: nothing changes.
   - `sleep` call 2: create the file with one event line.
   - `sleep` call 3: append the RESULT line.

   Asserts: `main` returns 0 and `sleep` was called exactly 3 times.
4. **File gone after reading:** the file holds one event line. The first `sleep` deletes the file;
   `main` returns 1.
5. **Stdout error:** monkeypatch `sys.stdout` with an object whose `write` raises `OSError`;
   `main` returns 1 and no cursor file exists.

## Commit

`feat(tools): jenkins_watch_follow prints a watcher output file's event lines`
