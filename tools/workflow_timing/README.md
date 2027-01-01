# Workflow timing analysis

Where the time of headless mcp-coder workflow runs goes, and which logs cover
them. Read-only. Run from the repository root with the project venv, e.g.
`python tools/workflow_timing/llm_time_report.py --days 10`.

Results of earlier runs: `findings_<date>.md` in this folder (baselines to
compare a new run against).

## Sources

| Source | Where | Gives |
|---|---|---|
| Claude Code transcripts | `~/.claude/projects/C--Jenkins-workspace-*/<session>.jsonl` (machine that ran the build) | per-block and per-tool timestamps, thinking/tool-input durations, tokens |
| Jenkins executor builds | mcp-coder's Jenkins config (`mcp-coder verify`) | repo, issue, workflow (display name `<repo> - #<issue> - <workflow> - #<n>`), build duration, archived `logs/**` |
| Jenkins console (`get_console_output`) | the build's console log | phase lines: start/end of each workflow phase (see [Phase lines](#phase-lines)) |
| Archived mcp-coder logs | build artifacts `repo/logs/mcp_coder_<command>_<UTC>_<pid>.jsonl`, one per `mcp-coder` command of an executor build | INFO JSON records, including the phase lines with an aware UTC `timestamp` |
| Archived MCP server logs | build artifacts `repo/logs/mcp_tools_py_*.log` only (not `mcp_coder_*`) | server-side start/end of each check |
| MLflow | DB + artifacts from mcp-coder's MLflow config | which prompts were logged and with which fields; per step `started_at` / `ended_at` / `status` (UTC) in `step_N_all_params.json`; `ts` on streamed tool events |

The MLflow source is read through `mcp_coder.llm.mlflow_reader` (`mlflow_db`,
`mlflow_steps`; read-only), shared with the hub's Build timeline dialog.

MLflow times steps and streamed tool events only for runs logged since these
fields exist; the transcripts stay the source for per-turn timing and for older
runs. `logging_coverage.py` reports the share of steps with times
(`step times set`). MLflow's new times are aware UTC (ISO 8601 with offset),
unlike the naive local times MLflow already holds (`response_data.timestamp`,
the `conversation.timestamp` tag): convert before comparing them.

## Scripts

| Script | Purpose |
|---|---|
| `llm_time_report.py` | **End to end:** extract + analyse → `.ml_flow_analysis/llm_time_report_<date>.md` (per workflow, per repo, checks, outcomes, builds, slowest turns). |
| `build_timeline.py <build>` | **End to end, one build:** LLM turns, workflow phases (from the archived `mcp_coder_*.jsonl` logs, else from the console) with depth and self-time, pipeline time and unexplained gaps (without phase lines: gaps outside the LLM), and server-side check spans from the archived MCP logs. |
| `logging_coverage.py` | **End to end, audit:** per workflow, which prompts reach MLflow and which fields they carry; with `--artifacts`, which builds archived stream files and MCP logs. |
| `extract_llm_timing.py` | Building block: transcripts (+ `--jenkins` join) → `llm_timing_turns/api/tools/builds.csv`. |
| `analyze_llm_timing.py` | Building block: tables from those CSVs (`--group-by`, `--repo`, `--workflow`, `--args-for`, `--outcomes`, `--detail`). With `--args-for pytest` (default), also the pytest split per step: targeted / unit suite / other, with calls per turn. |

```bash
python tools/workflow_timing/llm_time_report.py --days 10          # extract + report
python tools/workflow_timing/build_timeline.py 3758                 # needs a fresh extraction
python tools/workflow_timing/logging_coverage.py --days 10 --artifacts
python tools/workflow_timing/analyze_llm_timing.py --repo mcp_coder --outcomes pylint pytest
```

Outputs go to `.ml_flow_analysis/` (git-ignored).

`extract_llm_timing.py` (also through `llm_time_report.py`) warns once per run on
stderr about what the outputs lack: unreadable transcripts, broken or non-object
lines, and turns whose prompt has no readable timestamp. The warning names the
files, never their content; the exit code stays the same.

`build_timeline.py` warns the same way about lines of the MCP server logs that
start with `{` but are broken or have no usable `asctime`; other lines are plain
text and give no warning. The phases it reads through `src/` (the
`mcp_coder_*.jsonl` logs and the console) still skip broken lines silently.

### Tools CSV columns

`llm_timing_tools.csv`, one row per tool call:

- `session_id`, `turn_id`, `workflow`, `step`, `issue`, `repo`, `build`
- `tool`, `bucket`, `start`, `duration_s`, `queued_s`, `is_error`
- `args` – call arguments of checks and bash, cut at 200 chars
- `result_head` – first 120 chars of a check/bash result
- `test_paths` – pytest only: `True` when `extra_args` holds a relative test
  path (absolute paths run the whole suite)
