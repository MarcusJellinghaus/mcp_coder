# MLflow analysis tools

Helper scripts for inspecting and analysing the MLflow conversation artifacts
that mcp-coder logs for each Claude Code / LLM session. They run against the
**local** MLflow SQLite DB + on-disk artifacts (auto-detected from config) and
are **read-only**.

Run them from the repository root, e.g. `python tools/mlflow/inspect_mlflow_run.py <run_id>`.

## Scope: headless runs vs interactive sessions

mcp-coder drives Claude Code in two very different ways, and **these tools only
see the first one:**

| | Headless workflow runs | Interactive sessions |
|---|---|---|
| Example | `mcp-coder` implement/review workflows | iCoder TUI, `claude` in a terminal |
| Tools exposed | **MCP toolset only** (+ ToolSearch), via `--mcp-config --strict-mcp-config`; native **`Bash` is never exposed** | full tool set incl. **`Bash`**, native file tools, etc. |
| Permission model | `permissionMode: default`, no human → non-allow-listed calls are **auto-denied** | human present → non-allow-listed calls **prompt for approval** |
| Logged to | **MLflow** artifacts (`conversation_data/`) | Claude Code transcripts: `~/.claude/projects/<project>/*.jsonl` |
| Analysed by | **these tools** | not yet — see below |

**Consequence:** every permission event these tools report is an **MCP allow-list
gap**. There are **zero Bash approvals** in the data — not because Bash is always
approved, but because Bash is never offered to headless runs. Any question about
bash-approval behaviour must come from the interactive transcripts instead.

## Analysing interactive sessions

`extract_permission_events.py --source interactive` covers the interactive half.
It reads Claude Code's own transcripts under
`~/.claude/projects/<sanitised-project>/*.jsonl` (one file per session; *not*
MLflow), emits every `tool_use` call in the same event schema (with
`source: interactive`), and prints an interactive-specific summary. The output
file is the same `permission_events.jsonl`, so `analyze_permission_events.py`
consumes it too — run to a separate `--output` dir if you want to keep both
source datasets.

```bash
python tools/mlflow/extract_permission_events.py --source interactive
python tools/mlflow/extract_permission_events.py --source interactive --project-dir /path/to/repo
```

Each event carries a few interactive-only fields:

- `outcome` — `executed` / `denied_by_user` / `interrupted` / `error`. A user
  rejection is detected by the marker
  `"The user doesn't want to proceed with this tool use"` in the result.
- `was_allowlisted` — is the call pre-authorised by `.claude/settings*.json`
  `permissions.allow`? `True`/`False` for `mcp__*` tools and `Bash` (matched
  against `Bash(prefix:*)` / `Bash(exact)` rules); `None` for other native tools.
- `bash_verb` — first token of a Bash command, for grouping (`gh`, `git`, ...).
- `result_chars` — length of the result text; for a list, the summed length of
  its `text` blocks. Other blocks (e.g. `image`, `tool_reference`) count as 0,
  so the summary's size table understates tools that return images. 0 for
  `empty` / `other`; `None` when no result arrived.
- `result_format` — `string`, `list:<sorted block types>` (e.g.
  `list:image,text`; `unknown` for a block without a type), `empty` (no / `null`
  content or empty list), `other`; `None` when no result arrived.

The summary's **"executed but NOT allow-listed"** list ≈ *what a human had to
approve* — the interactive counterpart of the headless `permission_denials`.
The summary also shows a per-tool result-size table (calls, total, median, p90,
max; top 15 by total) and a count per `result_format`, to see which tools fill
the context.

Transcripts, transcript lines and `.claude/settings*.json` files that can't be
used (unreadable, invalid JSON, not a JSON object, `permissions` or `allow` of
the wrong type) are left out and reported in one warning per run on stderr, with
counts, reasons and file names; the exit code does not change:

```
Warning: 2 line(s) left out (invalid JSON: 2) in a.jsonl, b.jsonl
```

