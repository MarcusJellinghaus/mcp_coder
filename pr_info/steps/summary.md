# Summary — #1832 Detailed INFO log file next to the console, archived by Jenkins builds

## Goal

Executor builds often run at `--log-level OUTPUT`, so the Jenkins console has no
INFO lines and no workflow phase lines (`phase=<name> event=start|end`).
Inside a Jenkins executor build, every `mcp-coder` command now also writes a JSON
lines file at INFO into `$MCP_CODER_PROJECT_DIR/logs/`. The console keeps its
`--log-level`. Jenkins already archives `repo/logs/**`.
`tools/workflow_timing/build_timeline.py` reads its phase lines from these files
first and falls back to the console only when a build has none.

## Architectural / design changes

- **Two log sinks at independent levels.** mcp-coder-utils' `setup_logging`
  already supports a JSON file sink at `log_level` plus a console sink at
  `console_level`. The shim `mcp_coder.utils.log_utils.setup_logging` now passes
  `console_level` through. No new logging code; upstream does the work.
- **Graceful degradation in the shim.** Upstream removes its handlers before it
  opens the file, so a failed open would leave no handler. The shim catches
  `OSError`, sets up console-only logging at the console level and logs one
  notice at OUTPUT (not WARNING, which would make Jenkins mark the build UNSTABLE;
  see `docs/architecture/logging.md` rule 2). The command continues.
- **Gate in `cli/main.py`.** The new helper `_detailed_log_file(workflow)`
  returns a path only when `BUILD_URL` and `MCP_CODER_PROJECT_DIR` are both set,
  the project dir exists and a command was given. The environment variable is
  the source because `setup_logging` runs before `--project-dir` is resolved.
  Without a path, `main()` calls exactly `setup_logging(log_level)`, as today.
- **File name:** `logs/mcp_coder_<command, spaces → ->_<UTC %Y%m%dT%H%M%SZ>_<pid>.jsonl`.
  The `<command>` part is the same string `main()` already passes to
  `set_workflow`. The pid stops two runs in the same second from sharing a file.
- **One phase parser, two line formats.** In `tools/workflow_timing/_sources.py`,
  a small helper `_phase_event(line)` turns a console line (naive local
  `asctime`) or a JSON record of the `mcp_coder.workflow_utils.phase_log`
  logger (aware UTC `timestamp`, parsed with `datetime.fromisoformat`) into
  `(epoch, "phase=... event=...")`. `phase_spans` keeps its pairing logic and
  field parsing; only the time source differs. #1837 later moves this code as
  one unit.
- **Source priority in `build_timeline.py`.** `select_phases(jsonl_texts, console_text)`:
  if the build has `mcp_coder_*.jsonl` artifacts, it pairs phases within each
  file and then combines the spans. Phase names are reused across processes, so
  records are never merged before pairing. Otherwise it uses the console. Never
  both. `mcp_coder_*` files are no longer counted as MCP server logs.
- **Tests:** an autouse fixture in `tests/conftest.py` removes `BUILD_URL`
  (`patch.dict(os.environ)`, not `monkeypatch`). Tests that call `main()` then
  never write a file, even when pytest runs inside an executor build.

## Files

### Modified

| File | Change |
|---|---|
| `src/mcp_coder/utils/log_utils.py` | `console_level` pass-through; `OSError` fallback to console-only plus an OUTPUT notice |
| `src/mcp_coder/cli/main.py` | `_detailed_log_file(workflow)`; `main()` picks file + console or console only |
| `tests/conftest.py` | autouse fixture removing `BUILD_URL` |
| `tests/utils/test_log_utils_shim.py` | dual sinks, `timestamp` key, failed open |
| `tests/cli/test_main.py` | gate / path naming tests, `main()` wiring test |
| `docs/architecture/logging.md` | section "Detailed log file (Jenkins)" |
| `tools/workflow_timing/_sources.py` | `_phase_event` (console + JSON), `phase_spans` uses it; `timestamp` in `server_check_spans`' skip set; docstring |
| `tools/workflow_timing/build_timeline.py` | `select_phases`, source priority, path helpers `jsonl_logs` / `is_mcp_server_log` (MCP-log filter), reworded `NO_PHASES_NOTICE`, docstring |
| `tests/tools/workflow_timing/test_phase_spans.py` | JSON record tests |
| `tests/tools/workflow_timing/test_build_timeline.py` | `select_phases` tests, path helper tests, new notice text |
| `tests/tools/workflow_timing/test_llm_timing.py` | `timestamp` not in the server-check detail |
| `tools/workflow_timing/README.md` | Sources table, `build_timeline.py` row, "Phase lines" |

### Created

None (only the `pr_info/steps/` plan files).

## Steps

1. Detailed INFO log file: shim, gate in `main()`, test fixture, logging docs.
2. Timing tools: JSON phase records, source priority, docs.
