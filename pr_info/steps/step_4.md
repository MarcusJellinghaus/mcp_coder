# Step 4 — iCoder stores into `runtime_info.project_dir`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Step 1 added `store_session(project_dir=)`. Follow TDD: adapt and write the
> tests first, then the implementation. iCoder's own `--continue-session`
> picker (over `<project_dir>/logs`) is not touched.

## WHERE

- `src/mcp_coder/icoder/core/app_core.py` (tail of `AppCore.stream_llm`)
- `tests/icoder/test_app_core.py`
- `tests/icoder/test_approval_wiring.py`

## WHAT

No new functions. Add a module logger (`import logging`,
`logger = logging.getLogger(__name__)`) — `app_core.py` has none yet.

## HOW

- After `self._event_log.emit("llm_request_end")`, the auto-store becomes
  conditional on `self._runtime_info`. The R16 `turn_aborted` gate before it
  stays unchanged.
- `RuntimeInfo.project_dir` is a `str`; pass it straight to `store_session`.

## ALGORITHM

```
self._event_log.emit("llm_request_end")
if self._runtime_info is None:
    logger.debug("No runtime_info, response not stored")
    return
store_session(assembler.result(), text,
              log_file_path=str(self._event_log.current_path),
              project_dir=self._runtime_info.project_dir)
```

## DATA

Stored file under `<runtime_info.project_dir>/.mcp-coder/responses/` with
`metadata.working_directory == runtime_info.project_dir`.

## TESTS

Use `FAKE_RUNTIME_INFO` from `tests.icoder.conftest`
(`dataclasses.replace(FAKE_RUNTIME_INFO, project_dir=...)` where a real path is needed).

`tests/icoder/test_app_core.py`:
- `test_stream_llm_stores_response` and
  `test_stream_llm_passes_log_file_path_to_store_session`: build the `AppCore`
  with `runtime_info=FAKE_RUNTIME_INFO`; also assert
  `kwargs["project_dir"] == FAKE_RUNTIME_INFO.project_dir`.
- New: `runtime_info=None` → `store_session` not called, `llm_request_end` still emitted.
- New, real folder: undo the autouse `_no_store_session` patch by
  `monkeypatch.setattr("mcp_coder.icoder.core.app_core.store_session",
  mcp_coder.llm.storage.session_storage.store_session)`; cwd elsewhere
  (`monkeypatch.chdir`); `runtime_info.project_dir = tmp/"proj"` → one file in
  `proj/.mcp-coder/responses/` with `metadata.working_directory == str(proj)`
  and `response_data.provider == "claude"`; nothing under cwd.

`tests/icoder/test_approval_wiring.py`:
- `test_shutdown_cancel_with_nothing_pending_still_records_the_turn` and
  `test_normal_turn_still_stores`: pass `runtime_info=FAKE_RUNTIME_INFO` to `AppCore`.

Slow/integration tests: none.
