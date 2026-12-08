# Step 2 — Timing tools: classify pytest calls, print the per-step split

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> TDD: write the tests first (they fail), then the code. Add the two pytest
> columns to the tools CSV in `extract_llm_timing.py`, the per-step split in
> `analyze_llm_timing.py`, `--args-for pytest` in the report's "By workflow
> step" section, and the README/docstring notes. Keep `args` unchanged.
> Finish with one commit.

## WHERE

- `tools/workflow_timing/extract_llm_timing.py`
- `tools/workflow_timing/analyze_llm_timing.py`
- `tools/workflow_timing/llm_time_report.py`
- `tools/workflow_timing/README.md`
- `tests/tools/workflow_timing/test_llm_timing.py` (extend)
- `tests/tools/workflow_timing/test_analyze_llm_timing.py` (new)
- `tests/tools/workflow_timing/test_llm_time_report.py` (new)

Tests import the scripts by bare name via `importlib.import_module`, as
`test_llm_timing.py` does (`conftest.py` puts `tools/workflow_timing` on
`sys.path`).

## 1. Tests first

### `test_llm_timing.py`

Add `_pytest_columns = _extract._pytest_columns` and one parametrized test
`test_pytest_columns(tool_input, expected)` calling
`_pytest_columns("pytest", tool_input)` and comparing
`(row["test_paths"], row["pytest_kind"])`. `UNIT` is a module constant: the
13-marker unit filter from `summary.md` (longer than 200 chars).

| case | `tool_input` | expected |
|---|---|---|
| `-m` + long filter + path | `{"extra_args": ["-m", UNIT, "tests/utils/test_x.py"]}` | `(True, "targeted")` |
| `markers=` + path | `{"markers": [UNIT], "extra_args": ["tests/utils/test_x.py"]}` | `(True, "targeted")` |
| node id | `{"markers": [UNIT], "extra_args": ["tests/test_x.py::test_a"]}` | `(True, "targeted")` |
| absolute Windows path | `{"markers": [UNIT], "extra_args": ["C:\\repo\\tests\\test_x.py"]}` | `(False, "unit_suite")` |
| absolute POSIX path | `{"markers": [UNIT], "extra_args": ["/repo/tests/test_x.py"]}` | `(False, "unit_suite")` |
| `--deselect` two tokens | `{"markers": [UNIT], "extra_args": ["--deselect", "tests/x.py::t"]}` | `(False, "unit_suite")` |
| `--deselect=` one token | `{"markers": [UNIT], "extra_args": ["--deselect=tests/x.py::t"]}` | `(False, "unit_suite")` |
| `-m` unit filter, no path | `{"extra_args": ["-n", "auto", "-m", UNIT]}` | `(False, "unit_suite")` |
| integration only | `{"markers": ["git_integration"]}` | `(False, "other")` |
| `-k` | `{"markers": [UNIT], "extra_args": ["-k", "parse"]}` | `(False, "other")` |
| unfiltered | `{"extra_args": ["-n", "auto"]}` | `(False, "other")` |
| non-list `extra_args` | `{"extra_args": "tests/x.py"}` | `(False, "other")` |

Plus `test_pytest_columns_empty_for_other_buckets`:
`_pytest_columns("read", {"extra_args": ["tests/x.py"]}) == {"test_paths": "", "pytest_kind": ""}`.

In `test_analyse_turn_rebuilds_timeline` add (the session's pytest input is
`{"extra_args": ["-n", "auto"]}`, so the existing `args` assertion stays):

```python
assert (by_tool["pytest"]["test_paths"], by_tool["pytest"]["pytest_kind"]) == (False, "other")
assert (by_tool["read"]["test_paths"], by_tool["read"]["pytest_kind"]) == ("", "")
```

### `test_analyze_llm_timing.py` (new)

Helper `_write_csvs(base: Path) -> None` writes with `csv.DictWriter`:

- `llm_timing_turns.csv`, columns `session_id, workflow, step, issue, start, wall_s, t:tool:pytest`:
  two turns `implement/implement_step` (`wall_s` 600), session ids `s1`, `s2`.
- `llm_timing_tools.csv`, columns `session_id, workflow, step, tool, bucket, duration_s, queued_s, is_error, args, test_paths, pytest_kind`:
  pytest rows `unit_suite` 60 s and 120 s, `targeted` 10 s; one `read` row with `test_paths`/`pytest_kind` `""`.

No API CSV is needed (`read_csv` returns `[]`, `print_api` returns early).

Test `test_pytest_split_per_step(tmp_path, capsys)`: `_write_csvs(tmp_path)`;
`analyze_llm_timing.main(["--input", str(tmp_path), "--slowest", "0"])`
(default `--args-for` is `pytest`). Find the output line containing
`implement/implement_step` and `unit_suite`; `line.split()[1:]` ==
`["unit_suite", "2", "3.0", "90.0", "1.00"]`. The `targeted` line ends in
`0.50`. No line with kind `""`/read.

### `test_llm_time_report.py` (new)

