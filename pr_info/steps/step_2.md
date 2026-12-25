# Step 2 — Provider-aware finder in the project dir; `prompt` lookup uses it

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 is done (`RESPONSES_SUBDIR`, `store_session(project_dir=)`,
> content-first `extract_langchain_session_id`). Follow TDD: adapt and write the
> tests first, then the implementation. Do not change how `prompt` stores
> responses in this step (that is step 3).

## WHERE

- `src/mcp_coder/llm/storage/session_finder.py`
- `src/mcp_coder/cli/commands/prompt.py` (`_resolve_resume_session_id`,
  `execute_prompt`, `--continue-session` help text)
- `tests/llm/storage/test_session_finder.py`
- `tests/cli/commands/test_session_priority.py`
- `tests/cli/commands/test_prompt_session_store.py` (**new**)

## WHAT

```python
# session_finder.py
def find_latest_session(project_dir: str | Path, provider: str) -> str | None: ...
def _read_provider(file_path: str) -> str | None: ...   # private helper

# prompt.py
def _resolve_resume_session_id(
    args: argparse.Namespace, provider: str, project_dir: Path
) -> str | None: ...
```

## HOW

- `session_finder.py` imports `RESPONSES_SUBDIR` from `.session_storage` and
  `OUTPUT` from `...utils.log_utils`. Remove `_find_latest_langchain_session`
  and the now-unused `get_user_app_data_dir` import.
- Both parameters of `find_latest_session` are required (no defaults).
- `execute_prompt` passes the already resolved `project_dir`
  (`resolve_claude_cwd(resolved_dir)`) to `_resolve_resume_session_id`, which
  calls `find_latest_session(project_dir, provider)`.
- The id-extraction branch in `_resolve_resume_session_id` stays as it is:
  `langchain → extract_langchain_session_id(path)`, otherwise
  `extract_session_id(path)`. A file of the current provider with
  `session_id: null` still gives the existing warning and a new conversation
  (no fallback to an older file).
- `--continue-session` help: "Resume the most recent session of this project
  and provider (needs an earlier --store-response)".

## ALGORITHM

```
responses_dir = os.path.join(project_dir, RESPONSES_SUBDIR)
valid_files = <existing glob + regex + strptime validation>
for path in sorted(valid_files, reverse=True):          # newest first
    if _read_provider(path) == provider:
        logger.log(OUTPUT, "Continuing from previous session: %s", basename(path))
        return path
logger.debug("No %s response file in %s", provider, responses_dir); return None
```
`_read_provider`: `json.load` in `try/except (OSError, ValueError)` → debug log,
`None`; returns `response_data.provider` only when `data` and `response_data`
are dicts and `provider` is a `str`, else debug log and `None`.

## DATA

- `find_latest_session` → path string of the newest file of `provider`, or `None`.
- Nothing is printed to stdout any more.

## TESTS

`tests/llm/storage/test_session_finder.py`:
- Helper writes files into `<tmp>/.mcp-coder/responses/` with
  `{"response_data": {"provider": "claude", "session_id": ...}}`; existing
  tests call `find_latest_session(tmp, "claude")`.
- `test_find_latest_response_file_user_feedback_message`: asserts the
  OUTPUT-level `caplog` record "Continuing from previous session: <newest>"
  and that `capsys` stdout is empty; no count.
- Replace `TestFindLatestLangchainSession` with provider-matching tests:
  - mixed providers (distinct timestamps, written directly): each of
    `claude`, `copilot`, `langchain` gets its own newest file
  - newest file of the provider has `session_id: null` → that file is returned
  - unreadable / invalid JSON / no `response_data.provider` files are skipped
  - no file of the provider → `None`

`tests/cli/commands/test_session_priority.py`:
- `_resolve_resume_session_id(..., "claude", project_dir)` in all direct tests;
  `test_continue_session_uses_latest_file` asserts
  `mock_find.assert_called_once_with(project_dir, "claude")`.
- `test_langchain_uses_langchain_extraction`: also cover `--continue-session`
  with LangChain (finder path → `extract_langchain_session_id`).

`tests/cli/commands/test_prompt_session_store.py` (new):
- stdout stays clean with `--continue-session`: a stored Claude response in
  `<tmp>/.mcp-coder/responses/`, `project_dir=str(tmp)`; patch `prompt_llm`,
  `resolve_llm_method` (returns `("claude", "cli argument")`),
  `prepare_llm_environment` and `resolve_mcp_config_path`, so the test never
  reads the user's config:
  - `output_format="json"` → `json.loads(capsys stdout)` succeeds
  - `output_format="session-id"` → stdout is exactly the id line
  - `prompt_llm` received the stored session id

Slow/integration tests: none.
