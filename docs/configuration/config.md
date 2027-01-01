# Configuration Guide

Complete configuration documentation for MCP Coder, covering user configuration files, environment variables, platform-specific setup, and troubleshooting.

## Quick Reference

| Topic | Location |
| ------- | ---------- |
| **User Config** | `~/.mcp_coder/config.toml` (Linux/macOS)<br>`%USERPROFILE%\.mcp_coder\config.toml` (Windows) |
| **Environment Variables** | `JENKINS_URL`, `JENKINS_USER`, `JENKINS_TOKEN` |
| **LLM Provider** | `[llm]` section in `config.toml` |
| **MCP Config** | `[mcp]` section in `config.toml` |
| **MLflow Logging** | `[mlflow]` section in `config.toml`, see [MLflow integration](mlflow-integration.md) |
| **Check your config** | `mcp-coder verify` reports unknown keys, with a "did you mean" hint (e.g. `provider` instead of `default_provider`); also unknown `[tool.mcp-coder]` keys, see [Project config](project-config.md) |
| **Repository Setup** | [Repository Setup Guide](../repository-setup/README.md) |
| **CLI Commands** | [CLI Reference](../cli-reference.md) |

## Configuration Systems

MCP Coder reads two configuration systems:

| File | Scope | Module | Contents |
|------|-------|--------|----------|
| `config.toml` | Per-user | `utils/user_config.py` | API tokens, Jenkins credentials, coordinator settings, LLM provider |
| `pyproject.toml` / `mcp-coder.toml` | Per-project | — | `[tool.mcp-coder]` keys: see [Project config](project-config.md) |

