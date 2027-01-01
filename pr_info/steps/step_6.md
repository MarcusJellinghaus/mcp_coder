# Step 6: transcript and settings reader

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement step 6
> only, tests first.

## WHERE

- `tools/mlflow/_source_transcripts.py`, `README.md`
- `tests/tools/mlflow/test_extract_permission_events.py`

## WHAT

```python
def load_jsonl(path: Path, skipped: Skipped) -> list[dict[str, Any]]
def load_allowlist(project_dir: Path, skipped: Skipped) -> dict[str, Any]
def extract_session_events(path, allow, skipped: Skipped) -> list[dict[str, Any]]
```

## HOW

- `sys.path.append(str(Path(__file__).resolve().parents[1]))`, then
  `from _log_input import Skipped, json_objects, read_text`.
- `collect_interactive`: one `with Skipped() as skipped:` around
  `load_allowlist` and the session loop.

## ALGORITHM

```
load_jsonl: text = read_text(...); None -> []; else list(json_objects(...))
load_allowlist, per existing settings file: text = read_text(...)
    ValueError from json.loads -> add(type(exc).__name__, path, kind="file")
    data not a dict -> add("not a JSON object", kind="file")
    permissions = data.get("permissions") or {}; allow = permissions.get("allow") or []
    wrong type of either -> add("unexpected shape", kind="file")
```

Each "add" is followed by `continue`. `null` is silently empty.

## DATA

Return values are unchanged.

## Docs

`README.md`, interactive section: the warning.

## TESTS

- `test_extract_permission_events.py`: broken, non-object and invalid-UTF-8
  transcript lines (good ones still used, a line valid after byte replacement is
  used); U+2028; unreadable transcript named; settings with broken JSON (type
  only), invalid UTF-8, a list as top level, `null` for `permissions` and for
  `allow`; one summary over two transcripts from `collect_interactive`. Update
  existing calls.
- Slow or integration tests: none.
