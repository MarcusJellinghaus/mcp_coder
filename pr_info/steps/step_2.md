# Step 2 — Watcher option `--output FILE`

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). First check the
> precondition below. Then implement only this step, test first: add the `--output` tests to
> `tests/tools/test_jenkins_watch.py`, then add `tools/jenkins_watch_output.py`, change
> `tools/jenkins_watch.py` and the usage
> comments of `tools/jenkins_watch.sh` / `.bat`. Run pylint, pytest (fast unit tests) and mypy as
> described in `.claude/CLAUDE.md`; all must pass. Run `run_format_code`, then make one commit.

## Precondition

`tools/jenkins_watch_labels.py` exists and `tools/jenkins_watch.py` calls `github_setup(` (#1513
merged and this branch rebased onto it). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/jenkins_watch.py`: thin wiring only (argument, validation, the `try/finally` around
  `run()`, `say(note)`, docstring). It must stay under 600 lines (#1513's goal for
  claude-mode-gate's copy); after #1513 it is about 594 lines.
- `tools/jenkins_watch_output.py` (new, small sibling module): `Tee` and `open_output()`, the code
  that opens the `--output` file. Imported like #1513's `jenkins_watch_labels` import
  (`# type: ignore[import-not-found]  # pylint: disable=import-error`; assign `Any` results to an
  annotated local).
- `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat`: usage comment only
- `tests/tools/test_jenkins_watch.py`. If the file would exceed 750 lines, put the new tests in
  `tests/tools/test_jenkins_watch_output.py` instead, with the same import header.

## WHAT

```python
# tools/jenkins_watch_output.py
class Tee:
    """Write to stdout and to a copy file; used by --output."""
    def __init__(self, stream: TextIO, copy: TextIO) -> None: ...
    def write(self, text: str) -> int: ...      # copy.write(text); return stream.write(text)
    def flush(self) -> None: ...                # stream.flush(); copy.flush()

def open_output(path: Path) -> TextIO:
    """Create the folder if missing, then create the file exclusively (UTF-8).
    Raises FileExistsError if it exists."""

# tools/jenkins_watch.py
def run(args: argparse.Namespace, parser: argparse.ArgumentParser,
        job: str | None, pattern: re.Pattern[str] | None) -> int:
    """The modes after validation: the code from `client = make_client()` to the end of main(),
    moved; its one edit is print(note) -> say(note)."""

def main(argv: list[str] | None = None) -> int: ...   # parse, validate, open --output, call run()
```

- New argument: `parser.add_argument("--output", type=Path, help="also write stdout to this new
  file, for tools/jenkins_watch_follow.py (watch mode only)")`.
- In `run()`: #1513's `print(note, flush=True)` becomes `say(note)`, so the note carries the
  timestamp and reaches the chat.
- Module docstring:
  - `Usage:` gains `[--output FILE]` on the watch-mode line;
  - one sentence: `--output` copies all stdout to a new file (exclusive; an existing file exits
    2), which `tools/jenkins_watch_follow.py` follows.
- `.sh` / `.bat` usage comments: add `[--output FILE]` after `[--log-dir DIR]`.

## HOW

- `jenkins_watch_output.py` is stdlib only. In `jenkins_watch.py`: `from typing import TextIO,
  cast`; install the tee with `sys.stdout = cast(TextIO, Tee(stdout, copy))` (mypy `--strict`
  runs on `tools/`).
- Check all other `say()` callers from #1513 still go through `say()` (`next:`, `PR created`,
  GitHub warning, all-builds `label …` lines). Any other new plain `print()` of an event line in
  `jenkins_watch.py` → `say()`. `inspect_log()`'s indented lines stay plain `print()`.

## ALGORITHM (end of `main()`)

```
if args.output and (args.list or args.inspect is not None): parser.error("--output: watch mode only, not with --list or --inspect")
copy = None
if args.output: try: copy = open_output(args.output) except FileExistsError: parser.error(f"--output: {args.output} exists")
stdout = sys.stdout; if copy: sys.stdout = cast(TextIO, Tee(stdout, copy))
try: return run(args, parser, job, pattern)
finally: sys.stdout = stdout; if copy: copy.close()
```

The validation sits with the existing `parser.error` checks. Opening the file comes after them
and before `run()`, i.e. before `make_client()` and the start note.

## DATA

- `Tee.write` returns the stream's character count. The copy file is UTF-8 text with platform line
  endings (CRLF on Windows; the follower strips `\r`).
- Exit codes are unchanged, plus 2 for an existing `--output` file or a wrong mode combination.

## Tests

1. **Copies stdout:**
   - Setup: monkeypatch `make_client` (`MagicMock`) and `github_setup` (`lambda *_: (None, "note:
     logs only")`). `watch` is replaced by a fake that calls `jenkins_watch.say("running #1")`,
     `print("  label: a → b")`, `print("      12: scan")`, `jenkins_watch.say("RESULT: idle")`
     and returns `"idle"`.
   - Run `main(["--job", "A/Executor", "--output", str(tmp_path / "run" / "watch_1.out")])` (the
     `run` folder doesn't exist yet). Assert:
     - it returns 0;
     - the file's lines equal the captured stdout lines;
     - the first line matches `^\[\d\d:\d\d:\d\d\] note: logs only$`;
     - the last line ends with `RESULT: idle`;
     - `sys.stdout` is the same object as before the call.
2. **Existing file:** an existing `watch_1.out` with `"old"` → `SystemExit` with code 2; the file
   still reads `"old"`.
3. **Watch mode only:** parametrized `["--list"]` and `["--inspect", "7"]`, each with `--job
   A/Executor --output <tmp file>` → `SystemExit` with code 2; the file was not created.

## Commit

`feat(tools): jenkins_watch --output copies stdout to a new file`