With the Python toolkit (`mcp-tools-py`), the formatter itself is selected by `[tool.mcp-tools-py] formatter` (or `[tool.ruff.format]` / `[tool.black]` detection), read by mcp-tools-py, not mcp-coder — see [Python Setup](../repository-setup/python.md#key-sections). Other toolkits format through their own `format` action ([toolkits](toolkits.md)).

**Priority:** Environment variables > `config.toml` values. The project config reads no environment variables.

`config.toml` lives in the user's home directory and is never committed to git.
The project config files live in the repo root and are committed to git.

## Configuration File Locations

### Windows

```
%USERPROFILE%\.mcp_coder\config.toml
```

Example: `C:\Users\YourName\.mcp_coder\config.toml`

### Linux / macOS / Containers

```
~/.mcp_coder/config.toml
```

Example: `/home/username/.mcp_coder/config.toml`

## Auto-Creation

On first run of any command requiring configuration, MCP Coder will automatically create the config directory and a template file. You'll see:

```bash
$ mcp-coder coordinator --repo mcp_coder --dry-run
Created default config file at ~/.mcp_coder/config.toml
Please update it with your Jenkins and repository information.
```

## Configuration Template

The auto-created template includes all sections with example values:

```toml
# MCP Coder Configuration
# Update with your actual credentials and repository information

# [llm]
# Default LLM provider: "claude" (default), "copilot", or "langchain"
# default_provider = "copilot"

# [mcp]
# Default MCP config file path (relative to --project-dir or absolute)
# Leave unset to use the file for your system (.mcp.macos.json / .mcp.linux.json, else .mcp.json)
# Environment variable (higher priority): MCP_CODER_MCP_CONFIG
# default_config_path = ".mcp.json"

[github]
# GitHub authentication
# Environment variable (higher priority): GITHUB_TOKEN
token = "ghp_your_github_personal_access_token_here"
# Extra logins whose PR/issue comments are trusted, besides repo
# owners, members and collaborators (e.g. a CI machine user)
# List GitHub App bots as "<slug>[bot]"; a bare name trusts a user account
# List bots that open PRs (e.g. "dependabot[bot]") so the hub assesses them
# Also decides issue-body trust and bot dispatch, not only PR display
# trusted_commenters = ["your-ci-user"]
# GitHub traffic log (read by mcp-workspace; opt-in, only `true` enables it)
# traffic_log = true
# traffic_log_dir = "~/.mcp_coder/logs/github_traffic"

[jenkins]
# Jenkins server configuration
# Environment variables (higher priority): JENKINS_URL, JENKINS_USER, JENKINS_TOKEN
server_url = "https://jenkins.example.com:8080"
username = "your-jenkins-username"
api_token = "your-jenkins-api-token"
test_job = "Tests/mcp-coder-simple-test"  # Job for integration tests
test_job_coordination = "Tests/mcp-coder-coordinator-test"  # Job for coordinator tests

# Coordinator test repositories
# Add your repositories here following this pattern

[coordinator.repos.mcp_coder]
repo_url = "https://github.com/your-org/mcp_coder.git"
executor_job_path = "Tests/mcp-coder-coordinator-test"
github_credentials_id = "github-general-pat"
# executor_os: "windows" or "linux" (default: "linux", case-insensitive)
# Use "windows" for Windows Jenkins executors, "linux" for Linux/container executors
executor_os = "linux"
update_issue_labels = true
post_issue_comments = true
# Optional, default: false; read where the workflows run (the Jenkins executor):
# auto_review_plan = true  # a bot reviews the plan (status-14)
# auto_review_implementation = true  # a bot reviews the implementation (status-17)
# auto_merge = true  # squash-merge the PR once CI passes on its HEAD
# Optional, default: false; read where the coordinator or hub and define-labels run.
# If those are different machines, set it in both config files:
# issue_conversation = true  # /analyse and /analyse_auto GitHub commands

[coordinator.repos.mcp_workspace]
repo_url = "https://github.com/your-org/mcp-workspace.git"
executor_job_path = "Tests/mcp-workspace-coordinator-test"
github_credentials_id = "github-general-pat"
executor_os = "linux"
update_issue_labels = true
post_issue_comments = true

# Example Windows executor configuration:
# [coordinator.repos.windows_project]
# repo_url = "https://github.com/your-org/windows-app.git"
# executor_job_path = "Windows/Executor/Test"
# github_credentials_id = "github-general-pat"
# executor_os = "windows"
# update_issue_labels = true
# post_issue_comments = true

# Add more repositories as needed:
# [coordinator.repos.your_repo_name]
# repo_url = "https://github.com/your-org/your_repo.git"
# executor_job_path = "Tests/your-repo-coordinator-test"
# github_credentials_id = "github-credentials-id"
# executor_os = "linux"
# update_issue_labels = false  # default true: set false to stop status labels advancing
# post_issue_comments = false  # default true: set false to stop failure comments

# [epic_run]
# Settings for the /epic_run skill (read via `mcp-coder config get`)
# lanes = 2
# merge = "ask"

[vscodeclaude]
# VSCodeClaude session configuration
# workspace_base = "C:/path/to/vscodeclaude/workspaces"
# max_sessions = 3
# extra_mcp_config = "~/.claude.json"  # interactive sessions only; extra MCP servers
```

## Configuration Sections

### [github]

GitHub authentication, comment-trust and traffic-log settings.

| Field | Type | Description |
| ------- | ------ | ------------- |
| `token` | string | GitHub personal access token. Env override: `GITHUB_TOKEN` |
| `test_repo_url` | string | Repository used by GitHub integration tests. Env override: `GITHUB_TEST_REPO_URL` |
| `trusted_commenters` | list of strings | Extra logins whose PR/issue comments are trusted, besides repo owners, members and collaborators (e.g. a CI machine user). List GitHub App bots as `<slug>[bot]`, e.g. `github-advanced-security[bot]` for code scanning. A bare name such as `github-advanced-security` trusts a user account of that name. List bots that open PRs (e.g. `dependabot[bot]`) so the hub assesses their PRs; otherwise their PR rows are dark red and offer no Merge. Matching is case-insensitive. Not only PR display: the list also decides issue-body trust for authors and editors, including bots and machine users, and with it whether a bot-authored issue at a `bot_pickup` status is dispatched; see [Issue body trust](../repository-setup/github.md#issue-body-trust) and [mcp-workspace GitHub configuration](https://github.com/MarcusJellinghaus/mcp-workspace#github-configuration) |
| `traffic_log` | boolean | Opt-in log of GitHub API requests. Only boolean `true` enables it |
| `traffic_log_dir` | string | Directory for the traffic log. Default: `~/.mcp_coder/logs/github_traffic/`. One file per day: `github_requests_YYYY-MM-DD.log` |

`trusted_commenters`, `traffic_log` and `traffic_log_dir` have no environment-variable override; they are read from the config file only.

The traffic-log keys are read by mcp-workspace, not by mcp-coder. A process reads them once, but after a config that could not be read it tries again ([mcp-workspace#542](https://github.com/MarcusJellinghaus/mcp-workspace/issues/542)). For the line format see [mcp-workspace GitHub traffic log](https://github.com/MarcusJellinghaus/mcp-workspace#github-traffic-log).

**Example:**

```toml
[github]
token = "ghp_your_github_personal_access_token_here"
trusted_commenters = ["your-ci-user", "github-advanced-security[bot]"]
# traffic_log = true
# traffic_log_dir = "~/.mcp_coder/logs/github_traffic"
```

### [coordinator]

Coordinator-specific settings for GitHub API caching and Jenkins dispatch.

| Field | Type | Description | Required | Default |
|-------|------|-------------|----------|----------|
| `cache_refresh_minutes` | integer | Minutes before GitHub API cache expires | No | 1440 (24 hours) |
| `dispatch_delay_seconds` | integer | Seconds to wait after starting a build, before the next dispatch; must exceed the Jenkins quiet period (5 s default) | No | 15 |
| `executor_capacity` | integer | Executor agents available to the bots (server-level). Shown by the hub and `/epic_run`; decides when the hub treats the executors as all busy (busy ≥ capacity); does not change the coordinator's capacity gate | No | unset (unknown) |

A non-integer `cache_refresh_minutes` ends the coordinator run with exit 1; a value ≤ 0 logs a warning and 1440 is used.

A non-integer `dispatch_delay_seconds` is a config error (exit 1); a value ≤ 0 logs a warning and 15 is used. Why the delay exists: [Jenkins Setup → Executor Capacity Gate](../repository-setup/jenkins.md#executor-capacity-gate).

A non-integer `executor_capacity` is a config error (exit 1); a value ≤ 0 logs a warning and is treated as unset.

`executor_capacity` also decides when the hub treats the executors as all busy — for a row's wait reason and the launch bot's waiting warning: all busy = busy ≥ capacity. Set it to get those right; unset, all busy is busy ≥ the server's online total (built-in node included), which in practice is not reached. It still does not change the coordinator's capacity gate. With agents offline, capacity can exceed the online executors and all busy may not be reached.

#### Configuration Examples

**Default Configuration (24-hour refresh):**

```toml
[coordinator]
cache_refresh_minutes = 1440  # 24 hours (default)
dispatch_delay_seconds = 15  # default
# executor_capacity = 4  # optional; unset = unknown
```

**Active Development (1-hour refresh):**

```toml
[coordinator]
cache_refresh_minutes = 60  # 1 hour - for repositories with frequent changes
```

**Conservative Refresh (48-hour refresh):**

```toml
[coordinator]
cache_refresh_minutes = 2880  # 48 hours - for stable repositories
```

**Custom Refresh (6-hour refresh):**

```toml
[coordinator]
cache_refresh_minutes = 360  # 6 hours - balanced approach
```

#### Recommended Values by Use Case

| Use Case | Recommended Value | Rationale |
| ---------- | ------------------ | ----------- |
| **Active Development** | `60` (1 hour) | Frequent issue updates, labels, assignments |
| **Regular Development** | `1440` (24 hours) | Default balance of freshness and performance |
| **Stable Projects** | `2880` (48 hours) | Minimal changes, maximize cache benefits |
| **CI/CD Pipelines** | `360` (6 hours) | Automated runs need reasonably fresh data |
| **Demo Environments** | `4320` (72 hours) | Infrequent changes, optimize for performance |

#### Cache Behavior

- GitHub API calls are cached to reduce API rate limiting
- Issues are fetched incrementally using `since` parameter
- Cache files are stored per repository in `~/.mcp_coder/cache/`
- Duplicate issue protection within 1-minute window
- Automatic cache invalidation after configured minutes
- Cache bypass available with `--force-refresh` flag

#### Performance Benefits

- Reduces GitHub API calls by 70-90% for subsequent runs
- Faster coordinator execution on large repositories
- Respects GitHub API rate limits
- Enables frequent coordinator runs without API exhaustion
- Particularly effective for repositories with 100+ issues

### [epic_run]

Settings for the `/epic_run` skill, read through `mcp-coder config get`.

| Field | Type | Description | Required | Default |
|-------|------|-------------|----------|---------|
| `lanes` | integer | Parallel `issue_analyse_supervisor` lanes | No | 2 |
| `merge` | string | `"ask"`, `"on"` or `"off"`: whether a run merges its sub-issues' PRs through `gh-tool merge-pr`; `"ask"` asks once at the start of the run | No | `"ask"` |

A non-integer `lanes` is a config error (exit 1); a value ≤ 0 logs a warning and 2 is used. `merge` values are exact lowercase strings: any other string logs a warning and `"ask"` is used; `merge = true` (a TOML boolean) is a type error (exit 1).

`merge` is independent of `[coordinator.repos.*] auto_merge`, which is the bot's own merge inside `create-pr` / `fix-ci` (see [Auto-merge](#auto-merge)).

```toml
[epic_run]
lanes = 2      # default
merge = "ask"  # default; "on" or "off" to skip the question
```

### config get

`mcp-coder config get [SECTION[.KEY]] [--json]` prints the effective value of an allowlist of keys, for skills that cannot read `config.toml`. Readable keys:

- `coordinator.executor_capacity`
- `coordinator.cache_refresh_minutes`
- `coordinator.dispatch_delay_seconds`
- `epic_run.lanes`
- `epic_run.merge`

Any other key, credentials included, exits 2.

| Form | Example | Output |
|------|---------|--------|
| One key | `mcp-coder config get epic_run.lanes` | `2` |
| A section, or no argument (all readable keys) | `mcp-coder config get epic_run` | `epic_run.lanes = 2`, one line per key |
| `--json` (with any of the above) | `mcp-coder config get epic_run --json` | `{"epic_run.lanes": {"value": 2, "source": "default"}, ...}` |

- An unset value without a default (`executor_capacity`) prints an empty line, `key = `, or `null` in JSON.
- `source` is `config` (from `config.toml`), `env` (from an environment variable) or `default`.
- An invalid value falls back to its default: `source` is `default`, a warning goes to stderr, and the JSON entry gets a `warning` with the same text.
- Matching is by dotted segments: `epic_run` selects `epic_run.lanes` and `epic_run.merge`; `epic` selects nothing.

Exit codes:

| Code | Meaning |
|------|---------|
| 0 | Values printed, also when a value fell back to its default with a warning (out of range, unknown `merge` mode, or a wrong TOML type in the section / all-keys forms) |
| 1 | `config.toml` cannot be parsed (every form), or a wrong TOML type in the one-key form, with or without `--json` |
| 2 | `<arg>: not readable via config get` — the key or section has no readable keys |

Exit 2 is also argparse's usage error, and what an older `mcp-coder` without the `config` command returns (`invalid choice: 'config'`). Callers that need to tell these apart must match the message text `not readable via config get`, not the exit code alone.

### [vscodeclaude]

Settings for vscodeclaude sessions started by the hub. Details: [Coordinator VSCodeClaude](../coordinator-vscodeclaude.md).

| Field | Type | Description |
|-------|------|-------------|
| `workspace_base` | string | Folder in which session folders are created. Required. |
| `max_sessions` | integer | Maximum number of concurrent sessions. Default 3. |
| `extra_mcp_config` | string | Optional. A second MCP config file passed to interactive `claude` launches of vscodeclaude sessions, after the repo's MCP file and before `--strict-mcp-config`. `~` and env vars are expanded; the result must be absolute. Recommended: `~/.claude.json` (reuses your user-scope servers). Not passed to headless steps or to sessions on an untrusted issue body. Read at session start; a missing or malformed file, or a server name also defined in the repo MCP file, stops the session with an error. |

### [mcp]

Configures the default MCP (Model Context Protocol) configuration file path. When set, the `--mcp-config` CLI flag becomes optional.

Platform-specific MCP config files are named by convention `.mcp.linux.json` and `.mcp.macos.json`; Windows uses `.mcp.json`.

| Field | Type | Description | Required | Default |
|-------|------|-------------|----------|---------|
| `default_config_path` | string | Path to MCP config file (relative to `--project-dir` or absolute) | No | None |

**Resolution priority:** CLI `--mcp-config` arg > `MCP_CODER_MCP_CONFIG` env var > `[mcp] default_config_path` config > the platform file (`.mcp.macos.json` on macOS, `.mcp.linux.json` on Linux), if it exists > `.mcp.json`

A platform file that exists is used even if it is broken: `verify` reports it as an error, and there is no fallback to `.mcp.json`.

**Relative path resolution (uniform across all four sources):**

- Absolute path → used as-is.
- Relative path → resolved against `--project-dir`.
- When `--project-dir` is not provided → relative paths fall back to CWD.

**Error behavior:**

- **CLI arg** (`--mcp-config`): strict — raises `FileNotFoundError` if file not found
- **Env var / config**: lenient — logs warning with source, falls back to auto-detect

**Example:**

The same relative path works from any working directory when `--project-dir` is set:

```bash
# Resolves to <repo>/.mcp.json regardless of CWD
mcp-coder implement --project-dir /workspace/repo --mcp-config .mcp.json
```

```toml
[mcp]
# Default MCP config file path (relative to --project-dir or absolute)
# Environment variable (higher priority): MCP_CODER_MCP_CONFIG
default_config_path = ".mcp.json"
```

Setting `default_config_path` overrides the per-system choice. Leave `default_config_path` unset to get the file for your system.

**Known limitation (Copilot):** Copilot always reads `.mcp.json`, whatever `mcp-coder` picks. On macOS and Linux, `verify` then checks the platform file while Copilot itself reads `.mcp.json`.

### [claude]

Configures the default Claude Code settings file forwarded to Claude via its
`--settings` flag. The settings file (`.claude/settings.local.json` or
`.claude/settings.json`) controls Claude Code permissions,
`enabledMcpjsonServers`, hooks, env, model, output style, and the rest of the
Claude Code settings schema. Pinning the file prevents Claude from picking
the wrong file via cwd-based discovery when the subprocess runs outside the
project directory. The pinned file merges with the settings Claude discovers
from its cwd: it adds, it doesn't replace.

| Field | Type | Description | Required | Default |
|-------|------|-------------|----------|---------|
| `default_settings_path` | string | Path to Claude Code settings file (relative to `--project-dir` or absolute) | No | None |

**Resolution priority:** CLI `--settings` arg > `MCP_CODER_CLAUDE_SETTINGS` env var > `[claude] default_settings_path` config > auto-detect `<project_dir>/.claude/settings.local.json` > auto-detect `<project_dir>/.claude/settings.json` > none (fall through to Claude's cwd-based discovery)

**Relative path resolution** mirrors `--mcp-config`: absolute paths are used as-is; relative paths resolve against `--project-dir`, falling back to CWD when `--project-dir` is not provided.

**Error behavior:**

- **CLI arg** (`--settings`): strict — raises `FileNotFoundError` if file not found
- **Env var / config**: lenient — logs warning with source, falls back to auto-detect

**Example:**

The same relative path works from any working directory when `--project-dir` is set:

```bash
# Resolves to <repo>/.claude/settings.local.json regardless of CWD
mcp-coder implement --project-dir /workspace/repo --settings .claude/settings.local.json
```

```toml
[claude]
# Default Claude Code settings file (relative to --project-dir or absolute)
# Environment variable (higher priority): MCP_CODER_CLAUDE_SETTINGS
default_settings_path = ".claude/settings.local.json"
```

### [llm]

Selects the LLM provider. Defaults to `"claude"` when omitted.

Resolution order (highest priority first): the `--llm-method` CLI flag, the `MCP_CODER_LLM_PROVIDER` environment variable, `[llm] default_provider` in config, then the `"claude"` default.

| Field | Type | Description | Required | Default |
|-------|------|-------------|----------|---------|
| `default_provider` | string | LLM provider: `"claude"`, `"copilot"`, or `"langchain"` | No | `"claude"` |

**Example — use Claude (default, no change needed):**

```toml
[llm]
default_provider = "claude"
```

**Example — use Copilot CLI:**

```toml
[llm]
default_provider = "copilot"
```

**Example — use LangChain:**

```toml
[llm]
default_provider = "langchain"
```

**Ad-hoc provider selection:** Any command with `--llm-method` supports all providers without changing config:

```bash
mcp-coder prompt "Your prompt" --llm-method copilot
mcp-coder implement --llm-method copilot
```

### [llm.langchain]

LangChain backend configuration. Required when `[llm] default_provider = "langchain"`.

Install the extra dependency first:

```bash
pip install 'mcp-coder[langchain]'
```

See [`optional-dependencies.md`](./optional-dependencies.md) for per-provider
extras (smaller footprints if you only need one backend).

| Field | Type | Description | Required |
| ------- | ------ | ------------- | ---------- |
| `backend` | string | LangChain backend: `"openai"`, `"gemini"`, `"anthropic"`, or `"ollama"` | Yes |
| `model` | string | Model name (e.g. `"gpt-4o"`, `"gemini-1.5-pro"`). Doubles as `azure_deployment` for Azure | Yes |
| `api_key` | string | API key (env var takes priority — see below) | Yes for `openai`/Azure/`gemini`/`anthropic`, here or via env var; optional for `ollama` |
| `base_url` | string | Base URL of the server (`azure_endpoint` in Azure mode) | Yes in Azure mode, here or via `AZURE_OPENAI_ENDPOINT`; optional otherwise |
| `api_version` | string | Azure API version (e.g. `"2024-02-01"`). When set, uses `AzureChatOpenAI` | Yes for Azure only — omit for every other setup |

A missing `api_key` (with no matching env var) and a missing Azure `base_url`
are **errors**: `mcp-coder verify` exits 1 naming the field, and the run fails
before the request is sent. See
[Which fields apply to which setup](#which-fields-apply-to-which-setup) for the
per-backend breakdown.

> ⚠️ **Renamed:** `endpoint` is now `base_url`. The old name no longer works —
> it is rejected as an unknown key. Migration:
>
> - config: `endpoint = "..."` → `base_url = "..."`
> - env var: `MCP_CODER_LLM_LANGCHAIN_ENDPOINT` → `MCP_CODER_LLM_LANGCHAIN_BASE_URL`

> ⚠️ `base_url` must be the **base URL only** (e.g. `https://your-host/v1`) with
> **no** `/chat/completions` — mcp-coder appends that itself. A full request path
> produces a doubled path and a `404 - {'detail': 'Not Found'}`.

#### Which fields apply to which setup

| Setup | `base_url` | `api_version` | `model` | `api_key` |
|---|---|---|---|---|
| Plain OpenAI | omit | omit | model name | required (key / env) |
| OpenAI-compatible relay (LiteLLM, vLLM) | `https://host/v1` | **omit** | relay alias | required (key / env) |
| Azure OpenAI | `https://res.openai.azure.com/` | required | deployment | key / env |
| Gemini / Anthropic | ignored | ignored | model name | key / env |
| Ollama | optional (host) | ignored | model name | optional |

Azure is not a separate backend — it is a **mode** of `backend = "openai"`,
entered by setting `api_version`. `mcp-coder verify` checks the configuration
against this table and reports every missing, ignored or conflicting field.

When something goes wrong, see
[LangChain provider: symptom → cause](#langchain-provider-symptom--cause).

**Example — OpenAI GPT-4o:**

```toml
[llm]
default_provider = "langchain"

[llm.langchain]
backend  = "openai"
model    = "gpt-4o"
api_key  = "sk-..."       # or set OPENAI_API_KEY env var
```

**Example — OpenAI-compatible relay:**

```toml
[llm.langchain]
backend  = "openai"
model    = "llama3"
base_url = "https://your-host/v1"   # base URL only — NO /chat/completions
api_key  = "..."                    # or OPENAI_API_KEY env var
```

> ⚠️ Do **not** set `api_version` for a non-Azure server — it switches the
> client to Azure mode and then requires `base_url` (or `AZURE_OPENAI_ENDPOINT`).
>
> An unauthenticated relay still needs an `api_key`: the OpenAI client cannot be
> built without credentials. Set any non-empty value.

**Example — Google Gemini:**

```toml
[llm]
default_provider = "langchain"

[llm.langchain]
backend  = "gemini"
model    = "gemini-1.5-pro"
api_key  = "..."          # or set GEMINI_API_KEY env var
```

**Example — Azure OpenAI:**

```toml
[llm]
default_provider = "langchain"

[llm.langchain]
backend     = "openai"
model       = "gpt-4o"                               # also = azure_deployment
base_url    = "https://my-resource.openai.azure.com/"  # = azure_endpoint
api_version = "2024-02-01"                           # triggers AzureChatOpenAI
api_key     = "..."
```

**Example — Anthropic Claude:**

```toml
[llm]
default_provider = "langchain"

[llm.langchain]
backend  = "anthropic"
model    = "claude-opus-4-6"
api_key  = "sk-ant-..."   # or set ANTHROPIC_API_KEY env var
```

**Example — Local Ollama (native backend):**

```toml
[llm]
default_provider = "langchain"

[llm.langchain]
backend  = "ollama"
model    = "llama3:latest"
# base_url = "127.0.0.1:11434"  # optional — defaults to localhost:11434
# api_key  = "..."              # optional — only for proxy-auth setups
```

> **First-call slowness.** Ollama lazy-loads model weights from disk
> on the first request (seconds to minutes for multi-GB models);
> subsequent calls within `keep_alive` are fast. To work around this
> use any of:
>
> - `--timeout N` on the CLI to extend the request timeout
> - `OLLAMA_KEEP_ALIVE=-1` on the daemon to keep loaded models in
>   memory indefinitely
> - `ollama run <model>` ahead of time to pre-load the model
>
> The mcp-coder default timeout (30s) is unchanged.
>
> **`OLLAMA_HOST` env var.** Ollama's own convention uses bare
> `host:port` (e.g. `127.0.0.1:11434`) rather than a URL. mcp-coder
> normalizes this automatically — set either `base_url` in
> config.toml (URL or `host:port`) or `OLLAMA_HOST` env var.

#### LLM environment variables

Environment variables take **highest priority** over config file values.

| Environment Variable | Overrides | Backend |
| --------------------- | ----------- | --------- |
| `OPENAI_API_KEY` | `[llm.langchain] api_key` | `openai` |
| `GEMINI_API_KEY` | `[llm.langchain] api_key` | `gemini` |
| `ANTHROPIC_API_KEY` | `[llm.langchain] api_key` | `anthropic` |
| `OLLAMA_API_KEY` | `[llm.langchain] api_key` | `ollama` |
| `OLLAMA_HOST` | `[llm.langchain] base_url` | `ollama` |
| `MCP_CODER_MCP_CONFIG` | `[mcp] default_config_path` | `.mcp.json` |
| `MCP_CODER_CLAUDE_SETTINGS` | `[claude] default_settings_path` | `.claude/settings.local.json` |

**Usage in CI/CD:**

```bash
export OPENAI_API_KEY="sk-prod-key"
mcp-coder prompt "Summarise this PR"
```

#### Variables that change behaviour invisibly

These are read by the underlying SDKs (or by provider resolution) and can send
requests somewhere that appears in no config file:

| Variable | Effect |
| ---------- | -------- |
| `OPENAI_BASE_URL` | redirects the OpenAI client when `base_url` is unset |
| `OPENAI_API_BASE` | same, applied by LangChain's `ChatOpenAI` |
| `AZURE_OPENAI_ENDPOINT` | supplies `azure_endpoint` in Azure mode |
| `OLLAMA_HOST` | redirects the Ollama client |
| `OPENAI_API_KEY` | overrides a configured `api_key` |
| `MCP_CODER_LLM_PROVIDER` | overrides `[llm] default_provider` |

`mcp-coder verify` reports each of them: the resolved target is read from the
constructed client (not computed from config), and a redirect, an API-key
override or a provider set by the environment each get their own row.

#### Session Continuity

LangChain sessions are resumed with `--continue-session` after an earlier
`--store-response` in the same project, with `--continue-session-from` or with
`--session-id`. Conversation history is stored locally at:

- **Windows:** `%USERPROFILE%\.mcp_coder\sessions\langchain\{session_id}.json`
- **Linux/macOS:** `~/.mcp_coder/sessions/langchain/{session_id}.json`

Sessions survive process restarts.

Resuming a session id that has no history file at the path above is an error
(exit 1): the command fails with a message naming the requested id and the
expected file, rather than silently starting a blank conversation under that id.
This also applies when the newest stored response points to a deleted history
file.

In `icoder`, `/load` (and the startup session picker) resumes the id recorded in
an *event log* rather than a history file, so loading a log whose
`~/.mcp_coder/sessions/langchain/` entry has been cleaned now errors on every
turn until `/clear` starts a fresh conversation.

### [mlflow]

Optional logging of every LLM call to MLflow (duration, tokens, cost, model, branch, conversation). Requires the `mlflow` extra. Full guide: [MLflow integration](mlflow-integration.md).

| Field | Type | Description | Required | Env override |
| ------- | ------ | ------------- | ---------- | -------------- |
| `enabled` | boolean | Turn MLflow logging on or off | No | — |
| `tracking_uri` | string | Where MLflow stores data, e.g. `sqlite:///~/mlflow_data/mlflow.db` (`~` is expanded) | No | `MLFLOW_TRACKING_URI` |
| `experiment_name` | string | Experiment that groups the runs | No | `MLFLOW_EXPERIMENT_NAME` |
| `artifact_location` | string | Where run artifacts are stored, e.g. `~/mlflow_data/artifacts` | No | `MLFLOW_DEFAULT_ARTIFACT_ROOT` |

**Example:**

```toml
[mlflow]
enabled = true
tracking_uri = "sqlite:///~/mlflow_data/mlflow.db"
artifact_location = "~/mlflow_data/artifacts"
experiment_name = "mcp-coder-log"
```

### [jenkins]

Jenkins server credentials for job automation.

| Field | Type | Description | Required |
| ------- | ------ | ------------- | ---------- |
| `server_url` | string | Jenkins server URL with port | Yes |
| `username` | string | Jenkins username | Yes |
| `api_token` | string | Jenkins API token (not password) | Yes |
| `test_job` | string | Job used by the Jenkins integration tests, e.g. `Tests/mcp-coder-simple-test` | No |
| `test_job_coordination` | string | Job used by the coordinator integration tests, e.g. `Tests/mcp-coder-coordinator-test` | No |

**Example:**

```toml
[jenkins]
server_url = "https://jenkins.company.com:8080"
username = "ci-automation"
api_token = "11a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5"
```

**How to get API token:**

1. Log into Jenkins web UI
2. Click your name (top right) → Configure
3. Under "API Token", click "Add new Token"
4. Copy the generated token

### [coordinator.repos.*]

Per-repository settings for the coordinator and interactive sessions: which repositories they process, which Jenkins executor job runs the workflows, and which workflow behaviours are enabled.

Each repository needs its own nested section: `[coordinator.repos.repo_name]`

The sections are the list of repos mcp-coder manages. The hub, `watch`, `/epic_run` and `merge-pr` use them too. `coordinator --all` dispatches for every repo with a section, and the hub's Launch interactive covers every such repo whose toggles are on. A section needs `repo_url`, `executor_job_path` and `github_credentials_id`; one incomplete section stops `coordinator --all` for every repo. `mcp-coder verify` warns in COORDINATOR about the checkout and the reference projects without a section (see [verify](../cli-details.md#verify)).

`update_issue_labels` and `post_issue_comments` are **on by default** for every repository that has a section. The status label advances after each workflow, and failures are reported as a comment on the issue. Set one to `false` to opt out of label updates or failure comments for that repository.

The workflow commands (`implement`, `create-plan`, `create-pr`, `fix-ci`, the reviews, `analyse-issue`) read these two settings from the section whose `repo_url` matches the checkout's git remote, in the `config.toml` of the machine they run on (the Jenkins executor for coordinator runs). A checkout with no matching section has both **off**, so a manual run in an unconfigured repository never touches GitHub labels or comments. The `--update-issue-labels` / `--no-update-issue-labels` and `--post-issue-comments` / `--no-post-issue-comments` flags override the config. The coordinator itself does not pass them.

> **Upgrading:** before this default changed, both settings were `false` unless set. A section that omitted them now enables them. Add `update_issue_labels = false` and `post_issue_comments = false` to keep the old behaviour.

**Minimal section for a repository** (all other fields are optional):

```toml
[coordinator.repos.my_project]
repo_url = "https://github.com/myorg/my_project.git"
executor_job_path = "Windows-Agents/Executor"
github_credentials_id = "github-general-pat"
executor_os = "windows"
```

**Note:** These are nested TOML sections using dot notation. The configuration system supports accessing nested sections like `coordinator.repos.mcp_coder` to retrieve values from the `[coordinator.repos.mcp_coder]` section

| Field | Type | Description | Required | Default |
| ------- | ------ | ------------- | ---------- | --------- |
| `repo_url` | string | Git repository HTTPS URL | Yes | — |
| `executor_job_path` | string | Jenkins job path (folder/job-name) | Yes | — |
| `github_credentials_id` | string | Jenkins GitHub credentials ID (see setup below) | Yes | — |
| `executor_os` | string | Executor platform: `"windows"` or `"linux"` (case-insensitive) | No | `"linux"` |
| `update_issue_labels` | boolean | Update GitHub issue labels on workflow success/failure | No | `true` |
| `post_issue_comments` | boolean | Post GitHub comments on workflow failure | No | `true` |
| `auto_review_plan` | boolean | Gate automated plan review (routes create-plan success to `status-14:plan-review-bot` for coordinator pickup). | No | `false` |
| `auto_review_implementation` | boolean | Gate automated implementation review (routes implement success to `status-17:code-review-bot` for coordinator pickup). | No | `false` |
| `auto_merge` | boolean | Squash-merge the PR after CI passes on its HEAD (`create-pr`, `fix-ci`, `fix-conflict`). See [Auto-merge](#auto-merge). | No | `false` |
| `issue_conversation` | boolean | Turn on the [`/analyse` and `/analyse_auto` GitHub commands](../processes-prompts/processes/11-automated-issue-analysis.md) and coordinator pickup of `status-11:issue-analysis-bot` (`analyse-issue`) and `status-11a:issue-analysis-auto-bot` (`analyse-issue-auto`). Read where the coordinator/hub and `define-labels` run, not on the executor: if those are different machines, set it in both `config.toml` files. The executor still needs this repo section with `update_issue_labels` and `post_issue_comments` on. | No | `false` |
| `setup_commands_windows` | list | Interactive sessions only: shell commands run in the session's working folder after clone, before VSCode launches (Windows). Each must be on PATH; a failure aborts the launch. Not used by Jenkins executors. | No | — |
| `setup_commands_linux` | list | Same as above, on Linux. Also the macOS fallback. | No | — |
| `setup_commands_macos` | list | Same as above, on macOS. Falls back to `setup_commands_linux` if unset or empty. | No | — |
| `local_path` | string | hub only: your own clone of the repo. "Open session" in the hub's repo dialog only opens VS Code on it (nothing written, no git command); Verify is disabled for it. | No | — |

**Example:**

```toml
[coordinator.repos.my_project]
repo_url = "https://github.com/myorg/my_project.git"
executor_job_path = "MyProject/integration-tests"
github_credentials_id = "github-pat-token"
update_issue_labels = true
post_issue_comments = true
auto_review_plan = true
auto_review_implementation = true
auto_merge = true
issue_conversation = true
```

#### Auto-merge

With `auto_merge = true`, `create-pr`, `fix-ci` and `fix-conflict` squash-merge the PR themselves, but only after a real green: a completed, successful CI run for the PR's current HEAD commit. The merge is guarded by the HEAD SHA; on `dirty` / `behind` the helper rebases once and retries. Every merge attempt first runs the shared merge check: code-scanning alerts, then the review state, then the PR head. A PR with an unresolved review thread or a standing changes-requested review — by any author, the bot included — is not merged. Outcomes:

| Outcome | Label | Exit |
|---|---|---|
| Merged | `status-99:merged` | 0 |
| No green on HEAD yet (no PR, soft pass, HEAD moved, also during the alert wait or at the merge call (409); rate limit, also on the review read) | `status-10:pr-created` | 0 |
| Open code-scanning alert | `status-10:pr-created`; the coordinator then escalates to `status-91:pr-review-comments` | 0 |
| Unresolved review thread or standing changes-requested review | `status-10:pr-created`, no comment; PR-health then moves trusted feedback to `status-91:pr-review-comments` | 0 |
| Review state could not be read (review threads read failed) | `status-10:pr-created` + comment | 1 |
| CI red on HEAD | `status-81:failing-ci` | 0 |
| Rebase hit a conflict | `status-74:pr-merge-conflict` + comment | 1 |
| Merge refused or errored (`blocked`, auth, failed rebase, refusal on retry) | `status-99f:merge-failed` + comment | 1 |
| Alert check failed (code-scanning run failed or still running after the wait, lookup or alert read errored) | `status-99f:merge-failed` + comment | 1 |

`--auto-merge` / `--no-auto-merge` override the config for one run.

GitHub closes the linked issues only when a PR merges into the default branch. After a successful merge into a non-default branch (e.g. an epic branch named in `### Base Branch`), auto-merge, the hub's Merge actions and `gh-tool merge-pr` close the issues of the same repository that the PR body names with a closing keyword (`Closes #N`) and comment on each, regardless of `update_issue_labels` / `post_issue_comments`. A failed close is a log warning ending in `close it by hand`, never a failed merge.

[`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) (run by `/epic_run`) runs the same merge check as auto-merge (real-green CI, alert gate, review state, head SHA), independent of `auto_merge`. The differences: `merge-pr` also judges the mergeable state before merging, waits on CI itself, never rebases and writes no labels — where auto-merge would rebase or set a label, it refuses instead. After a merge into a non-default branch it still closes and comments on the PR's issues, as above.

It finds the open PR whose head branch matches `N-…` / `…/N_…`: in a checkout, from the remote branches; with `--repo` (a `[coordinator.repos.<name>]` section name or `owner/repo`, no checkout needed), from the repo's open PRs through the API, with the same branch pattern and the same filter on PRs from the repo's own owner. Then it checks, in this order: draft, unresolved review threads, standing changes-requested reviews, real-green CI on the head SHA (waits for pending CI), code-scanning alerts, mergeable state, the review state again and the head SHA. Then it squash-merges with the SHA guard. Works through the GitHub API on the PR's head SHA only; independent of the status label. Writes nothing else: no labels, rebase or push, and no comments except the close comments after a merge into a non-default branch. One result line on stdout (`merged PR #N for issue #<issue> into <base>` or `refused: <token>`), logs on stderr. Exit code 0 merged, 1 refused, 2 error (invalid project dir, no GitHub token, auth error, rate limit, branch listing failed in a checkout, unknown `--repo` — the log line `No coordinator section matches --repo …` lists the configured sections — and `--repo` with `--project-dir`). With `--repo`, any GitHub API error in the PR lookup, including 401/403 auth and rate-limit errors, ends as `refused: no-pr`, not exit 2; auth and rate-limit errors in the later gate and merge steps stay exit 2.

`merge-pr` refusal tokens:

- `no-pr` — no open PR with a head SHA on a matching branch
- `several-prs` — more than one matching open PR
- `draft` — the PR is a draft
- `threads` — unresolved review threads
- `changes-requested` — a standing changes-requested review
- `review-read-failed` — the review state could not be read
- `ci-failed` — CI failed on the head SHA
- `ci-not-green` — no passed CI run on exactly the head SHA
- `alerts` — open code-scanning alerts
- `alerts-unavailable` — the alert check failed (CodeQL run or alerts read)
- `dirty` — merge conflict with the base branch
- `behind` — the branch is behind the base branch
- `not-mergeable:<state>` — any other mergeable state, e.g. `blocked` or `unknown`
- `head-moved` — the head SHA changed during the checks
- `merge-refused:<status>` — GitHub refused the merge (HTTP status, or `error`)

> ⚠️ **Auto-merge removes the merge as the last human step.** Bot-written code is merged without review unless branch protection requires approvals — and then every run ends on `99f`. Pair it with the [issue-body trust gate](../repository-setup/github.md#issue-body-trust) ([#1375](https://github.com/MarcusJellinghaus/mcp_coder/issues/1375)).

Caveats:

- Set it in the `config.toml` of the **Jenkins executor**, which runs the workflows — not only on your workstation.
- Enable squash merging on the repository, or every run ends on `99f`. Enable "Automatically delete head branches" too.
- Required review approvals → always `99f`.
- Recommended: branch protection with the PR checks required. Without it, a check that starts after the green run was read can be bypassed (false-green race).
- Never merges: repositories without CI; skipped, neutral or action-required runs; CI runs longer than the 12.5-minute poll cap.
- A CI run must appear for the pushed SHA within ~105 s, else the wait soft-passes and the issue stays on `status-10`.
- Each merge attempt waits for the code-scanning run on `refs/pull/N/head`: up to ~5 minutes. If no run appears for the commit within ~105 s, it reads the alerts anyway and warns, so a repo without CodeQL pays that wait on every merge.
- Alerts skipped (403/404: the token lacks the [code-scanning permission](../repository-setup/github.md#github-token-configuration), or code scanning is not enabled) → merges, with a warning in the Jenkins log.
- A PR blocked by alerts needs a manual merge or `/epic_run`'s `merge-pr` after triage (`status-10` launches no command), unless a later `fix-conflict` or `fix-ci` run merges it.
- A PR held by an open review has no force option: resolve the thread, dismiss the review, or merge on GitHub.
- Rate limit: the issue may stay on its busy label; the Jenkins fallback label applies.
- Branch not linked to an issue → label write skipped (the merge still runs); after a merge, the Jenkins fallback label applies.

**Repository naming:**

- The section name is the `NAME` you pass to `--repo`. Any TOML key works, including hyphens (`[coordinator.repos.mcp-workspace]`); underscores (`mcp_coder`) are the convention.
- It can differ from the GitHub repository name.
- Workflow commands find the section by `repo_url`, not by name, so the URL must match the checkout's git remote.

### GitHub Credentials Setup

The `github_credentials_id` credential (Username with password: GitHub user + PAT)
serves both sides. AutoRunner's executor jobs export the PAT as `GITHUB_TOKEN`, which
overrides `[github] token` in `config.toml`, so it is the workflows' API token. They
also use it for the repo checkout; the container executor embeds it in the clone URL,
so pushes use it too.

For Jenkins to access GitHub repositories, you need to set up GitHub credentials in Jenkins:

#### 1. Create GitHub Personal Access Token

1. Go to GitHub → Settings → Developer settings → Personal access tokens, and create a
   fine-grained or classic token.
2. Grant the permissions in [GitHub Token Configuration](../repository-setup/github.md#github-token-configuration),
   plus Workflows write (classic: `workflow` scope) if pushes may change
   `.github/workflows/`.
3. Copy the generated token (save it securely - you won't see it again)

#### 2. Store Token in Jenkins

1. In Jenkins web UI, go to **Manage Jenkins** → **Manage Credentials**
2. Select appropriate domain (usually "Global")
3. Click **Add Credentials**
4. Choose **Username with password** credential type:
   - **Username**: Your GitHub username
   - **Password**: The GitHub personal access token (from step 1)
   - **ID**: Enter a descriptive ID (e.g., `github-general-pat`, `github-mcp-coder`)
   - **Description**: Optional description (e.g., "GitHub PAT for MCP Coder repos")
5. Click **Create**

#### 3. Use Credentials ID in Configuration

Use the **ID** from step 2 as the `github_credentials_id` in your repository configuration:

```toml
[coordinator.repos.my_project]
repo_url = "https://github.com/myorg/my_project.git"
executor_job_path = "MyProject/integration-tests"
github_credentials_id = "github-general-pat"  # ← The ID from Jenkins
```

**Security Notes:**

- Use descriptive but not sensitive credential IDs
- Regularly rotate GitHub tokens
- Use minimum required token scopes
- Consider using different tokens for different repositories if needed

## Environment Variable Overrides

Environment variables take **highest priority** over config file values.

| Environment Variable | Overrides | Example |
| --------------------- | ----------- | --------- |
| `JENKINS_URL` | `[jenkins] server_url` | `https://jenkins.local:8080` |
| `JENKINS_USER` | `[jenkins] username` | `automation-user` |
| `JENKINS_TOKEN` | `[jenkins] api_token` | `abc123def456...` |
| `GITHUB_TOKEN` | `[github] token` | `ghp_...` |
| `GITHUB_TEST_REPO_URL` | `[github] test_repo_url` | `https://github.com/org/test-repo` |
| `MCP_CODER_LLM_PROVIDER` | `[llm] default_provider` | `claude` |
| `MCP_CODER_LLM_LANGCHAIN_BACKEND` | `[llm.langchain] backend` | `anthropic` |
| `MCP_CODER_LLM_LANGCHAIN_MODEL` | `[llm.langchain] model` | `claude-sonnet-4-6` |
| `MCP_CODER_LLM_LANGCHAIN_BASE_URL` | `[llm.langchain] base_url` | `http://localhost:11434` |
| `MCP_CODER_LLM_LANGCHAIN_API_VERSION` | `[llm.langchain] api_version` | `2024-02-01` |
| `MCP_CODER_MCP_CONFIG` | `[mcp] default_config_path` | `.mcp.json` |
| `MCP_CODER_CLAUDE_SETTINGS` | `[claude] default_settings_path` | `.claude/settings.local.json` |
| `MLFLOW_TRACKING_URI` | `[mlflow] tracking_uri` | `sqlite:///~/mlflow_data/mlflow.db` |
| `MLFLOW_EXPERIMENT_NAME` | `[mlflow] experiment_name` | `mcp-coder-log` |
| `MLFLOW_DEFAULT_ARTIFACT_ROOT` | `[mlflow] artifact_location` | `~/mlflow_data/artifacts` |

The LLM API key (`[llm.langchain] api_key`) has no environment override defined here.

**Usage:**

```bash
# Override all Jenkins config via environment
export JENKINS_URL="https://jenkins.dev.local:8080"
export JENKINS_USER="dev-automation"
export JENKINS_TOKEN="dev-token-123"

mcp-coder coordinator --repo mcp_coder
```

**Use cases:**

- CI/CD pipelines (inject secrets via environment)
- Testing with different Jenkins servers
- Temporary credential overrides

## Usage Examples

### Basic Usage

Process mcp_coder repository:

```bash
mcp-coder coordinator --repo mcp_coder
```

### With Debug Logging

```bash
mcp-coder coordinator --repo mcp_coder --log-level DEBUG
```

### With Cache Refresh

Force fresh GitHub API data (bypasses all caching):

```bash
# Force refresh on specific repository
mcp-coder coordinator --repo mcp_coder --force-refresh

# Force refresh with debug logging
mcp-coder coordinator --repo mcp_coder --force-refresh --log-level DEBUG
```

#### CLI Flag Usage Examples

**Normal operation (uses cache):**

```bash
mcp-coder coordinator --repo mcp_coder
```

**Force fresh data (bypass cache completely):**

```bash
mcp-coder coordinator --repo mcp_coder --force-refresh
```

**Multiple repositories with fresh data:**

```bash
mcp-coder coordinator --repo repo_a --force-refresh
mcp-coder coordinator --repo repo_b --force-refresh
```

**Debug cache behavior:**

```bash
mcp-coder coordinator --repo mcp_coder --log-level DEBUG
```

#### When to use `--force-refresh`

| Scenario | Use `--force-refresh` | Reason |
| ---------- | --------------------- | -------- |
| **New issues created** | Yes | Ensure latest issues are included |
| **Label changes** | Yes | Fresh label data needed |
| **Milestone updates** | Yes | Current milestone assignments |
| **Assignee changes** | Yes | Updated assignment information |
| **Regular development** | No | Cache provides good performance |
| **Automated CI runs** | Depends | Consider freshness vs. speed needs |
| **Cache corruption** | Yes | Force rebuild of cache files |
| **Troubleshooting** | Yes | Eliminate cache as variable |

**Performance Impact:**

- Without `--force-refresh`: 1-3 GitHub API calls (using cache)
- With `--force-refresh`: 10-50+ GitHub API calls (fresh data)
- Trade-off between data freshness and execution speed

#### Cache Configuration Best Practices

**Choosing the Right Cache Duration:**

1. **Consider Repository Activity Level:**
   - High activity (daily issues/PRs): 60-360 minutes
   - Medium activity (weekly changes): 1440 minutes (24 hours)
   - Low activity (monthly changes): 2880+ minutes (48+ hours)

2. **Consider Use Pattern:**
   - Frequent coordinator runs: Longer cache (1440+ minutes)
   - Occasional runs: Shorter cache (60-360 minutes)
   - CI/CD automation: Medium cache (360-1440 minutes)

3. **Consider Team Size:**
   - Large teams (10+ developers): Shorter cache (60-360 minutes)
   - Small teams (2-5 developers): Medium cache (1440 minutes)
   - Solo developer: Longer cache (2880+ minutes)

**Environment-Specific Recommendations:**

```toml
# Development environment
[coordinator]
cache_refresh_minutes = 60  # Fresh data for active development

# Staging environment  
[coordinator]
cache_refresh_minutes = 360  # Balance freshness and performance

# Production monitoring
[coordinator]
cache_refresh_minutes = 1440  # Stable, less frequent updates

# Demo/sandbox environment
[coordinator]
cache_refresh_minutes = 4320  # Maximize performance, minimal changes
```

### Processing Specific Repository

```bash
mcp-coder coordinator --repo mcp_coder
```

### Processing Different Repository

```bash
mcp-coder coordinator --repo mcp-workspace
```

## Test Command

When you trigger a coordinator test, Jenkins executes a comprehensive verification script that validates the entire environment setup before running actual tests. There is one script for Linux and one for Windows; the repo's `executor_os` selects it.

### What Gets Tested

The default test command performs the following checks:

#### 1. Tool Verification

- Verifies `mcp-coder` is installed and displays version
- Verifies `mcp-workspace` is installed
- Runs `mcp-coder verify` to check environment (Windows: `mcp-coder verify --project-dir %WORKSPACE%\repo`)

The templates don't probe `mcp-tools-py`: whether a repo needs it follows from its toolkit, and `mcp-coder verify` checks that.

#### 2. Environment Setup

- Runs `mcp-coder setup` and points `VIRTUAL_ENV` to the project's `.venv`, if there is one
- Linux: sets `MCP_CODER_PROJECT_DIR=/workspace/repo`

#### 3. Claude CLI Verification

- Verifies `claude` CLI is installed
- Lists configured MCP servers with `claude mcp list`
- Tests basic Claude functionality with simple prompt

#### 4. MCP Coder Functionality

- Tests MCP Coder with debug logging
- Verifies prompt command works correctly

#### 5. Virtual Environment

- Activates the project virtual environment if `.venv` exists (non-Python repos have none)
- Re-verifies `mcp-coder`

All test and workflow templates, Linux and Windows, run `mcp-coder setup` ([Project setup](setup.md)).

### Test Command Script

| | Linux | Windows |
|---|---|---|
| Constant in `workflows/coordinator/command_templates.py` | `DEFAULT_TEST_COMMAND` | `DEFAULT_TEST_COMMAND_WINDOWS` |
| Project folder | `/workspace/repo` | `%WORKSPACE%\repo` |
| MCP config file | `.mcp.linux.json` | `.mcp.json` |

The Linux script:

```bash
# Project environment, needed to start the MCP servers
if ! mcp-coder setup --project-dir /workspace/repo; then exit 1; fi
if [ -x .venv/bin/python ]; then export VIRTUAL_ENV=/workspace/repo/.venv; fi
# Tool verification
which mcp-coder && mcp-coder --version
which mcp-workspace && mcp-workspace --help
mcp-coder verify
export DISABLE_AUTOUPDATER=1
export MCP_TIMEOUT=30000
# Environment setup
export MCP_CODER_PROJECT_DIR='/workspace/repo'
# Claude CLI verification
which claude
claude --mcp-config .mcp.linux.json --strict-mcp-config mcp list
claude --mcp-config .mcp.linux.json --strict-mcp-config -p "What is 1 + 1?"
# MCP Coder functionality test
mcp-coder --log-level {log_level} prompt "Which MCP server can you use?"
mcp-coder --log-level {log_level} prompt --timeout 300 "For testing, please create a file, ..." --project-dir /workspace/repo
# Project environment verification
if [ -f .venv/bin/activate ]; then source .venv/bin/activate; fi
which mcp-coder && mcp-coder --version
```

The prompt is shortened here. The constants above are the source of truth.

### Customization

**Note**: The test command is currently hardcoded in the coordinator implementation. Future versions may support custom test commands per repository via configuration.

## Dependency Architecture for Automated Workflows

When using mcp-coder in automated Jenkins workflows, there are two separate environments:

### Two-Environment Model

```
┌─────────────────────────────────────────────────────────────┐
│  Execution Environment (VENV_BASE_DIR/.venv)                │
│  Pre-provisioned: mcp-coder, mcp-workspace, claude CLI;     │
│  Python repos: mcp-tools-py, pytest, mypy, pylint           │
│  (the `python` extra)                                       │
└─────────────────────────────────────────────────────────────┘
                           │
                           │ mcp-coder setup --project-dir repo/
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Project dependencies, per [tool.mcp-coder.setup]           │
│  Python: repo/.venv with the target repo's own              │
│  [tool.mcp-coder.install] extras (python built-in)          │
│  Other stacks: whatever the steps install (node_modules, …) │
└─────────────────────────────────────────────────────────────┘
```

`mcp-coder setup` runs the repo's declared steps; Python repos without a setup table get the `python` built-in. See [Project setup](setup.md).

### Why Type Stubs Are the Target Repo's Responsibility

The MCP tools-py server runs mypy against **project code** using the **project's virtual environment**. For mypy to resolve types correctly, type stub packages (e.g., `types-requests`, `types-PyYAML`) must be installed in the project's `.venv`, not the execution environment.

There is no separate per-run sync step for this. The `python` setup built-in (`mcp-coder install --source local --local-path <repo> --use-sync`, run by `mcp-coder setup`) installs the target repo and its dependencies in one pass, honoring both `[tool.mcp-coder.install-from-github]` overrides and the target repo's own `[tool.mcp-coder.install] extras`. Whatever extras that setting names — including `types`, if the target repo defines one — are installed then; nothing afterwards re-syncs or reverts that result.

### Configuring Your Project for Automated Workflows

If your project uses mcp-coder workflows and wants type stubs installed automatically, add a `types` extra to its own `pyproject.toml` and reference it from `[tool.mcp-coder.install]`:

```toml
[project.optional-dependencies]
types = [
    "types-requests>=2.28.0",
    # Add other type stubs your project needs
]

[tool.mcp-coder.install]
extras = "types"  # or e.g. "dev" if dev already includes types
post_install_checks = [
    ["mcp-coder", "--version"],
]
```

Without `types` named there, `mcp-coder install` will not install type stubs and mypy will degrade gracefully (no error) rather than fail.

`post_install_checks` is optional: after provisioning, `mcp-coder install` runs each argv in the project directory, looking up a bare name in the venv's bin directory first, then on `PATH`. Any failing check fails the install; when the key is absent, nothing runs.

## Troubleshooting

### LangChain provider: symptom → cause

Run `mcp-coder verify` first — it echoes the effective configuration, the target
actually dialed, and every environment variable that redirected it.

| Symptom | Likely cause |
|---|---|
| `system messages must be at the beginning` | single-system provider + two system messages ([#1116](https://github.com/MarcusJellinghaus/mcp_coder/issues/1116)) |
| "connection error" to `api.openai.com` | `base_url` not set → public-OpenAI fallback (check for a stale `endpoint` key) |
| `unknown key: endpoint` | renamed to `base_url` |
| requests hit a host that is in no config file | `OPENAI_BASE_URL` / `OPENAI_API_BASE` / `OLLAMA_HOST` set in the environment |
| `404 - {"detail":"Not Found"}` | wrong `base_url` path (include the relay's prefix, e.g. `/v1`) |
| `Must provide one of base_url or azure_endpoint` | stray `api_version` → Azure mode without `base_url` (and no `AZURE_OPENAI_ENDPOINT`) |
| `Ensure Authorization has Bearer prefix` | curl only (add `Bearer `); the client adds it — don't put it in `api_key` |
| `no api_key ... and no OPENAI_API_KEY` on a relay | the OpenAI client cannot be built without credentials even for an unauthenticated relay — set any non-empty `api_key` |
| `Invalid model name passed in` | `model` not an alias the relay/proxy exposes |
| `verify` reports one provider but behaves like another | `MCP_CODER_LLM_PROVIDER` set in the environment, overriding `--llm-method` (fixed in 0.1.21) |
| `verify` passes but the real command fails | `verify` before 0.1.21 sent no system/project prompt, so it did not exercise the real message shape |

### Error: Repository not found

```
Error: Repository 'nonexistent_repo' not found in config
Add it to config file under [coordinator.repos.nonexistent_repo]
```

**Solution:** Add repository configuration to config file:

```toml
[coordinator.repos.nonexistent_repo]
repo_url = "https://github.com/your-org/repo.git"
executor_job_path = "Folder/job-name"
github_credentials_id = "github-credentials-id"
```

### Error: Missing required field

```
Error: Repository 'mcp_coder' missing required field 'executor_job_path'
```

**Solution:** Ensure all three fields are present in repository config.

### Error: Jenkins configuration incomplete

```
Error: Jenkins configuration incomplete. Missing: server_url, username
Set via environment variables (JENKINS_URL, JENKINS_USER, JENKINS_TOKEN) or config file [jenkins] section
```

**Solution:** Either:

1. Add to config file:

   ```toml
   [jenkins]
   server_url = "https://jenkins.example.com:8080"
   username = "your-username"
   api_token = "your-token"
   ```

2. Or set environment variables:

   ```bash
   export JENKINS_URL="https://jenkins.example.com:8080"
   export JENKINS_USER="your-username"
   export JENKINS_TOKEN="your-token"
   ```

### Error: Permission denied creating config

```
PermissionError: [Errno 13] Permission denied: '/home/user/.mcp_coder/config.toml'
```

**Solution:** Check directory permissions or run as appropriate user.

### Cache-Related Issues

#### Error: Stale or incorrect data

**Symptoms:**

- Coordinator missing recently created issues
- Issue counts seem incorrect
- Recent label changes not reflected

**Solution:**

```bash
# Force refresh to bypass cache
mcp-coder coordinator --repo mcp_coder --force-refresh
```

#### Error: Cache file corruption

**Symptoms:**

- JSON decode errors in logs
- Coordinator fails with cache-related errors
- Unexpected cache behavior

**Solution:**

```bash
# Clear cache directory (cache will rebuild automatically)
rm -rf ~/.mcp_coder/cache/
# Or on Windows:
# rmdir /s %USERPROFILE%\.mcp_coder\cache

# Then run normally (cache rebuilds automatically)
mcp-coder coordinator --repo mcp_coder
```

#### Performance: Cache not improving speed

**Symptoms:**

- Still making many GitHub API calls
- No noticeable speed improvement
- Cache files seem small or missing

**Diagnosis:**

```bash
# Check cache directory exists and has recent files
ls -la ~/.mcp_coder/cache/
# Or on Windows:
# dir %USERPROFILE%\.mcp_coder\cache

# Run with debug logging to see cache behavior
mcp-coder coordinator --repo mcp_coder --log-level DEBUG
```

**Solutions:**

- Ensure `cache_refresh_minutes` is set appropriately (not too low)
- Check that repository URL in cache filename matches config
- Verify sufficient disk space for cache files

#### Cache file locations

**Default cache directory:**

- **Linux/macOS:** `~/.mcp_coder/cache/`
- **Windows:** `%USERPROFILE%\.mcp_coder\cache\`

**Cache file naming:**

- Format: `issues_cache_{owner}_{repo}.json`
- Example: `issues_cache_myorg_myrepo.json`
- Falls back to URL hash if repository parsing fails

#### Complete Configuration Examples

**Standard Development Configuration:**

```toml
[coordinator]
# Cache GitHub API calls for 24 hours (recommended default)
cache_refresh_minutes = 1440

[jenkins]
server_url = "https://jenkins.example.com:8080"
username = "ci-user"
api_token = "your-api-token"

[coordinator.repos.my_project]
repo_url = "https://github.com/myorg/my_project.git"
executor_job_path = "MyProject/integration-tests"
github_credentials_id = "github-pat"
```

**Active Development Environment:**

```toml
[coordinator]
# Refresh cache hourly for repositories with frequent issue updates
cache_refresh_minutes = 60

[jenkins]
server_url = "https://jenkins.dev.local:8080"
username = "dev-automation"
api_token = "dev-token-123"

[coordinator.repos.active_project]
repo_url = "https://github.com/myorg/active_project.git"
executor_job_path = "Development/test-job"
github_credentials_id = "github-dev-token"
```

**Production Environment with Conservative Caching:**

```toml
[coordinator]
# Refresh cache every 48 hours for stable production repositories
cache_refresh_minutes = 2880

[jenkins]
server_url = "https://jenkins.prod.company.com:8080"
username = "prod-automation"
api_token = "prod-secure-token"

[coordinator.repos.stable_service]
repo_url = "https://github.com/company/stable_service.git"
executor_job_path = "Production/integration-suite"
github_credentials_id = "github-prod-pat"
```

**Multi-Repository Configuration with Different Cache Settings:**

```toml
[coordinator]
# Default cache setting (applies to all repos unless overridden)
cache_refresh_minutes = 1440

[jenkins]
server_url = "https://jenkins.company.com:8080"
username = "automation-user"
api_token = "company-jenkins-token"

# Active development repository - more frequent updates
[coordinator.repos.frontend_app]
repo_url = "https://github.com/company/frontend-app.git"
executor_job_path = "Frontend/test-suite"
github_credentials_id = "github-frontend-pat"

# Backend service - moderate activity
[coordinator.repos.backend_api]
repo_url = "https://github.com/company/backend-api.git"
executor_job_path = "Backend/api-tests"
github_credentials_id = "github-backend-pat"

# Infrastructure repository - infrequent changes
[coordinator.repos.infrastructure]
repo_url = "https://github.com/company/infrastructure.git"
executor_job_path = "Infrastructure/validation"
github_credentials_id = "github-infra-pat"
```

## Security Best Practices

### API Tokens

- ✅ Use API tokens (NOT passwords)
- ✅ Store tokens in config file (user-only permissions)
- ✅ Use environment variables in CI/CD
- ❌ Never commit config file to git
- ❌ Never share API tokens

## Adding New Repositories

1. Identify repository details:
   - Git URL
   - Jenkins job path
   - GitHub credentials ID in Jenkins

2. Add to config:

   ```toml
   [coordinator.repos.new_repo]
   repo_url = "https://github.com/org/new_repo.git"
   executor_job_path = "NewRepo/test-job"
   github_credentials_id = "github-credentials"
   ```

3. Test:

   ```bash
   mcp-coder coordinator --repo new_repo --dry-run
   ```

## Platform-Specific Notes

### Windows

- Config path uses `%USERPROFILE%` (typically `C:\Users\YourName`)
- Path separators are handled automatically
- Use PowerShell or Command Prompt

### Docker/Containers

Mount config directory as volume:

```bash
docker run -v ~/.mcp_coder:/root/.mcp_coder my-container
```

## Related Documentation

### Setup and Usage

- **[Repository Setup](../repository-setup/README.md)** - GitHub Actions, labels, and repository configuration
- **[CLI Reference](../cli-reference.md)** - Complete command documentation
- **[Project Setup](setup.md)** - `[tool.mcp-coder.setup]` and `mcp-coder setup`
- **[Development Process](../processes-prompts/development-process.md)** - Detailed workflow methodology

### Technical Documentation

- **[Architecture Overview](../architecture/architecture.md)** - System architecture and design
- **[Main README](../../README.md)** - Project overview and quick start
