# Toolkit interface

What mcp-coder does with a toolkit, and how to write one. Configuring a
toolkit in a repo: [Toolkits](../configuration/toolkits.md).

## Contract

The types and rules (`Toolkit`, `ToolkitInfo`, `ActionRequest`, `ActionResult`,
`Finding`, `VerifyItem`, status rules) live in mcp-coder-utils:

- [Toolkit interface](https://github.com/MarcusJellinghaus/mcp-coder-utils#toolkit-interface) (README)
- [`toolkit.py`](https://github.com/MarcusJellinghaus/mcp-coder-utils/blob/main/src/mcp_coder_utils/toolkit.py)

mcp-coder imports the types only through the `mcp_coder.utils.toolkit` shim, and
the contract check `check_toolkit` (used by the toolkit contract tests) only
through the `mcp_coder.utils.toolkit_contract` shim. This page covers only how
mcp-coder uses the contract.

## What mcp-coder does with a toolkit

### Registry

`utils/toolkit_runner.py`:

- Toolkits are looked up by name in the entry-point group `mcp_coder.toolkits`
  (`ENTRY_POINT_GROUP`).
- `load_toolkit()` builds the toolkit on every call: `toolkit_class(config)`
  with the toolkit's own section, then `describe()`, then validates the
  configured `params` against `params_schema`. Nothing is cached.
- Exceptions from loading the entry point, the constructor, `describe()` or
  `verify()` become config errors (`ValueError`). An exception from `run()`
  becomes an `error` result (`run_request`).
- Bindings and config keys: [Bindings](../configuration/toolkits.md#bindings).

### Depth resolution

`resolve_depth`, `run_request`:

| Requested depth | Runs |
|---|---|
| Declared by the toolkit | As is |
| Undeclared `quick` / `standard` / `full` | Nearest lower declared one of these three, logged as `<action>: depth <d> not declared, running <r>` |
| Anything else undeclared, or no lower one | Nothing; `error` result |

### Result handling

**Implement fix loop** (`workflows/implement/check_loop.py`):

- All `check` requests of the binding run first; `test` requests run only when
  every check is clean. Any fix turn restarts from the checks.
- `MAX_FIX_TURNS = 3` fix turns, shared by checks and tests per binding run.
- Each request logs one INFO line, `<request>: <status> (<s> s): <summary>`,
  with the summary on one line and capped at 200 characters. `skipped` logs
  `<request> skipped: <summary>` and is ignored. An `error` result aborts the
  run.
- Fix prompt (`_build_fix_prompt`), parts joined by a blank line:
  1. the `fix.check` or `fix.test` fragment, used raw;
  2. `Check output:` followed by the `fix_text` of every result with findings
     (empty `fix_text` → `summary`);
  3. the filled `check_instructions` slot, only when the toolkit declares
     `Bash(...)` grants.

  Fragments need no placeholder.
- A missing or empty fix fragment returns `cap` at once, with no fix turn.
  Findings left after the last turn also return `cap`.
- On `cap`, `implement_task` commits and continues (`task_processing.py`);
  `implement_final` fails with `checks_exhausted` (`core.py`).

**Rebase** (`workflow_steps/rebase/checks.py`,
`workflow_steps/rebase/check_loop.py`, `workflow_steps/rebase/engine.py`):

- An `error` result, or a toolkit that fails to load, raises `CheckRunError`.
- Each finding becomes the key `"<action>: <Finding.key>"`. `skipped` adds no
  keys.
- After the rebase, the requests run one at a time, in binding order; the next
  runs only when the previous is clean.
- A request with findings gets its baseline: reset to the pre-rebase commit,
  run that request, reset forward. Each baseline runs at most once and is kept
  per request.
- A regression is a key of the request minus that request's baseline.
- `fix_text` (fallback `summary`) of the failing request is inlined in the
  regression-fix prompt.
- Up to `_MAX_FIX_ATTEMPTS = 2` fix attempts per request, with a per-request
  stall guard (stops when the regressions are unchanged). Each attempt is
  followed by the formatters and a commit; then the loop starts again at the
  first request.
- Baseline or post-rebase checks fail to run → reset to the pre-rebase commit,
  exit 1.

**Formatting** (`workflow_steps/commit.py::run_formatters`):

| Situation | Result |
|---|---|
| `format_code` off, or `commit` binding empty | `True`, nothing runs |
| Every request `ok` or `skipped` | `True` |
| Any other status | `False`: implement's task and final-check commits fail; create-plan, task tracker preparation, finalisation, rebase, review, CI fix and the rescue commit carry on |
| Config error | raises `FormatterConfigError` |

`format_best_effort` wraps `run_formatters` for create-plan, task tracker
preparation, finalisation and review's whole-tree round-log flush. It logs a
warning on `False` or an exception and never raises.

### Prompt slots and fragments

`utils/prompt_slots.py`, `workflow_steps/rebase/prompt.py`,
`workflow_steps/rebase/fallback.py`, `llm/interface.py`:

- Slots: `[language_context]` and `[check_instructions]`, filled from the
  matching fragments. Neutral defaults when the toolkit has none:
  `DEFAULT_LANGUAGE_CONTEXT` (empty) and `DEFAULT_CHECK_INSTRUCTIONS`.
- A slot whose value is `""` on a line of its own drops that line.
- `check_instructions` is `""` when the toolkit declares `Bash(...)` grants the
  session doesn't get (non-Claude provider, or a session without grants).
- Slots are filled in workflow prompt templates and in the injected system and
  project prompts (`_fill_injected_prompts`).
- `check_instructions.unattended` fills the regression-fix prompt's test-filter
  line when the failing request is `test@unattended` (both rebase bindings,
  `rebase` and `rebase_automated`, request it by default). It is empty
  otherwise, when the provider dropped the Bash grants, and when the toolkit's
  fragment is empty (e.g. an invalid `external-markers` in mcp-tools-py;
  `external-markers = []` still gives a non-empty fragment).
- The regression-fix prompt's check tools and shell ban come from the failing
  request's permissions; the session's Bash grants come from the whole
  binding.
- `fix.check` / `fix.test`: implement fix loop only, see
  [Result handling](#result-handling).
- An exception in `prompt_fragments()` yields the defaults; in the fix loop it
  yields `cap` (`get_fragment` returns `""`).
- Custom prompts and their slots:
  [Project config — Prompts](../configuration/project-config.md#prompts).

### LLM permissions

`utils/toolkit_runner.py::llm_permissions`, `workflow_steps/rebase/permissions.py`,
`cli/utils.py::resolve_claude_settings_path`,
`llm/providers/claude/claude_code_cli.py`:

Which session gets which grants:
[Step-to-request table](../configuration/toolkits.md#step-to-request-table).

- `Bash(...)` grants go to Claude via `--allowedTools`; the Bash tool is
  enabled only when there are grants.
- Non-Claude providers drop the `Bash(...)` grants, with one warning per
  process.
- A toolkit that fails to load gives no grants (warning logged).
- Rebase sessions get a generated allowlist (`rebase_settings`): fixed
  mcp-workspace tools plus the binding's non-Bash grants;
  `enabledMcpjsonServers` is derived from their `mcp__<server>__` prefixes.
  `--settings` replaces it; the `Bash(...)` grants still apply.
- Other sessions get MCP tools only from their Claude settings (by default the
  target's `.claude/settings.local.json`).

### Verify

`workflow_steps/commit.py::check_formatter_config`,
`cli/commands/verify/project_toolkit.py::toolkit_rows`:

- Format pre-flight at workflow entry: calls `verify(project_dir, "format")`
  only, and only with `format_code` on and a non-empty `commit` binding. Its
  `error` items stop the workflow.
- `mcp-coder verify` (`toolkit_rows`): calls `verify(project_dir, action)` once
  per action a non-empty binding requests and the toolkit declares (`commit`
  counts only with `format_code` on), then adds the depth rows. Rows, grouping
  and severities: [Bindings](../configuration/toolkits.md#bindings).
- `mcp-coder verify` shows `hint` as a `->` line under the item's row. The
  pre-flight ignores warnings and hints.

### Required MCP servers

`utils/mcp_verification.py::required_mcp_servers`,
`utils/toolkit_runner.py::mcp_servers_of`:

- `mcp-workspace` first, then the servers named by the `mcp__<server>__`
  prefixes of the toolkit's `llm_permissions` (union over all actions),
  sorted. `rebase_settings` derives `enabledMcpjsonServers` with the same
  helper.
- Used by `mcp-coder verify`'s `claude mcp list` check and icoder's banner,
  event log and `/info`. icoder's binary check covers `mcp-workspace` only.
- Rules for users: [Required MCP servers](../configuration/toolkits.md#required-mcp-servers).

## Writing a toolkit

For toolkits maintained alongside mcp-coder; there is no stable third-party
API yet (#1194).

Checklist:

1. **Entry point** under `mcp_coder.toolkits`; the key is the name users
   configure. See
   [Registration](https://github.com/MarcusJellinghaus/mcp-coder-utils#registration).
2. **Config through the constructor** (`self.config`). Problems surface in
   `verify`, never in the constructor. Keep the constructor, `describe()` and
   `prompt_fragments()` cheap and free of side effects: mcp-coder rebuilds the
   toolkit repeatedly. See
   [Public API](https://github.com/MarcusJellinghaus/mcp-coder-utils#public-api).
3. **`describe()`** with a closed `params_schema`. See
   [Parameters schema](https://github.com/MarcusJellinghaus/mcp-coder-utils#parameters-schema).
4. **`run` never raises.** An undeclared action or depth returns `error`; so
   does a config problem. See
   [Status rules](https://github.com/MarcusJellinghaus/mcp-coder-utils#status-rules).
5. **`verify(project_dir, action)`**, scoped to the action; an `error` item for
   an undeclared action. Return identical items (same name, status, message)
   for problems shared by every action: `mcp-coder verify` shows them once.
   See [Status rules](https://github.com/MarcusJellinghaus/mcp-coder-utils#status-rules).
6. **Finding keys**: stable, line-insensitive, no action prefix (rebase adds
   it). Without stable keys, return one fallback finding; rebase regression
   detection then degrades to "failed before / after". See
   [`toolkit.py`](https://github.com/MarcusJellinghaus/mcp-coder-utils/blob/main/src/mcp_coder_utils/toolkit.py)
   (`Finding`).
7. **`fix_text`** carries everything the LLM needs, including locations; empty
   falls back to `summary`. See
   [Status rules](https://github.com/MarcusJellinghaus/mcp-coder-utils#status-rules).
8. **`llm_permissions`**: MCP tool names, or exact `Bash(...)` grants. See
   [`toolkit.py`](https://github.com/MarcusJellinghaus/mcp-coder-utils/blob/main/src/mcp_coder_utils/toolkit.py)
   (`ToolkitInfo`).
9. **Fragments**: supply `language_context`, `check_instructions`,
   `check_instructions.unattended`, `fix.check` and `fix.test` as needed. A
   missing `fix.check` / `fix.test` gives `cap` without a fix turn
   (`implement_final` fails, `implement_task` continues). Rebase and CI fix
   never use the `fix.*` fragments; rebase has its own prompt plus `fix_text`.
   See [Prompt fragments](https://github.com/MarcusJellinghaus/mcp-coder-utils#prompt-fragments).

Gotchas:

- The entry point registers only after a reinstall of the package that
  declares it.
- An MCP-based toolkit's server must be in the target's `.mcp.json`, and its
  tools allowed in the Claude settings the session uses (by default the
  target's `.claude/settings.local.json`). It becomes a required server only
  through its `mcp__<server>__` names in `llm_permissions`; see
  [Required MCP servers](#required-mcp-servers).
