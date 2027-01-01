# Step 4: `hub_log_report.py` reports unreadable lines

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4
> only, tests first.

## WHERE

- `tools/github_traffic/hub_log_report.py`, `README.md`
- `tests/tools/github_traffic/test_github_traffic.py`
- `tests/tools/test_tool_scripts_start.py`

## WHAT

```python
def parse_record(raw: str, path: Path, skipped: Skipped) -> Record | None
```

## HOW

Same `sys.path.append` and `from _log_input import Skipped` as
`unlogged_spend.py`. Standard library only.

## ALGORITHM

```
match _LINE: strptime ok -> Record; ValueError -> add("unreadable timestamp")
no match but starts with r"\d{4}-\d{2}-\d{2}" -> add("unknown format")
otherwise (traceback, continuation, blank) -> None, nothing recorded
main: remember whether any non-blank line was seen; skipped.report()
no records: "Lines found but not readable in {log}" if seen,
            else "No log records in {log}"; return 1
```

## Docs

`README.md`: one sentence on the warning.

## TESTS

- `test_github_traffic.py`: dated non-matching line and impossible date warn;
  traceback lines don't; warning holds no line content; both `main` messages;
  good lines still used. Update the existing `parse_record` call.
- `test_tool_scripts_start.py`: add `hub_log_report.py`, with `-S`.
- Slow or integration tests: none.
