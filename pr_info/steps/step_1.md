# Step 1 — `hub/core/log_buffer.py`: ring buffer, level parsing, level rule

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> TDD: first write `tests/hub/core/test_log_buffer.py`, then `src/mcp_coder/hub/core/log_buffer.py`.
> Do not touch any other source file.
> Run the checks listed in the summary, then commit with message
> `feat(hub): add Qt-free log ring buffer and log level rule (#1579)`.

## WHERE

- New: `src/mcp_coder/hub/core/log_buffer.py`. Qt-free; imports only the stdlib. It must not import `log_handlers` (imports go one way only: `log_handlers` → `log_buffer`).
- New: `tests/hub/core/test_log_buffer.py`. No display, no marker.

## WHAT

```python
HUB_FILE_ID = "hub_file"
LOG_BUFFER_ID = "log_buffer"
_LEVELS: dict[str, int] = {"DEBUG": logging.DEBUG, "INFO": logging.INFO,
                           "WARNING": logging.WARNING, "ERROR": logging.ERROR}
LOG_LEVELS: tuple[str, ...] = tuple(_LEVELS)

@dataclass(frozen=True)
class LogLine:
    seq: int              # monotonic, starts at 1
    time: float           # record.created
    level: int            # record.levelno
    logger: str           # record.name
    message: str
    exc_text: str | None

class RingBufferHandler(logging.Handler):
    def __init__(self, capacity: int = 2000) -> None: ...
    def emit(self, record: logging.LogRecord) -> None: ...
    def snapshot_since(self, seq: int) -> list[LogLine]: ...
    def subscribe(self, callback: Callable[[], None]) -> None: ...
    def unsubscribe(self, callback: Callable[[], None]) -> None: ...   # unknown callback: no-op

def parse_log_level(value: object) -> int | None: ...
def set_log_level(handlers: Mapping[str, logging.Handler], level: int) -> None: ...
```

## HOW

- `RingBufferHandler.__init__`:
  - creates `self._lines: deque[LogLine] = deque(maxlen=capacity)`, `self._seq = 0`, `self._subscribers: list[Callable[[], None]] = []` and `self._formatter = logging.Formatter()`.
- All state is guarded by the handler's own `self.lock`. It is an `RLock`, so `emit` can take it again when called from `handle()`.
- Docstrings must state:
  - subscribers are called from `emit` on any thread, under the handler lock;
  - a subscriber must not block or log.

## ALGORITHM

`emit`:
```
try: message = record.getMessage()
except Exception: message = str(record.msg)
exc = self._formatter.formatException(record.exc_info) if record.exc_info and record.exc_info[0] else None
with self.lock:
    self._seq += 1; self._lines.append(LogLine(self._seq, record.created, record.levelno, record.name, message, exc))
    for cb in list(self._subscribers): try: cb()  except Exception: pass   # never log here
```

`snapshot_since(seq)`: `with self.lock: lines = list(self._lines)`, then return `[l for l in lines if l.seq > seq]`.

`parse_log_level(value)`: return `_LEVELS[value]` if `isinstance(value, str)` and `value in _LEVELS`; otherwise `None`.

`set_log_level(handlers, level)`:
```
for hid in (HUB_FILE_ID, LOG_BUFFER_ID):
    if (h := handlers.get(hid)) is not None: h.setLevel(level)
root = logging.getLogger(); ours = list(handlers.values())
others = [h.level for h in root.handlers if h not in ours]
root.setLevel(min([level, *others]))
```

## DATA

- `snapshot_since` returns a new list ordered by `seq`. It returns `[]` when nothing is newer than `seq`.
- `parse_log_level` returns `logging.DEBUG`, `INFO`, `WARNING` or `ERROR`, or `None`. It returns `None` for `"OUTPUT"`, `"info"`, `""`, `None`, `20` and `["INFO"]`.

## Tests (`tests/hub/core/test_log_buffer.py`)

Feed records with `handler.handle(logging.makeLogRecord({...}))`. Never attach the handler to the root logger.

1. **Cap:** after 2050 records, the buffer holds 2000 lines with seq 51..2050.
2. **`snapshot_since`:** `snapshot_since(0)` returns all lines; `snapshot_since(last)` returns `[]`; `snapshot_since(k)` returns the lines after `k`.
3. **Threads:** 8 threads × 500 records end with seqs that are unique and contiguous (2000 kept, the last seq is 4000).
4. **Fields:** `LogLine` carries the formatted message, level, logger name and time. A record with `exc_info` has `exc_text` containing the exception type; a record without has `None`.
5. **Bad message:** `msg="%d"` with `args=("x",)` does not raise and stores `str(record.msg)`.
6. **Subscribers:**
   - a subscriber is called once per record;
   - after `unsubscribe` it is no longer called;
   - unsubscribing an unknown callback is a no-op;
   - a raising subscriber does not stop the record from being stored, and later subscribers are still called.
7. **`parse_log_level`:** a parametrized table covering the valid and invalid values above.
8. **`set_log_level`:** `monkeypatch.setattr(logging.getLogger(), "handlers", [...])` controls the root handlers. The root level is restored by a fixture that saves `root.level` and sets it back.
   - With a foreign handler at INFO and level WARNING: both own handlers are at WARNING, root at INFO.
   - With a foreign handler at ERROR and level WARNING: root at WARNING.
   - With no foreign handler (only own handlers attached) and level DEBUG: root at DEBUG.
   - A mapping missing `"hub_file"` does not raise; other entries in `handlers` (e.g. `"other"`) do not count as console handlers and keep their level.
