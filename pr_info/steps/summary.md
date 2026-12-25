# Summary — #1139 `--continue-session` can resume another project's conversation

## Problem

`mcp-coder prompt --continue-session` resumes a conversation of another project
or another provider without warning:

- Claude/Copilot store and read responses in `.mcp-coder/responses` under the
  **shell's folder**, not under `--project-dir`.
- LangChain takes the newest file in the machine-wide
  `~/.mcp_coder/sessions/langchain/`.
- The lookup ignores the provider: Claude can resume a LangChain id.
- The "Found N previous sessions, continuing from ..." line goes to **stdout**
  and breaks `--output-format json` / `session-id`.

## Goal

`--continue-session` only resumes a conversation of the same project and the
same provider, wherever the shell stands.

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| Response store folder (`prompt`, iCoder) | `<cwd>/.mcp-coder/responses` | `<project_dir>/.mcp-coder/responses` |
| `metadata.working_directory` (`prompt`, iCoder) | `os.getcwd()` | the project dir |
| `store_session` | `store_path` or relative default | new optional `project_dir` sets both folder and `working_directory`; without it, unchanged (workflows unaffected) |
| `find_latest_session` | `(responses_dir=".mcp-coder/responses", provider="claude")`; LangChain branch scans `~/.mcp_coder/sessions/langchain/` by mtime | `(project_dir, provider)`: reads files newest first, returns the first whose `response_data.provider` matches; LangChain branch removed |
| "continuing from" message | `print()` to stdout, with session count | `logger.log(OUTPUT, ...)` (stderr), no count |
| `extract_langchain_session_id` | file name stem only | reads the id from a JSON object with `response_data` (may be `None`); every other case → file name stem, silently |
| `--output-format session-id` + `--store-response` | flag ignored | response stored (also without a session id; exit code still 1) |
| iCoder auto-store | always, into cwd | into `runtime_info.project_dir`; no `runtime_info` → no store, debug log |

Design principles applied (KISS):

- One new optional parameter (`project_dir`) on `store_session` instead of a
  path helper plus a separate `working_directory` parameter.
- One shared module constant `RESPONSES_SUBDIR = ".mcp-coder/responses"` used by
  storage and finder.
- `_resolve_resume_session_id` keeps its shape: the existing
  `langchain → extract_langchain_session_id, else → extract_session_id` branch
  serves both `--continue-session` and `--continue-session-from`.
- The finder still returns a **path**; existing filename validation is kept.
- No provider check in `--continue-session-from` (the user named the file).
- LangChain history files stay at `~/.mcp_coder/sessions/langchain/<id>.json`
  and get no project field.

## Files created or modified

### Source
- `src/mcp_coder/llm/storage/session_storage.py` — `RESPONSES_SUBDIR`,
  `store_session(project_dir=)`, `extract_langchain_session_id` reads content
- `src/mcp_coder/llm/storage/session_finder.py` — `find_latest_session(project_dir, provider)`,
  provider match, OUTPUT log; `_find_latest_langchain_session` removed
- `src/mcp_coder/cli/commands/prompt.py` — lookup and store in project dir,
  `session-id` format stores, help texts
- `src/mcp_coder/icoder/core/app_core.py` — store into `runtime_info.project_dir`

### Tests
- `tests/llm/storage/test_session_storage.py` (modify)
- `tests/llm/storage/test_session_finder.py` (modify; LangChain class replaced)
- `tests/cli/commands/test_session_priority.py` (modify)
- `tests/cli/commands/test_prompt_streaming.py` (modify)
- `tests/cli/commands/test_prompt_session_id_format.py` (modify)
- `tests/cli/commands/test_prompt_session_store.py` (**new**: cross-folder, stdout-clean, LangChain stored response)
- `tests/cli/commands/test_prompt.py` (unchanged; `test_langchain_continue_from_non_session_stem_exits_1` must keep passing)
- `tests/icoder/test_app_core.py` (modify)
- `tests/icoder/test_approval_wiring.py` (modify)

### Docs
- `docs/cli-reference.md` (747 lines, limit 750 — edit lines in place)
- `docs/configuration/config.md`
- `docs/architecture/architecture.md`

## Steps

1. Storage primitives: `store_session(project_dir=)` and content-first `extract_langchain_session_id`
2. Provider-aware finder in the project dir; `prompt` lookup uses it; message off stdout
3. `prompt` stores into the project dir, for every output format
4. iCoder stores into `runtime_info.project_dir`
5. Docs

## Out of scope

- `--store-response` on by default (#637)
- `metadata.working_directory` in files stored by the workflows
- MLflow URL lines on stdout
