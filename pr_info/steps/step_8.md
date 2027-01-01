# Step 8: workflow timing, MCP server logs

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`. Implement step 8
> only, tests first.

## WHERE

- `tools/workflow_timing/_sources.py`, `build_timeline.py`, `README.md`
- `tests/tools/workflow_timing/test_llm_timing.py`
- `tests/tools/test_tool_scripts_start.py`

## WHAT

```python
def server_check_spans(log_text: str, path: Path, skipped: Skipped) -> list[tuple[float, float, str, str]]
```

## HOW

- `_sources.py`: `sys.path.append(str(Path(__file__).resolve().parents[1]))`,
  then `from _log_input import Skipped, json_objects`.
- `build_timeline.py` imports `Skipped` **from `_sources`** and wraps the server
  log loop in `with Skipped() as skipped:`, passing `Path(<artifact path>)`.

## ALGORITHM

```
braced = "\n".join(l for l in log_text.split("\n") if l.startswith("{"))
for rec in json_objects(braced, path, skipped):
    asctime not parseable -> skipped.add("no usable asctime", path); continue
    pair start / completed as today
```

## DATA

Return value is unchanged.

## Docs

`README.md`: the warning, and that the phases `build_timeline.py` reads through
`src/` still skip broken lines silently.

## TESTS

- `test_llm_timing.py`: plain text lines and JSON lines not about checks give no
  warning; a broken `{` line and one without usable `asctime` are counted; U+2028
  inside a message; spans from good lines unchanged. Update the existing call.
  A test of `build_timeline.main` with a fake Jenkins client
  (`create_jenkins_client` and `resolve_job` patched, `--input` under
  `tmp_path`) and two broken server logs asserts exactly one warning on stderr.
- `test_tool_scripts_start.py`: add `build_timeline.py`.
- Slow or integration tests: none.
