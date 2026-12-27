# MLflow Integration Guide

MLflow integration provides enhanced visibility and analytics for your Claude Code conversations.

## Installation

Install the optional MLflow dependency:

```bash
# With pip (development)
pip install -e ".[mlflow]"

# With uv (development)
uv pip install -e ".[mlflow]"

# From PyPI (when available)
pip install mcp-coder[mlflow]
uv pip install mcp-coder[mlflow]
```

See [Optional Dependencies](optional-dependencies.md) for a full list of available pip extras.

## Configuration

Add MLflow settings to your `config.toml` file:

**Location**: 
- All platforms: `~/.mcp_coder/config.toml`

**Recommended (SQLite backend)**:
```toml
[mlflow]
enabled = true
tracking_uri = "sqlite:///~/mlflow_data/mlflow.db"
experiment_name = "mcp-coder-conversations"
```

**Legacy (Filesystem backend - deprecated)**:
```toml
[mlflow]
enabled = true
tracking_uri = "~/mlflow_data"  # ⚠️ Deprecated as of Feb 2026
experiment_name = "mcp-coder-conversations"
```

### Configuration Options

- `enabled` (boolean): Enable/disable MLflow logging
- `tracking_uri` (string): Where to store MLflow data
  - `"sqlite:///~/mlflow_data/mlflow.db"` - **SQLite database (RECOMMENDED)** (~ is automatically expanded by mcp-coder to home directory) - Better performance, future-proof
  - `"sqlite:////absolute/path/to/mlflow.db"` - SQLite with absolute path
  - `"~/mlflow_data"` - ⚠️ **DEPRECATED** Local file system (MLflow warns this is deprecated as of Feb 2026)
  - `"/absolute/path/to/mlruns"` - ⚠️ **DEPRECATED** Absolute path filesystem
  - `"http://localhost:5000"` - Remote MLflow server
  - **Note**: 
    - SQLite URIs: Use 3 slashes for relative (`sqlite:///`), 4 slashes for absolute (`sqlite:////`)
    - Filesystem paths are automatically converted to proper file URIs but generate deprecation warnings
- `experiment_name` (string): Name for your experiment group (default: "mcp-coder-conversations")
- `artifact_location` (string): Where run artifacts are stored, e.g. `"~/mlflow_data/artifacts"`

### Environment Variables (Higher Priority)

- `MLFLOW_TRACKING_URI`: Override tracking_uri setting
- `MLFLOW_EXPERIMENT_NAME`: Override experiment_name setting
- `MLFLOW_DEFAULT_ARTIFACT_ROOT`: Override artifact_location setting

### Migrating from Filesystem to SQLite

If you're currently using the filesystem backend and want to migrate to SQLite:

**Option 1: Start Fresh (Simplest)**
1. Update your `config.toml` to use SQLite:
   ```toml
   tracking_uri = "sqlite:///~/mlflow_data/mlflow.db"
   ```
2. Your old data remains in `~/mlflow_data/` (safe to delete after verifying new setup works)

**Option 2: Migrate Existing Data**
Use MLflow's official migration tool:
```bash
# Install migration tool
pip install mlflow[migration]

# Migrate data
mlflow db upgrade sqlite:///~/mlflow_data/mlflow.db

# Copy data from filesystem
mlflow experiments restore --from-directory ~/mlflow_data --to-db sqlite:///~/mlflow_data/mlflow.db
```

For detailed migration guidance, see: https://mlflow.org/docs/latest/self-hosting/migrate-from-file-store

## Usage

### Starting the MLflow UI

**Recommended: Use the provided scripts** (automatically reads your `config.toml`):

**Windows:**
```cmd
tools\mlflow\start_mlflow.bat
```

**Linux/macOS:**
```bash
./tools/mlflow/start_mlflow.sh
```

The scripts will:
- Read your tracking URI from `config.toml`
- Create the directory if needed
- Handle platform-specific path formatting
- Start the MLflow UI server

---

**Manual Start (Alternative):**

If you prefer to start MLflow manually:

**SQLite Backend (Recommended):**
```bash
# Linux/macOS
mlflow ui --backend-store-uri sqlite:///~/mlflow_data/mlflow.db

# Windows
mlflow ui --backend-store-uri "sqlite:///C:/Users/YourName/mlflow_data/mlflow.db"
```

