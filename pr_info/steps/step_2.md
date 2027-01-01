# Step 2: traffic log, additional fields and warnings

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2
> only, tests first. Do not change how 304 answers are counted (step 3).

## WHERE

- `tools/github_traffic/unlogged_spend.py`, `live_spenders.py`, `README.md`
- `docs/configuration/config.md`
- `tests/tools/github_traffic/test_github_traffic.py`
- New: `tests/tools/test_tool_scripts_start.py`

## WHAT

```python
def parse_line(raw: str, path: Path, skipped: Skipped) -> Request | None
def read_requests(folder: Path, days: int, skipped: Skipped) -> list[Request]
```

## HOW

```python
sys.path.append(str(Path(__file__).resolve().parents[1]))
from _log_input import Skipped  # type: ignore[import-not-found]  # noqa: E402
```

in `unlogged_spend.py`. `live_spenders.py` takes `Skipped` from `unlogged_spend`.

## ALGORITHM

`parse_line`, in this order:

```
blank -> None, nothing recorded
parts = raw.rstrip("\r\n").split(" | ")
parts[0] not an ISO time with zone -> unknown "unreadable timestamp"
len == 8 -> expected "old 8-field format"; len < 12 -> unknown "wrong number of fields"
used/reset (parts[8], parts[9]) neither isdecimal() nor "-" -> unknown "unreadable used or reset"
either is "-" -> expected "no rate-limit headers"; else Request from the first 12 fields
```

`unlogged_spend.main` (counting happens before `--hours` and `--resource`):

```
requests empty:
    unknown lines  -> "Lines found but not readable in {dir}", then skipped.report()
    only expected  -> "{n} lines found, none usable ({reasons}) in {dir}"
    nothing        -> "No traffic-log lines in {dir}"
    return 1
else skipped.report()
```

`live_spenders.watch`:

```
last: Skipped | None = None
at each read: last = Skipped(); read_requests(DEFAULT_DIR, 1, last)
after the loop: last.report(), or if None print to stderr
    "Traffic log not read: no two budget reads of one window"
```

## DATA

`Request` is unchanged in this step.

## Docs

- `README.md`: the line rules (first 12 fields; later fields are appended and
  ignored; warning versus note).
- Replace "a process reads `traffic_log` once" in the `live_spenders.py`
  docstring, `README.md` "Limits" and `docs/configuration/config.md`: a process
  reads it once, but after a config that could not be read it tries again
  (mcp-workspace#542).

## TESTS

- `test_github_traffic.py`: 12, 13 and 14 fields give the same `Request`; each
  reason (parameterized), timestamp checked first also for 8 fields; blank line
  ignored; one summary over two files; the three `main` messages with exit code
  1; warnings counted although `--resource` filters the lines out; `watch` with
  fake clock and fake `read_budget` (also patch `connected_pids`,
  `note_gh_runs`, `github_addresses`, `DEFAULT_DIR`) reports once, and says so
  when the log was never read. Update existing `parse_line` calls.
- `test_tool_scripts_start.py`: parameterized, runs `[sys.executable, <script>,
  "--help"]` through `mcp_coder.utils.subprocess_runner` and expects exit code 0.
  `unlogged_spend.py` with `-S` (standard library only), `live_spenders.py`
  without. The subprocess env sets `PYTHONPATH=<repo>/src`, so the scripts import
  `mcp_coder` from the source tree, not from an installed copy (pytest's
  `pythonpath` does not reach a subprocess). Later steps' scripts use the same
  env.
- Slow or integration tests: none.
