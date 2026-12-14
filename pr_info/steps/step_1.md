# Step 1 — Condensed stall records (Qt-free formatter, wired into the stall logger)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) of
issue #1848. Write the tests first, then the code. Keep it minimal (KISS). One commit:
tests + implementation + docs, all checks passing.

## WHERE

- Create `src/mcp_coder/hub/core/stall_text.py`
- Create `tests/hub/core/test_stall_text.py` (unit tests, no Qt)
- Modify `tests/hub/builders.py` (add `wait_for_top_frame`, shared thread-poll helper)
- Modify `src/mcp_coder/hub/ui/stall.py`
- Modify `src/mcp_coder/hub/ui/app.py` (one line in `run_hub`)
- Modify `tests/hub/ui/test_stall.py` (`hub_ui_integration`)
- Modify `docs/hub/architecture.md` (U7 row)

## WHAT — `hub/core/stall_text.py`

```python
STALL_LOGGER = "mcp_coder.hub.ui.stall"      # moved from hub/ui/stall.py, value unchanged
STALL_MESSAGE = "UI stalled %.0f ms\n%s"      # logger.log(level, STALL_MESSAGE, ms, stacks)
MAX_STALL_TEXT = 1800                          # cap of the stacks text; record + log prefix < MAX_TEXT
UI_NAME = "UI"
UI_AT_LOOP = "UI at app.exec() (Qt/C++ or GIL wait)"

def is_idle(frame: FrameType) -> bool: ...
def format_frames(frame: FrameType, stop_code: CodeType | None = None) -> list[str]: ...
def format_stacks(threads: Sequence[tuple[str, FrameType]], loop_code: CodeType | None = None) -> str: ...
def stall_ms(message: str) -> int | None: ...
```

- `_IDLE_CODES = frozenset({threading.Condition.wait.__code__, DaemonWorkers._loop.__code__})`
  (`# pylint: disable=protected-access` on the `_loop` access; import `DaemonWorkers` from `.workers`).
- `is_idle`: `frame.f_code in _IDLE_CODES`.
- `format_frames`: walks `f_back` from the innermost frame, stops **before** the first frame whose
  `f_code is stop_code`; returns one line per frame, innermost first:
  `f"{'/'.join(PurePath(code.co_filename).parts[-2:])}:{frame.f_lineno} {code.co_name}: {linecache.getline(code.co_filename, frame.f_lineno).strip()}"`
  (drop the `: <source>` part when the source line is empty).
- `stall_ms`: `re.match(r"UI stalled (\d+) ms", message)` → `int` or `None`.
- Module docstring: why it exists (shared by `hub/ui/stall.py` and `hub/core/diagnostics.py`,
  Qt-free), the innermost-first order and why (a plain cut only drops outer frames).
  Must not import `diagnostics`.

## ALGORITHM — `format_stacks`

```
blocks = []
for name, frame in threads:
    if name != UI_NAME and is_idle(frame): blocks.append(f"--- {name} --- idle"); continue
    lines = format_frames(frame, loop_code if name == UI_NAME else None)
    blocks.append(UI_AT_LOOP if name == UI_NAME and not lines
                  else f"--- {name} --- (innermost first)\n" + "\n".join(lines))
text = "\n".join(blocks)
return text if len(text) <= MAX_STALL_TEXT else text[:MAX_STALL_TEXT] + "…"
```

(`lines` is empty only when the innermost frame is the `loop_code` frame.)

## HOW — integration