**Filesystem Backend (Deprecated):**
```bash
# Linux/macOS - ⚠️ Shows deprecation warning
mlflow ui --backend-store-uri ~/mlflow_data
# Or from the directory
cd ~/mlflow_data
mlflow ui

# Windows - ⚠️ Shows deprecation warning
mlflow ui --backend-store-uri "file:///C:/Users/YourName/mlflow_data"
# Or from the directory
cd %USERPROFILE%\mlflow_data
mlflow ui
```

**Note**: 
- **SQLite is now recommended** - the filesystem backend generates deprecation warnings as of Feb 2026
- The provided scripts (`start_mlflow.sh` / `start_mlflow.bat`) will work with either backend

---

Open http://localhost:5000 in your browser.

### Stopping the MLflow UI

To stop the MLflow UI server, press `Ctrl+C` in the terminal where MLflow is running.

### What Gets Logged

Each LLM call is one step `N` of the run (`0`, `1`, ...).

**Metrics** (logged per step; a metric is left out when its inputs are missing, never logged as zero):
- `prompt_length`
- `duration_ms`, when the provider reports a duration (read from `raw_response["duration_ms"]`)
- `cost_usd`, when the provider reports a cost
- `usage_<key>` for each numeric key of the provider's token usage
- `input_tokens`, `output_tokens`, `cache_tokens` — each only when the provider reports it
- `total_tokens`, `output_input_ratio`, `cache_hit_ratio`, `tokens_per_dollar`, `cost_per_thousand_tokens` — only when all their inputs are present

Claude's `input_tokens` excludes cache tokens, so `total_tokens` is `input_tokens + output_tokens` without cached input.

**Parameters:**
- Step 0 logs `model`, `provider` and `working_directory` as run parameters
- `step_N_all_params.json` holds the per-step fields: `workflow`, `step_name`, `branch_name`, `prompt_length`, `stream_file`, `stream_file_url`, `started_at`, `ended_at` and `status` (plus `model`, `provider`, `working_directory`). It is written before the LLM call (with `started_at` only; `ended_at` and `status` are `null`) and rewritten after it in every outcome — finished, failed or killed. A hard kill of the process leaves only the first write, so such a step has `started_at` and no end.
  - `workflow` — the CLI command name with spaces as `-` (e.g. `implement`, `check-branch-status`)
  - `step_name` — the step within the workflow (e.g. `step_3`, `review_round_2`, `commit_message`); `null` for direct prompts
  - `stream_file` — local path of the Claude NDJSON stream file, written as soon as the stream starts, so it is present for failed and hard-killed Claude steps on the `prompt_llm` path too; `null` for errors before the stream starts (MCP config, settings, CLI not found) and for providers without a stream file
  - `stream_file_url` — on Jenkins, `<BUILD_URL>artifact/<path relative to WORKSPACE>` of the archived stream file, for finished and failed steps; `null` outside Jenkins, when the file is not under `WORKSPACE`, or after a hard kill (only the first write exists then)
  - `started_at`, `ended_at` — when the step started and ended, aware UTC in ISO 8601 (e.g. `2026-12-13T09:00:00.123456+00:00`)
  - `status` — how the step ended: `finished`, `failed` or `killed`; mirrors the MLflow run end status. A `prompt`-command streaming run whose stream had an `error` event still produced a response, so it logs `finished`