Reuses the CSV helper: `from tests.tools.workflow_timing.test_analyze_llm_timing import _write_csvs`
(`tests/tools/workflow_timing/` is a package). Imports `llm_time_report` by
bare name via `importlib.import_module`.

Test `test_report_shows_pytest_split_without_jenkins(tmp_path)`: `_write_csvs(tmp_path)`;
`llm_time_report.main(["--output", str(tmp_path), "--skip-extract", "--no-jenkins"])`
returns 0; the single `llm_time_report_*.md` in `tmp_path` contains
`## pytest split` and `unit_suite`.

## 2. Implementation

### `extract_llm_timing.py`

WHAT:

```python
import ntpath
import posixpath
import re

# Options whose next token is a value, never a test path.
_VALUE_OPTIONS = frozenset({
    "-m", "-k", "-p", "-o", "-c", "--deselect", "--ignore", "--ignore-glob",
    "--tach-base", "--rootdir", "--basetemp", "--cov",
})

def _pytest_columns(bucket: str, tool_input: Any) -> dict[str, Any]:
    """``test_paths`` and ``pytest_kind`` of a pytest call; ``""`` for other buckets."""
```

ALGORITHM (from the full input, not the cut `args`):

```
if bucket != "pytest": return {"test_paths": "", "pytest_kind": ""}
params = tool_input if dict else {}; tokens = [str(t) for t in extra_args] if list else []
filters = markers as list of str (list -> items, str -> [it], else [])
for t in iter(tokens): if t in _VALUE_OPTIONS: v = next(it, ""); "-m" -> filters.append(v); "-k" -> has_k
  elif not t.startswith("-") and ("/" in t or "\\" in t or "::" in t or t.endswith(".py"))
       and not (ntpath.isabs(t) or posixpath.isabs(t)): has_path = True
kind = "targeted" if has_path else "other" if has_k
       else "unit_suite" if any(re.search(r"\bnot\b", f) for f in filters) else "other"
return {"test_paths": has_path, "pytest_kind": kind}
```

HOW: in `analyse_turn`, add `**_pytest_columns(bucket, tool_input),` to the
`tool_rows.append({...})` dict right after `"args"`. Every tool row then has
both keys, so `write_csv`'s `restval=0` never fills them.

Docstring "Outputs": `llm_timing_tools.csv  one row per tool call (duration,
bucket; pytest calls also test_paths and pytest_kind)`.

### `analyze_llm_timing.py`

WHAT:

```python
def print_pytest_split(turns: list[dict[str, Any]], tools: list[dict[str, Any]]) -> None:
    """pytest calls per step and kind (targeted / unit_suite / other), with calls per turn."""
```

ALGORITHM:

```
rows = [r for r in tools if r["bucket"] == "pytest"]; if not rows: return
if "pytest_kind" not in rows[0]: print one-line note (re-run extract_llm_timing.py); return
turns_per_step = Counter(group_key(t, "step") for t in turns)   # all filtered turns
stats[(group_key(r, "step"), r["pytest_kind"] or "other")].append(num(r["duration_s"]))
print "\n## pytest split per step" + header: step, kind, calls, total_min, median, per_turn
for (step, kind), v in sorted(stats.items()): per_turn = len(v) / (turns_per_step[step] or 1)
```

DATA: one printed row per (step, kind):
`f"{step[:40]:40s} {kind:10s} {len(v):6d} {sum(v) / 60:9.1f} {statistics.median(v):7.1f} {per_turn:8.2f}"`.

HOW: `from collections import Counter, defaultdict`. In `main`, after the
`print_check_args` loop: `if "pytest" in args.args_for: print_pytest_split(turns, tools)`.
Module docstring: add item `7. With pytest in --args-for (default): pytest
calls per step split into targeted / unit_suite / other, with calls per turn.`

### `llm_time_report.py`

`("By workflow step", ["--group-by", "step", "--args-for", "pytest"])`
(the later `--args-for` overrides the empty one in `common`). `common` stays.

### `README.md`

- `analyze_llm_timing.py` row: mention the pytest split (`--args-for pytest`, default).
- New short subsection "Tools CSV columns" (`llm_timing_tools.csv`):
  `session_id`, `turn_id`, `workflow`, `step`, `issue`, `repo`, `build`, `tool`,
  `bucket`, `start`, `duration_s`, `queued_s`, `is_error`, `args` (cut at 200
  chars), `result_head`, `test_paths` (`True`/`False`, pytest only: relative
  test paths in `extra_args`), `pytest_kind` (`targeted` / `unit_suite` /
  `other`, pytest only); `""` on other rows.

## Checks

mypy, ruff, then the targeted tests
(`markers=[<unit filter>]`, `extra_args=["tests/tools/workflow_timing/test_llm_timing.py", "tests/tools/workflow_timing/test_analyze_llm_timing.py", "tests/tools/workflow_timing/test_llm_time_report.py"]`),
then the full unit suite once.

## Commit

`feat(tools): classify pytest calls as targeted / unit suite in timing tools`
(paths: the seven files above).
