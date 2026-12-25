# Step 1 — Storage primitives: `store_session(project_dir=)` and content-first LangChain id

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Follow TDD: write/adapt the tests first, then the implementation. Keep the
> change minimal; do not touch callers (`prompt.py`, iCoder) in this step.

## WHERE

- `src/mcp_coder/llm/storage/session_storage.py`
- `tests/llm/storage/test_session_storage.py`

## WHAT

```python
RESPONSES_SUBDIR = ".mcp-coder/responses"

def store_session(
    response_data: LLMResponseDict,
    prompt: str,
    store_path: str | None = None,
    step_name: str | None = None,
    branch_name: str | None = None,
    log_file_path: str | None = None,
    project_dir: str | Path | None = None,
) -> str: ...

def extract_langchain_session_id(file_path: str) -> str | None: ...
```

## HOW

- `RESPONSES_SUBDIR` replaces the literal `".mcp-coder/responses"` in
  `store_session`. Step 2's finder imports it from this module.
- `project_dir` is optional and keyword-style: existing workflow callers stay unchanged.
- `extract_langchain_session_id` keeps its name and export; only the return
  type widens to `str | None`. `prompt.py` already assigns the result to a
  `str | None` variable, so no caller change is needed.

## ALGORITHM

`store_session` folder and working directory:
```
if store_path is not None: storage_dir = store_path
elif project_dir is not None: storage_dir = os.path.join(project_dir, RESPONSES_SUBDIR)
else: storage_dir = RESPONSES_SUBDIR
working_directory = str(project_dir) if project_dir is not None else os.getcwd()
metadata["working_directory"] = working_directory
```

`extract_langchain_session_id`:
```
try: data = json.loads(Path(file_path).read_text(encoding="utf-8"))
except (OSError, ValueError): data = None        # missing / invalid JSON → debug log only
if isinstance(data, dict) and "response_data" in data:
    sid = response_data.get("session_id") if response_data is a dict else None
    return sid if isinstance(sid, str) and sid else None
return Path(file_path.replace("\\", "/")).stem   # history list, other object, unreadable
```
No warning/error logs on the fallback paths (only `logger.debug`).

## DATA

- `store_session` returns the written file path (unchanged).
- `extract_langchain_session_id` returns the session id from a stored
  response, `None` for a stored response without an id, or the file stem.

## TESTS

`tests/llm/storage/test_session_storage.py`:
- `store_session(..., project_dir=tmp/"proj")` while cwd is another tmp folder
  (`monkeypatch.chdir`) → file lands in `proj/.mcp-coder/responses/`,
  `metadata.working_directory == str(proj)`, nothing created under cwd.
- `store_path` given together with `project_dir` → `store_path` wins,
  `working_directory` is the project.
- Without `project_dir` → `working_directory == os.getcwd()` (unchanged behaviour).
- `TestExtractLangchainSessionId` (existing stem tests on non-existent paths keep passing), plus:
  - stored response `{"response_data": {"session_id": "lc-1", ...}}` → `"lc-1"`
  - stored response with `session_id: null` → `None`
  - history file (JSON list) named `<id>.json` → `<id>`
  - invalid JSON / other JSON object → stem
  - missing file → stem, and `caplog` holds no WARNING/ERROR records

Slow/integration tests: none.