**Run tags** (set when a run is created; a resumed session keeps its run's tags):
- `provider`, `workflow`, `repo` (`owner/name` of the `origin` remote), `issue_number` (leading number of the branch), `branch_name`, `mcp_coder_version` — each only when known
- On Jenkins only: `ci.job_name`, `ci.build_number`, `ci.build_url`, `ci.executor` (from `JOB_NAME`, `BUILD_NUMBER`, `BUILD_URL`, `EXECUTOR_NUMBER`)

**Artifacts** (under `conversation_data/`):
- `step_N_prompt.txt` — the prompt text
- `step_N_conversation.json` — full request/response data
- `step_N_all_params.json` — all parameters of the step
- `step_N_tool_trace.json` — tool calls and results, when the step emitted tool events.
  Each streamed `tool_use_start` / `tool_result` carries `ts`, the aware UTC ISO 8601
  time the response assembler received it. The Copilot and langchain blocking paths of
  `prompt_llm` bypass the assembler and have no event times. Claude's trace holds paired
  calls and results: both events carry Claude's `tool_use_id`.

> **Tool results are stored in full and unredacted.** MLflow keeps them in the
> `events` and `tool_trace` of the response and in `step_N_tool_trace.json`. Tool
> output can contain secrets (file contents, command output, environment values).
> The same content also lands in the iCoder session log, in `.mcp-coder/responses/`
> and in the output of `prompt --output-format json`.

**Learn more about MLflow**:
- [MLflow Tracking Documentation](https://mlflow.org/docs/latest/tracking/)
- [MLflow UI Guide](https://mlflow.org/docs/latest/tracking/#tracking-ui)
- [Querying Runs](https://mlflow.org/docs/latest/search-runs/)

## Testing the Integration

### Quick Test

Test MLflow logging with a simple prompt:

```bash
mcp-coder --log-level DEBUG prompt "What is 2+2?"
```

**With MLflow enabled and installed**, you'll see DEBUG logs:
```
DEBUG:mcp_coder.llm.mlflow_logger:MLflow is available
DEBUG:mcp_coder.llm.mlflow_logger:Started MLflow run: <run_id>
DEBUG:mcp_coder.llm.mlflow_logger:Logged X parameters to MLflow
DEBUG:mcp_coder.llm.mlflow_logger:Logged X metrics to MLflow
DEBUG:mcp_coder.llm.mlflow_logger:Ended MLflow run: <run_id>
```

**Note**: If using the filesystem backend (`~/mlflow_data`), you may see a FutureWarning:
```
FutureWarning: The filesystem tracking backend (e.g., './mlruns') is deprecated as of February 2026.
Consider transitioning to a database backend (e.g., 'sqlite:///mlflow.db')
```
This is harmless but indicates you should migrate to SQLite (see "Migrating from Filesystem to SQLite" section above).

**Without MLflow installed**, the command works normally (graceful fallback):
```
DEBUG:mcp_coder.llm.mlflow_logger:MLflow is not installed
```

### Verify in MLflow UI

1. Start the MLflow UI (if not already running):
   ```bash
   # Windows
   tools\mlflow\start_mlflow.bat
   
   # Linux/macOS
   ./tools/mlflow/start_mlflow.sh
   ```

2. Open http://localhost:5000 in your browser

3. Run test commands:
   ```bash
   mcp-coder prompt "Hello Claude, testing MLflow!"
   mcp-coder prompt "Explain MLflow in one sentence"
   ```

4. In the MLflow UI, you should see:
   - New runs in the "mcp-coder-conversations" experiment
   - Metrics: `prompt_length`, `cost_usd`, `usage_input_tokens`, `usage_output_tokens`
   - Parameters: `model`, `provider`, `working_directory`
   - Artifacts: Click on a run → "Artifacts" tab → `conversation_data/` → `step_0_prompt.txt`, `step_0_conversation.json`, `step_0_all_params.json`

### Test Session Continuation

Test that MLflow logs multi-turn conversations:

```bash
# First turn
mcp-coder prompt "What is 2+2?" --store-response

# Continue the conversation
mcp-coder prompt "Now multiply that by 3" --continue-session
```

Both turns should be logged as separate MLflow runs with the same session context.

### Test Without MLflow (Graceful Fallback)

Verify that mcp-coder works without MLflow:

1. Temporarily disable MLflow in `config.toml`:
   ```toml
   [mlflow]
   enabled = false
   ```

2. Run the same test:
   ```bash
   mcp-coder --log-level DEBUG prompt "What is 2+2?"
   ```

3. The command should succeed without any MLflow logging.

4. Re-enable MLflow:
   ```toml
   [mlflow]
   enabled = true
   ```

## Benefits

1. **Visibility**: See all your conversations in one place
2. **Analytics**: Track usage patterns and costs over time
3. **Comparison**: Compare different prompting approaches
4. **Search**: Find specific conversations by content or metadata
5. **History**: Keep long-term conversation history

## Troubleshooting

### MLflow not installed
```
ImportError: No module named 'mlflow'
```
Install with: `pip install -e ".[mlflow]"`

### Permission errors
Ensure the tracking_uri directory is writable:
```bash
mkdir -p /path/to/mlruns
chmod 755 /path/to/mlruns
```

### UI not accessible
Check if port 5000 is available:
```bash
mlflow ui --port 5001
```