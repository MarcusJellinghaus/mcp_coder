# Step 7: workflow timing, transcripts and dropped turns

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement step 7
> only, tests first.

## WHERE

- `tools/workflow_timing/extract_llm_timing.py` (627 of 750 lines), `README.md`
- `tests/tools/workflow_timing/test_llm_timing.py`
- `tests/tools/test_tool_scripts_start.py`

## WHAT

```python
def load_entries(path: Path, skipped: Skipped) -> list[dict[str, Any]]
```

`analyse_turn` is unchanged: it returns `None` only for a prompt without a
readable timestamp.

## HOW

Beside the existing `sys.path.insert`:
`sys.path.append(str(Path(__file__).resolve().parents[1]))`, then
`from _log_input import Skipped, json_objects, read_text`.
`llm_time_report.py` needs no change: it calls `main`, which reports once.

## ALGORITHM

```
load_entries: text = read_text(...); None -> []
    return [o for o in json_objects(...) if not o.get("isSidechain")]
main: with Skipped() as skipped: around the transcript loop
    result is None -> skipped.add("no readable prompt timestamp", path, kind="turn")
```

## DATA

CSV and stdout output are unchanged.

## Docs

`README.md`: the warning.

## TESTS

- `test_llm_timing.py`: broken and non-object lines counted, sidechain and blank
  lines not; U+2028; invalid UTF-8; unreadable transcript named; `main` (with
  `--projects-root`, `--project-glob`, `--output` under `tmp_path`) reports
  dropped turns once over several files and returns 0.
- `test_tool_scripts_start.py`: add `extract_llm_timing.py` and
  `llm_time_report.py`.
- Slow or integration tests: none.
