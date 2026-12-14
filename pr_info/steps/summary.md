# Summary — #1883 chore(ruff): enable C901 at max-complexity 15 with a noqa baseline

Parent: #1844 (section A, complexity gate). The flagged functions are split later by the
complexity epic #1884 (sub-issues #1766, #1885–#1894) and by #1879 / #1844 section C.

## Goal

Stop functions from growing more complex: select ruff `C901` (McCabe) with
`max-complexity = 15` for `src`, `tests` and `tools` (the paths ruff already checks).
Every current hit gets a baseline `noqa` that names the issue removing it, so new code
over 15 fails ruff and the baseline only shrinks.

## Architectural / design changes

- **New lint gate, no new dependency.** ruff `C901` is added to `[tool.ruff.lint] select`
  next to `PLE` / `PLW`, with `[tool.ruff.lint.mccabe] max-complexity = 15`. It runs
  wherever ruff already runs (local `run_ruff_check`, the `implement` gates, CI job `ruff`).
  radon / xenon are not adopted: they count `and` / `or`, C901 counts branches.
- **Baseline as inline `noqa`, not per-file ignores.** Each of the 42 current hits carries
  exactly `# noqa: C901  # complexity baseline, <owner issue>` on the first line of its
  `def`. A per-file ignore would also hide new complex functions in those files.
- **Gate only.** No function body changes; behaviour is unchanged. No tests are added or
  changed (no test reads the ruff config). The "test" is ruff itself: it fails on the 42
  hits once `C901` is selected (red) and passes once the baseline is in place (green).
- **PR description carries the proof.** The PR description must include, once, the red-run
  line recorded in the step 1 commit body — a function over complexity 15 without a `noqa`
  fails ruff `C901`, e.g. `Without the baseline, ruff reports 42 C901 hits (src 35, tools 6,
  tests 1).` (issue Done-when).
- **Policy for agents.** `.claude/knowledge_base/python.md` gets one generic rule: in repos
  selecting `C901`, split a function over the limit; never add a `noqa: C901`. The file is
  deployed to other repos by `mcp-coder init`, so it names no mcp-coder paths or issues.
- **mcp_coder only.** The sibling repos are not changed.

## `noqa` placement rules (verified by probe in the issue)

- On the **first line of the `def`** (for a multi-line signature: the `def name(` line).
  Not on the decorator line, not on the closing `) -> T:` line.
- **Nested functions need their own `noqa`** (the three nested `body` functions).
- When the `def` line already has `# pylint: disable=...`, append after it:
  `def f(  # pylint: disable=...  # noqa: C901  # complexity baseline, #NNNN`.
- Owner text for the two Claude CLI rows is the ASCII `#1844 section C`.

## Baseline (re-measured 2026-12-14: 42 hits — src 35, tools 6, tests 1)

