# Step 2 — Watcher option `--output FILE`

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). First check the
> precondition below. Then implement only this step, test first: add the `--output` tests to
> `tests/tools/test_jenkins_watch.py`, then add `tools/jenkins_watch_output.py`, change
> `tools/jenkins_watch.py` and the usage
> comments of `tools/jenkins_watch.sh` / `.bat`. Run pylint, pytest (fast unit tests) and mypy as
> described in `.claude/CLAUDE.md`; all must pass. Check the line budget below with
> `check_file_size`. Run `run_format_code`, then make one commit.

## Precondition

`tools/jenkins_watch_labels.py` exists and `tools/jenkins_watch.py` calls `github_setup(` (#1513
merged and this branch rebased onto it). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/jenkins_watch.py`: thin wiring only: one import line, the `--output` argument, one
  `with tee_output(...)` line around the existing tail of `main()`, `say(note)`, and the
  `Usage:` docstring. No `run()` helper, no `try/finally` here.
- `tools/jenkins_watch_output.py` (new, small sibling module, stdlib only): `Tee` and the context
  manager `tee_output()`, which validates the `--output` mode, opens the file, installs the `Tee`
  and restores `sys.stdout` on exit. Its module docstring explains `--output` (copies all stdout
  to a new file, exclusive; an existing file exits 2; followed by
  `tools/jenkins_watch_follow.py`).
- `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat`: usage comment only
- `tests/tools/test_jenkins_watch.py`. If the file would exceed 750 lines, put the new tests in
  `tests/tools/test_jenkins_watch_output.py` instead, with the same import header.

## Line budget (`tools/jenkins_watch.py` under 600 lines)

The 600-line limit is #1513's goal for claude-mode-gate's copy. After #1513 the watcher has 594
lines. This step may add only:

| Addition | Lines |
|---|---|
| `import jenkins_watch_output  # type: ignore[import-not-found]  # pylint: disable=import-error` (a plain `import` can't be wrapped by the formatter; E501 is ignored, pylint `C` is disabled) | 1 |
| `parser.add_argument("--output", type=Path, help="copy stdout to this new file")`, kept to one line | 1 |
| `with jenkins_watch_output.tee_output(args, parser):` | 1 |
| `Usage:` docstring: `[--output FILE]` appended to the existing watch-mode `[--watch-only]` line | 0 |
| Lines the formatter re-wraps after the tail's extra indent (e.g. the `--inspect` branch's `parser.error(...)`) | about 2 |

Total about 599. Check with `check_file_size` (`max_lines` 599). If it is still 600 or more,
move `positive_float()` (a whole function, argparse helper) to `tools/jenkins_watch_output.py`
and call it as `jenkins_watch_output.positive_float` (no new import line).

## WHAT

```python
# tools/jenkins_watch_output.py
class Tee:
    """Write to stdout and to a copy file; used by --output."""
    def __init__(self, stream: TextIO, copy: TextIO) -> None: ...
    def write(self, text: str) -> int: ...      # copy.write(text); return stream.write(text)
    def flush(self) -> None: ...                # stream.flush(); copy.flush()

@contextmanager
def tee_output(args: argparse.Namespace,
               parser: argparse.ArgumentParser) -> Iterator[None]:
    """Copy stdout to args.output while the block runs; no-op without --output.

    Exits 2 via parser.error with --list / --inspect or when the file exists."""

# tools/jenkins_watch.py, main(): after the existing validation and `pattern = ...`
with jenkins_watch_output.tee_output(args, parser):
    client = make_client()          # the existing tail of main(), indented one level
    ...                             # its one edit: print(note, flush=True) -> say(note)
```

- In the tail: #1513's `print(note, flush=True)` becomes `say(note)`, so the note carries the
  timestamp and reaches the chat.
- Module docstring of `jenkins_watch.py`: `Usage:` gains `[--output FILE]` on the watch-mode line
  (no new line).
- `.sh` / `.bat` usage comments: add `[--output FILE]` after `[--log-dir DIR]`.

## HOW

- `jenkins_watch_output.py` imports only stdlib (`argparse`, `sys`, `contextlib.contextmanager`,
  `collections.abc.Iterator`, `pathlib.Path`, `typing.TextIO`, `typing.cast`). It installs the tee
  with `sys.stdout = cast(TextIO, Tee(stdout, copy))` (mypy `--strict` runs on `tools/`).
- `tee_output()` is called through the module (`jenkins_watch_output.tee_output`), so the
  import stays one line.
- Check all other `say()` callers from #1513 still go through `say()` (`next:`, `PR created`,
  GitHub warning, all-builds `label …` lines). Any other new plain `print()` of an event line in
  `jenkins_watch.py` → `say()`. `inspect_log()`'s indented lines (in `jenkins_watch_labels.py`
  after #1513) stay plain `print()`; they still reach the file because `sys.stdout` is replaced.

## ALGORITHM (`tee_output`)

```
if args.output is None: yield; return
if args.list or args.inspect is not None: parser.error("--output: watch mode only, not with --list or --inspect")
args.output.parent.mkdir(parents=True, exist_ok=True)
try: copy = open(args.output, "x", encoding="utf-8") except FileExistsError: parser.error(f"--output: {args.output} exists")
stdout = sys.stdout; sys.stdout = cast(TextIO, Tee(stdout, copy))
try: yield
finally: sys.stdout = stdout; copy.close()
```

The `with` line sits after the existing `parser.error` checks and `pattern = ...`, so the mode
check and the file open run after them and before `make_client()` and the start note.
`sys.stderr` is never replaced.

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
