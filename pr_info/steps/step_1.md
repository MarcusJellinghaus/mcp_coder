# Step 1: shared module `_log_input.py`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1
> only, tests first.

## WHERE

- New: `tools/_log_input.py`
- New: `tests/tools/test_log_input.py` (`tests/tools/conftest.py` already puts
  `tools/` on `sys.path`; load with `importlib.import_module("_log_input")`)

## WHAT

```python
class Skipped:
    def add(self, reason: str, path: Path, *, kind: str = "line", expected: bool = False) -> None
    def count(self, *, expected: bool) -> int
    def reasons(self, *, expected: bool) -> str      # "invalid JSON: 2, ..."
    def report(self) -> None                         # to sys.stderr
    def __enter__(self) -> "Skipped"
    def __exit__(self, *exc_info: object) -> None    # calls report()

def read_text(path: Path, skipped: Skipped) -> str | None
def json_objects(text: str, path: Path, skipped: Skipped) -> Iterator[dict[str, Any]]
```

## HOW

- Standard library only: it must run without a working venv.
- `report()` looks up `sys.stderr` when called (so `capsys` works).
- `__exit__` returns `None`: exceptions pass through.

## DATA

- `Counter[(expected, kind, reason)]` for the counts.
- `dict[(expected, kind), dict[Path, None]]` for the affected files, in order.
- `kind` is `"line"`, `"file"` or `"turn"`. A path already recorded as a `"file"`
  is not counted again (a file read twice is one file).

## ALGORITHM

```
report: for each (expected, kind) group, warnings before notes:
    label = "Note" if expected else "Warning"
    names = first 5 path.name, plus "and N more"
    print f"{label}: {n} {kind}(s) left out ({reasons}) in {names}"
read_text: path.read_bytes().decode("utf-8", errors="replace");
    OSError -> add(type(exc).__name__, path, kind="file"), return None
json_objects: for line in text.split("\n"), skip blank;
    ValueError -> add("invalid JSON"); not a dict -> add("not a JSON object"); else yield
```

## TESTS

- `tests/tools/test_log_input.py`: nothing added prints nothing; counts and
  reasons over several files; 5 names then `and N more`; name without folder;
  `Warning` versus `Note`; a file counted once; report on an early return from a
  `with` block; `json_objects` keeps a line with U+2028 in a string as one line,
  ignores blank lines, counts broken and non-object lines, never prints content;
  `read_text` replaces invalid UTF-8 and records an `OSError` (monkeypatch
  `Path.read_bytes`).
- Slow or integration tests: none.
