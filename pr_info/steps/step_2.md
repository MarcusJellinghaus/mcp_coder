# Step 2 — One save per burst, give up without crashing

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 must be done: if `_retry` is missing from `tools/jenkins_watch_follow.py`,
> write one line to `pr_info/.blocked.txt` and stop.
> TDD: add the tests first, then the implementation. Keep the follower
> standard-library only. One commit for this step.

## WHERE

- `tools/jenkins_watch_follow.py` — `main` and the module docstring
- `tests/tools/test_jenkins_watch_follow.py`
- `docs/repository-setup/claude-permissions/tool-inventory.md` — follower row

## WHAT

No new functions. `main(argv, sleep, parent_alive) -> int` keeps its signature;
add `import contextlib`. New locals in `main`: `warned = False` (before the
`while`), `code: int | None = None` (per poll, before the line loop).

## HOW

- `main` calls `save_cursor` by its global name, at exactly one place (tests wrap it
  via `monkeypatch.setattr(jenkins_watch_follow, "save_cursor", ...)`).
- The save sits after the line loop and **before** the idle check and `sleep`
  (existing tests stop inside `sleep` and resume from the saved cursor).
- stderr print guarded by `contextlib.suppress(OSError)`.

## ALGORITHM

```
code = None
for raw in complete lines:
    line = decode(raw)
    if EVENT.match(line):
        try: print(line, flush=True)
        except OSError: code = 1; break        # cursor stays before this line
    cursor += len(raw) + 1
    if RESULT.match(line): code = 0; break
if cursor > start:
    try: save_cursor(cursor_file, cursor)
    except OSError as exc:
        if not warned:
            warned = True
            with contextlib.suppress(OSError):
                print(f"WARNING: could not save {cursor_file}: {exc}", file=sys.stderr)
if code is not None: return code
idle = 0 if cursor > start else idle + 1   # unchanged from here
```

The parent-gone check, the file-gone exit and the idle exit stay as they are and do
not save.

## DATA

Exit codes unchanged (0 `RESULT:`, 1 file gone / stdout error, 2 bad args, 3 parent
gone / idle). The cursor file holds the offset after the last line of the burst
(`RESULT:` included); after a stdout error, the offset before the failing line.

## Module docstring

Replace the paragraph "Progress is kept in ``<FILE>.cursor`` … saved after every
line … repeats at most one line …" with: the offset is saved once per poll that read
new lines (temp file + ``os.replace``, a Windows lock retried briefly). A restarted
follower resumes there, so it repeats at most the last burst and never skips a line.
If saving keeps failing, it warns once on stderr and goes on with the cursor in memory;
a restart then repeats everything since the last successful save. Keep the sentence
about exiting (3) when the Monitor is gone.

## Tool inventory doc

`docs/repository-setup/claude-permissions/tool-inventory.md`, row
`tools/jenkins_watch_follow.sh` (around line 139): change "writes only a
`<file>.cursor` next to the file it follows" to "writes only `<file>.cursor` (via
`<file>.cursor.tmp`) next to the file it follows". Leave the rest of the row
unchanged. If the row no longer contains "writes only a `<file>.cursor`", write one
line to `pr_info/.blocked.txt` and stop. `docs/repository-setup/internal.md` needs no
change (it does not mention the save frequency).

## Tests (write first)

Set `jenkins_watch_follow._RETRY_DELAY` to 0 where `os.replace` is faked.
Extend `_BrokenStdout` with `__init__(self, ok_writes: int = 0)`: `write` counts
calls and raises `OSError` once the count exceeds `ok_writes`; `flush` does nothing.
(`print` calls `write` twice per line — text, then `"\n"` — before `flush`.)
The existing `test_stdout_error_returns_1_without_saving_cursor` uses the default.

1. `test_persistent_save_failure_warns_once_and_keeps_following` — fake
   `os.replace` always raises `PermissionError`; file `b"[10:00:00] one\n"`;
   `sleep = _counting_sleep(calls, {1: _append(file, b"[10:00:01] two\n[10:00:02] RESULT: idle\n")})`
   → `main(...) == 0`; stdout is all three lines; `captured.err.count("\n") == 1`;
   `not _cursor_file(file).exists()`.
2. `test_burst_ending_in_result_saves_once` — wrap `save_cursor` with a counting
   wrapper that delegates; file of three lines, last one `RESULT:` → returns 0;
   1 call; cursor == file size.
3. `test_burst_without_result_saves_once` — same wrapper; file of three lines, no
   `RESULT:`; `sleep=_stop` → `pytest.raises(Stop)`; 1 call; cursor == file size.
4. `test_stdout_error_on_second_event_saves_cursor_before_it` — file
   `b"[10:00:00] one\n[10:00:01] two\n"`; `sys.stdout` = `_BrokenStdout(ok_writes=2)`
   → returns 1; cursor == `len(b"[10:00:00] one\n")`.

All existing tests must still pass unchanged.