| Owner | File:line | Function | C901 |
|---|---|---|---|
| #1885 | `src/mcp_coder/cli/commands/verify.py:93` | `_run_verify` | 44 |
| #1885 | `src/mcp_coder/cli/commands/verify_toolkit_rows.py:185` | `toolkit_rows` | 20 |
| #1885 | `src/mcp_coder/cli/commands/verify_exit_code.py:6` | `_compute_exit_code` | 16 |
| #1893 | `src/mcp_coder/cli/commands/check_branch_status.py:180` | `execute_check_branch_status` | 16 |
| #1887 | `src/mcp_coder/workflows/implement/core.py:129` | `run_implement_workflow` | 37 |
| #1887 | `src/mcp_coder/workflows/implement/core.py:208` | `body` (nested) | 31 |
| #1887 | `src/mcp_coder/workflows/implement/task_processing.py:220` | `_run_task` | 22 |
| #1888 | `src/mcp_coder/workflows/review/core.py:84` | `run_review_workflow` | 30 |
| #1888 | `src/mcp_coder/workflows/review/core.py:123` | `body` (nested) | 29 |
| #1886 | `src/mcp_coder/workflows/create_plan/core.py:78` | `run_create_plan_workflow` | 19 |
| #1886 | `src/mcp_coder/workflows/create_plan/core.py:118` | `body` (nested) | 18 |
| #1890 | `src/mcp_coder/workflows/rebase.py:215` | `run_rebase_workflow` | 36 |
| #1891 | `src/mcp_coder/workflow_steps/merge.py:317` | `run_auto_merge` | 24 |
| #1891 | `src/mcp_coder/workflows/coordinator/cycle.py:470` | `_run_cycle` | 17 |
| #1891 | `src/mcp_coder/workflow_utils/commit_operations.py:98` | `generate_commit_message_with_llm` | 16 |
| #1892 | `src/mcp_coder/llm/providers/langchain/agent.py:293` | `run_agent_stream` | 32 |
| #1892 | `src/mcp_coder/llm/formatting/formatters.py:90` | `print_stream_event` | 23 |
| #1892 | `src/mcp_coder/llm/providers/langchain/_agent_mode.py:129` | `_ask_agent_stream` | 21 |
| #1892 | `src/mcp_coder/llm/providers/langchain/_provider_checks.py:259` | `check_provider` | 16 |
| #1892 | `src/mcp_coder/llm/types.py:169` | `add` | 16 |
| #1893 | `src/mcp_coder/icoder/ui/widgets/input_area.py:121` | `_on_key` | 29 |
| #1893 | `src/mcp_coder/workflows/vscodeclaude/session_restart.py:209` | `restart_closed_sessions` | 27 |
| #1893 | `src/mcp_coder/hub/core/assess/next_action.py:268` | `_action` | 20 |
| #1893 | `src/mcp_coder/utils/folder_deletion.py:276` | `safe_delete_folder` | 18 |
| #1893 | `src/mcp_coder/toolkits/command/config.py:223` | `_parse_step` | 18 |
| #1893 | `src/mcp_coder/workflows/vscodeclaude/status.py:417` | `status_rows` | 17 |
| #1893 | `src/mcp_coder/prompt_sources.py:107` | `_load_content` | 16 |
| #1894 | `tools/mlflow/inspect_mlflow_run.py:93` | `print_tool_trace` | 33 |
| #1894 | `tools/safe_delete_folder.py:510` | `_delete_folder` | 31 |
| #1894 | `tools/workflow_timing/extract_llm_timing.py:197` | `analyse_turn` | 29 |
| #1894 | `tests/llm/providers/langchain/conftest.py:146` | `_mock_langchain_modules` | 28 |
| #1894 | `tools/mlflow/analyze_bash_commands.py:108` | `classify_purpose` | 22 |
| #1894 | `tools/safe_delete_folder.py:820` | `_retry_pending` | 21 |
| #1894 | `tools/safe_delete_folder.py:932` | `main` | 18 |
| #1879 | `src/mcp_coder/jenkins_tools/watch.py:152` | `watch` | 137 |
| #1879 | `src/mcp_coder/jenkins_tools/watch.py:607` | `poll` | 27 |
| #1879 | `src/mcp_coder/jenkins_tools/watch_cli.py:37` | `main` | 21 |
| #1766 | `src/mcp_coder/cli/main.py:357` | `main` | 31 |
| #1766 | `src/mcp_coder/cli/commands/prompt.py:33` | `execute_prompt` | 23 |
| #1766 | `src/mcp_coder/cli/commands/icoder.py:54` | `execute_icoder` | 20 |
| #1844 section C | `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py:92` | `ask_claude_code_cli_stream` | 17 |
| #1844 section C | `src/mcp_coder/llm/providers/claude/claude_code_cli.py:331` | `ask_claude_code_cli` | 16 |

Five `def` lines already carry a `# pylint: disable=...` (append the `noqa` after it):
`next_action.py` `_action`, `task_processing.py` `_run_task`, `merge.py` `run_auto_merge`,
`commit_operations.py` `generate_commit_message_with_llm`,
`inspect_mlflow_run.py` `print_tool_trace`.

## Files created / modified

No folders or modules are created. Modified:

- `pyproject.toml` — `select` gains `"C901"`; new `[tool.ruff.lint.mccabe]` table (step 1).
- The 36 source files of the baseline table above — one comment per listed `def` line,
  42 comments total (step 1):
  - `src/mcp_coder/cli/main.py`
  - `src/mcp_coder/cli/commands/` — `verify.py`, `verify_toolkit_rows.py`,
    `verify_exit_code.py`, `check_branch_status.py`, `prompt.py`, `icoder.py`
  - `src/mcp_coder/workflows/` — `implement/core.py`, `implement/task_processing.py`,
    `review/core.py`, `create_plan/core.py`, `rebase.py`, `coordinator/cycle.py`,
    `vscodeclaude/session_restart.py`, `vscodeclaude/status.py`
  - `src/mcp_coder/workflow_steps/merge.py`, `src/mcp_coder/workflow_utils/commit_operations.py`
  - `src/mcp_coder/llm/` — `providers/langchain/agent.py`, `providers/langchain/_agent_mode.py`,
    `providers/langchain/_provider_checks.py`, `formatting/formatters.py`, `types.py`,
    `providers/claude/claude_code_cli_streaming.py`, `providers/claude/claude_code_cli.py`
  - `src/mcp_coder/icoder/ui/widgets/input_area.py`, `src/mcp_coder/hub/core/assess/next_action.py`,
    `src/mcp_coder/utils/folder_deletion.py`, `src/mcp_coder/toolkits/command/config.py`,
    `src/mcp_coder/prompt_sources.py`
  - `src/mcp_coder/jenkins_tools/watch.py`, `src/mcp_coder/jenkins_tools/watch_cli.py`
  - `tools/mlflow/inspect_mlflow_run.py`, `tools/mlflow/analyze_bash_commands.py`,
    `tools/safe_delete_folder.py`, `tools/workflow_timing/extract_llm_timing.py`
  - `tests/llm/providers/langchain/conftest.py`
- `docs/repository-setup/quality-and-security-checks.md` — Overview Lint row and Lint
  section name `C901` (step 2).
- `.claude/knowledge_base/python.md` — one Conventions line (step 2).

## Steps

1. [step_1.md](./step_1.md) — enable `C901` at 15 and add the 42-entry `noqa` baseline.
2. [step_2.md](./step_2.md) — document the gate (quality-checks doc, knowledge base).