Caveats: **approvals are implicit** (an executed call was permitted, but the
transcript doesn't say whether it was auto-allowed or manually clicked); Bash
matching is approximate (it doesn't split `&&`/`|` the way Claude Code does).
For an exact record, a `PreToolUse` hook logging `{tool, input, decision}` per
call would be the clean prospective source.

## Server

| Script | Purpose |
|--------|---------|
| `start_mlflow.sh` / `start_mlflow.bat` | Start the local MLflow tracking server (uses `get_mlflow_config.py` for the tracking URI). |
| `get_mlflow_config.py` | Print the configured MLflow tracking URI. |

## Inspect / search

| Script | Purpose |
|--------|---------|
| `get_recent_mlflow_runs.py` | List recent runs (newest first). |
| `get_latest_mlflow_db_entries.py` | List the most recent runs, optionally filtered with `--experiment`: step count, first prompt, last response, activity per step. For one run, use `inspect_mlflow_run.py`. |
| `inspect_mlflow_run.py` | The single-run lookup (prefix; ambiguous or deleted-only prefixes are reported), all tags, per-step sources and tool trace (`--step`, `--filter`, `--show-content`). |
| `search_mlflow_artifacts.py` | Full-text search across artifacts by field (prompt / tools / ...). |

## Where the tools read conversation data

Each step's messages come from the first of these sources that holds them:

1. `raw_response["messages"]` — runs logged before #1014.
2. `raw_response["stream_file"]` — the NDJSON stream Claude Code wrote.
3. `raw_response["tool_trace"]` — tool calls and results, turned into
   `tool_use` / `tool_result` messages.

Every source checked gets one status, so an empty result says why it is empty:
`found`, `also present` (exists, but an earlier source was used), `missing`,
`unreadable` (the stream file exists but can't be read), `empty` or
`unsupported shape (<kind>)`. Single-run commands print the statuses per step;
multi-run scans print one summary of counts.

Files and stream lines that exist but can't be used (unreadable, invalid JSON,
not a JSON object) are left out and reported in one warning per run on stderr,
with counts, reasons and file names; the exit code does not change:

```
Warning: 2 file(s) left out (invalid JSON: 2) in step_1_all_params.json, step_2_conversation.json
```

- `stream_file` exists only on the machine that ran the session. A relative
  path is not resolved; it is reported as `missing`.
- Unsupported shapes: langchain-serialised `messages` and Copilot JSONL.
- Copilot workflow runs show no tool activity.
- langchain's blocking `tool_trace` is cumulative over a resumed session: step
  N repeats the calls of earlier steps. It is shown as stored, without
  de-duplication.
- Empty (`""`) langchain tool results are kept as stored.
- Tool calls without a result are written with `"tool_result": null`
  (`extract_mlflow_tool_calls.py`).

### Failed steps

A step with a prompt but no conversation artifact is reported
(`conversation artifact missing (step failed?)`).

Claude steps on the `prompt_llm` path record `stream_file` in
`step_N_all_params.json` as soon as the stream starts, so their stream is read
(and its tool trace shown) even when the step failed or was killed; a file
that is gone shows as `stream_file: missing (<path>)`. Errors before the
stream started, and the streaming `mcp-coder prompt` command when MCP is
unavailable, still leave nothing behind.

## Datasets

These build reusable datasets (JSONL + CSV) across *all* runs.

| Script | Purpose |
|--------|---------|
| `extract_mlflow_tool_calls.py` | Harvest tool-call samples (`--unique`, `--run`, `--limit`). |
| `extract_permission_events.py` | Harvest permission / tool-use events → `permission_events.jsonl` + `.csv`. `--source headless` (MLflow, default) or `--source interactive` (transcripts, see below). |
| `analyze_permission_events.py` | Analyse that dataset (no DB needed). |

Default output dir for the dataset scripts is `.ml_flow_analysis/` (git-ignored).

### Permission-event workflow

```bash
# 1. Harvest denial events from every run into .ml_flow_analysis/
python tools/mlflow/extract_permission_events.py

# 2. Analyse the harvested dataset
python tools/mlflow/analyze_permission_events.py
python tools/mlflow/analyze_permission_events.py --group-by branch_name
```

The headless harvest takes a step's denials from
`raw_response["permission_denials"]` whenever that key is present — an empty
list means none, even if the stream's `result` message lists some. Without the
key it reads the `result` message of the `messages` / `stream_file` source.
Denials are never taken from `tool_trace`, so a step found only there yields
events only when `raw_response` has the key; its available tools and MCP
servers then come from `raw_response["system"]`.

`analyze_permission_events.py` analyses **denials only** — headless events are
denials by construction; from interactive datasets it keeps `denied_by_user`
events and reports how many others it skipped. Each denial is classified by
**cause**:

- `allowlist_gap` — the tool was connected/available (`was_available`) but not on
  `permissions.allow`; a genuine config gap.
- `naming_mismatch` — the model used a legacy `mcp__<server>__*` name whose
  current `mcp__mcp-<server>__*` form IS connected (per the run's `mcp_servers`
  list; prefix heuristic as fallback for older datasets).
- `not_connected` — the server isn't connected and isn't a legacy rename.
- `user_rejection` — interactive event a human explicitly rejected.

It also quantifies wasted retry loops (`retried_same`, `retry_count`) and the
step cost/turns spent on them, and clusters events by tool, mcp_server,
category, branch and day.

## Duration analysis and log coverage

Each step carries `started_at`, `ended_at` and `status` in
`step_N_all_params.json`, and each streamed tool event in `tool_trace` a `ts`
(UTC). `inspect_mlflow_run.py` shows them in local time: a `Time:` line per
step, and a `Tool times:` block with a duration where a stamped result pairs
with its call. Runs logged before these fields existed have neither and show
`unknown`. The Copilot and langchain blocking paths log no tool event times.

`parse_ts`, `tool_timings` and `artifact_dir` live in
`mcp_coder.llm.mlflow_reader` (read-only, raw `sqlite3`), which these tools
import. The hub's Build timeline dialog reads the same module, so it shows the
same step and tool times.

Time analysis (per workflow, per build) and the audit of which logs cover a run
live in `tools/workflow_timing/`; they read Claude Code transcripts, Jenkins
builds and the archived MCP server logs.

## Limitations

The actual allow-list passed to the CLI (`--settings` → `permissions.allow`) is
not logged in the artifacts, so a denial tells us a tool *was* denied but not
definitively which list it was missing from (tracked in #1057).