- `hub/ui/stall.py`:
  - import `STALL_LOGGER`, `STALL_MESSAGE`, `UI_NAME`, `format_stacks` from `..core.stall_text`;
    remove the local `STALL_LOGGER` definition and drop `STALL_LOGGER` from `__all__`
    (no re-export); remove the `traceback` import.
  - `sample_stacks(ui_ident: int, loop_code: CodeType | None = None) -> str`: collect
    `(UI_NAME, frame)` plus `(thread.name, frame)` for every `hub-*` thread (same selection as
    today), return `format_stacks(pairs, loop_code)`.
  - `StallWatch.__init__(..., ui_ident: int | None = None, loop_code: CodeType | None = None)`:
    store it; `check()` calls `sample_stacks(self._ui_ident, self._loop_code)` and logs
    `logger.log(level, STALL_MESSAGE, duration * 1000, self._stacks)`.
  - update the module docstring (condensed record).
- `hub/ui/app.py` `run_hub`: `StallWatch(engine.log_handlers, loop_code=run_hub.__code__)`.
- `docs/hub/architecture.md` U7: the record lists the UI-thread frames inside `app.exec()`
  (or `UI at app.exec() …`), non-idle `hub-*` stacks in full, idle ones as one line; one line
  per frame, innermost first, capped below `MAX_TEXT`; formatter in `hub/core/stall_text.py`.

## DATA — example record

```
UI stalled 1234 ms
--- UI --- (innermost first)
ui/tree_model.py:503 index: if not self.hasIndex(row, column, parent):
ui/delegate.py:170 sizeHint: ...
--- hub-publish-0 --- (innermost first)
core/publish.py:88 build_snapshot: ...
core/engine_publish.py:123 _publish: ...
--- hub-settings --- idle
--- hub-source-0 --- idle
```

## TESTS first — `tests/hub/core/test_stall_text.py` (unit, no markers)

Helper `wait_for_top_frame(thread: threading.Thread, code: CodeType, timeout: float = 2.0) -> None`
in `tests/hub/builders.py` (shared with `tests/hub/ui/test_stall.py`): poll
`sys._current_frames()[thread.ident].f_code is code` until true; on timeout fail the test
(`pytest.fail`). Tests start daemon threads, call it with the expected top-frame code, and
release the threads in a fixture teardown.

- `Event.wait`, `queue.Queue().get()` and a `DaemonWorkers("hub-w", 1)` worker → `is_idle` true;
  `format_stacks` prints `--- hub-x --- idle` for each. A thread blocked directly in
  `threading.Lock().acquire()` from its target function → not idle, its block lists the target
  function. If the `Event.wait` / `Queue.get` thread never shows `Condition.wait` as its top
  frame, write one line to `pr_info/.blocked.txt` and stop.
- Cut at `loop_code`: inside a helper called from the test, call
  `format_stacks([(UI_NAME, sys._getframe())], loop_code=<test function>.__code__)` while the
  frame is live → the block lists the helper, not the test function nor pytest frames.
- Nothing below: `format_stacks([(UI_NAME, sys._getframe())], loop_code=sys._getframe().f_code)`
  → exactly `UI_AT_LOOP`.
- `loop_code=None` → full stack (contains the test function's name).
- Innermost first: first frame line of a block names the innermost function.
- Cap: format inside a 300-deep recursion → `len(text) <= MAX_STALL_TEXT + 1`, the text ends with
  `"…"` and its first frame line names the recursive function (innermost kept).
- `MAX_STALL_TEXT + 200 <= diagnostics.MAX_TEXT` (room for the message head and log prefix).
- `stall_ms("UI stalled 700 ms\n…") == 700`; `stall_ms("other") is None`.

`tests/hub/ui/test_stall.py`: `test_sample_stacks_covers_ui_and_hub_threads` — the named thread
waits in `Event.wait`. `thread.start()` returns before it reaches `Condition.wait`, so the
`named_thread` fixture calls `wait_for_top_frame(thread, threading.Condition.wait.__code__)`
for the `hub-test-0` thread before it yields (no race with `sample_stacks`). Then assert
`f"--- {named_thread} --- idle"` in the text; keep the
`stall-watch` exclusion and the `"--- UI ---"` assertion (without `loop_code` the UI block is the
full stack, header `--- UI --- (innermost first)`). Other tests unchanged.
