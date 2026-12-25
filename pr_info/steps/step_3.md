# Step 3 — `prompt` stores into the project dir, for every output format

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Steps 1–2 are done: `store_session(project_dir=)` exists and
> `--continue-session` already looks in `<project_dir>/.mcp-coder/responses`.
> Follow TDD: write the tests first, then the implementation. Add no new helper
> function — extend the existing `store_session` calls in place.

## WHERE

- `src/mcp_coder/cli/commands/prompt.py` (`_run_streaming`, `_run_json`,
  `_run_session_id`, `--store-response` help text)
- `tests/cli/commands/test_prompt_streaming.py`
- `tests/cli/commands/test_prompt_session_id_format.py`
- `tests/cli/commands/test_prompt_session_store.py` (extend the file from step 2)

## WHAT

No new functions. Changed calls:

```python
store_session(llm_response, args.prompt, branch_name=branch_name, project_dir=project_dir)
```

## HOW

- `_run_streaming`: pass `project_dir=project_dir` (already a `Path` there).
- `_run_json`: pass `project_dir=Path(llm_kwargs["project_dir"])`.
- `_run_session_id`: after `prompt_llm(...)` and **before** the
  "No session_id in response" check, store when `args.store_response` is set,
  with `branch_name=get_branch_name_for_logging(project_dir)` and
  `project_dir=project_dir`. The `prompt_llm` call itself stays unchanged.
- `--store-response` help: "Save session to <project-dir>/.mcp-coder/responses/
  for later continuation".

## ALGORITHM

`_run_session_id`:
```
response_dict = prompt_llm(args.prompt, **llm_kwargs)
if getattr(args, "store_response", False):
    project_dir = Path(llm_kwargs["project_dir"])
    stored = store_session(response_dict, args.prompt,
                           branch_name=get_branch_name_for_logging(project_dir),
                           project_dir=project_dir)
    logger.info("Response stored to: %s", stored)
<existing: no session_id → error, return 1; else print id, return 0>
```

## DATA

Stored file (unchanged structure): `{"prompt", "response_data", "metadata"}`
with `metadata.working_directory == str(project_dir)`.

## TESTS

`tests/cli/commands/test_prompt_streaming.py`:
- `test_store_response_saves_assembled_result`: also assert
  `mock_store.call_args.kwargs["project_dir"]` is the resolved project dir.

`tests/cli/commands/test_prompt_session_id_format.py`:
- `--store-response` with `session-id` stores the response (`store_session`
  patched, called once with `project_dir=`).
- Same with `session_id: None`: stored once, command still returns 1.

`tests/cli/commands/test_prompt_session_store.py` (real `store_session` and
finder, files under `tmp_path`; patch `prompt_llm_stream`,
`resolve_llm_method`, `prepare_llm_environment`, `resolve_mcp_config_path` as
`test_prompt_streaming.py` does):
- Parametrized over `claude`, `copilot`, `langchain`: shell in `tmp/b`
  (`monkeypatch.chdir`); store with `--store-response --project-dir tmp/a`;
  then `--continue-session --project-dir tmp/a` → the stream receives the
  stored id; `--continue-session --project-dir tmp/c` → `session_id=None`;
  no `.mcp-coder` folder under `tmp/b`; `metadata.working_directory == tmp/a`.
- Mixed providers, parametrized over `claude`, `copilot`, `langchain`: one
  project `tmp/a` holding stored responses of all three providers, written
  directly with distinct timestamps (two per provider, interleaved); run
  `--continue-session --project-dir tmp/a` with `resolve_llm_method` returning
  that provider → the stream receives that provider's own newest session id.
  Covers the provider handed from `execute_prompt` to the finder.
- LangChain `--continue-session-from`, all three cases the issue lists:
  - `<stored response>` → the stream receives `response_data.session_id`
    (not the file stem).
  - `<history file>`: a JSON list written to `tmp/lc-hist-1.json` → the stream
    receives `lc-hist-1` (the file stem).
  - missing file (exit 1): see below.
- The missing-file case (exit 1) is covered by the existing
  `tests/cli/commands/test_prompt.py::test_langchain_continue_from_non_session_stem_exits_1`,
  which must keep passing.

Slow/integration tests: none.
