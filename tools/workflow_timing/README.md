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
| Archived MCP server logs | build artifacts `repo/logs/mcp_tools_py_*.log` | server-side start/end of each check |
| MLflow | DB + artifacts from mcp-coder's MLflow config | which prompts were logged and with which fields (coverage audit only) |

MLflow is not a timing source: its events carry no timestamps (see `logging_coverage.py`).

## Scripts

| Script | Purpose |
|---|---|
| `llm_time_report.py` | **End to end:** extract + analyse → `.ml_flow_analysis/llm_time_report_<date>.md` (per workflow, per repo, checks, outcomes, builds, slowest turns). |
| `build_timeline.py <build>` | **End to end, one build:** LLM turns, gaps outside the LLM, and server-side check spans from the archived MCP logs. |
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

## Limits

- Transcripts only exist on the machine that ran the session.
- The Jenkins join needs the build display-name convention above, and the
  turn's branch to start with the issue number.
- Text-first responses: time-to-first-token is counted as `llm_text`.
- Subagent (`Task`) sessions count as one tool call of the parent.
- `--jenkins-limit` above ~1500 builds times out (`allBuilds` query).