- `pytest_kind` – pytest only: `targeted` (test paths), `unit_suite` (a
  `not ...` marker filter, no paths, no `-k`) or `other`

`test_paths` and `pytest_kind` are read from the full arguments, not from
`args`, and are `""` on non-pytest rows.

## How time is attributed

Each user prompt in a transcript is a *turn* (one `prompt_llm` call). Every
second of a turn gets exactly one label:

- `cli_startup` – queue entry → prompt (Claude CLI and MCP server start)
- `llm_ttft` – request sent → first output block
- `llm_thinking`, `llm_text`, `llm_toolinput:<bucket>` – block durations
  (`thinkingDurationMs`, `toolInputStreamMs`); `llm_toolinput:write` is the
  model writing `edit_file`/`save_file` content
- `tool:<bucket>` – tool execution (wins over a model block that overlaps it)
- `harness` – nothing of the above (Claude Code between a result and the next request)

mcp-tools-py runs one call at a time (mcp-tools-py #317), so a call issued while another
runs is *queued*: its execution starts at the previous result. The report checks
this assumption ("results out of issue order" must stay 0); `build_timeline.py`
cross-checks against the server-side spans.

Prompts map to `(workflow, step)` in `_llm_timing_common.py` by their opening
text (templates in `src/mcp_coder/prompts/prompts.md`). A new template shows up
as `other/<first words>` until a rule is added. Tools map to buckets there too.

## Phase lines

Every workflow phase (`mcp_coder.workflow_utils.phase_log.log_phase`) logs
two lines:

```
phase=<name> event=start workflow=<w>[ step=<s>]
phase=<name> event=end status=<ok|error|exit> duration_s=<n.n> workflow=<w>[ step=<s>]
```

- Both are INFO, also for `status=error`: a run at OUTPUT log level has none
  in the console. Executor builds also write them to the archived
  `logs/mcp_coder_*.jsonl` files (INFO, whatever the console level).
- `build_timeline.py` reads the phases from those files when the build has
  any, else from the console, never both. Each file is paired on its own and
  the spans are combined afterwards: names such as `ci_wait` or `label`
  repeat across processes. Without phase lines in either source it falls
  back to the gaps between LLM turns.
- `workflow` is the CLI command (spaces → `-`); `unknown` on hub worker
  threads, which do not see the main thread's workflow.
- `step` only where the caller passes it (implement task, review round,
  CI fix attempt).
- Status: `exit` on `SystemExit` / `KeyboardInterrupt`, `error` on any other
  exception or after `phase.fail()`, else `ok`. The parser adds `unfinished`
  for a start without an end (ends at the last phase line): a Jenkins abort on
  Windows kills the process tree without SIGTERM, so no end line is written.
- Decorator-wrapped phases take their status from exceptions only. The
  create-pr phases and create-plan's decorator phases (`prerequisites`,
  `branch`, `pr_info_setup`, `output_validation`) log `status=ok` even when
  the helper returns a failure value (`False`, `(None, err)`, `None`).
  `with` blocks that call `phase.fail()` log `error` on failure: create-plan's
  `plan_commit` and `plan_push`, implement's `prerequisites`.
- An end line without its start starts `duration_s` before the end.

`build_timeline.py` infers nesting from containment (a phase inside a longer
one, start within 0.1 s tolerance). A phase's **self-time** is its interval
minus the union of the phases it contains and the LLM turns overlapping it.
Time before the first and after the last phase line is **pipeline time**
(Jenkins checkout, venv, start-up, archiving); holes between phases and LLM
turns are **unexplained**. The summary line adds pipeline time, phase
self-time, LLM turns and unexplained time up to the build duration.

The phase-line parser and the timeline maths (pairing, nesting, self-time,
pipeline time and holes, file-vs-console choice) live in
`mcp_coder.jenkins_operations.phase_timeline`, shared with the hub's Build
timeline dialog. `build_timeline.py` keeps the labels, the `--min-gap` filter
and the LLM-turn and server-log parts.

Console only: asctime is local time without zone, so when the phases come
from the console, run `build_timeline.py` in the executor's time zone. The
files' `timestamp` is aware UTC.

## Limits

- Transcripts only exist on the machine that ran the session.
- The Jenkins join needs the build display-name convention above, and the
  turn's branch to start with the issue number.
- Text-first responses: time-to-first-token is counted as `llm_text`.
- Subagent (`Task`) sessions count as one tool call of the parent.
- `--jenkins-limit` above ~1500 builds times out (`allBuilds` query).
