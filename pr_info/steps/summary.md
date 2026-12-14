# #1860 — pylint only in CI, ruff while developing

## Goal

pylint left the local check gates upstream (mcp-tools-py#339: `check@quick` and
`check@standard` = mypy + ruff; pylint only at `check@full`). This PR is the mcp_coder side:

1. CI runs pylint on **every push** (with `--jobs 0`), not only on the PR.
2. ruff takes more of pylint's ground: `select` gets `PLE` and `PLW`; all 25 hits fixed or
   suppressed with a reason.
3. Rules text, docs and test mocks stop saying that the local gates or rebase run pylint.

## Architectural / design changes

- **Check placement.** Before: pylint ran locally (`implement_final` gate, `mcp-coder rebase`,
  automated rebase via `check@standard`) and in CI as a PR-only "backup". After: pylint is a
  CI first-line (push) check only. The local gates run mypy + ruff + pytest. The model calls
  `run_pylint_check` only when CI reports a pylint finding or when the issue or user asks.
- **Lint ownership.** ruff owns `PLE` + `PLW` (the stable rules; with
  `explicit-preview-rules = true` no preview rule is enabled). pylint `W0603`
  (global-statement) is disabled in `[tool.pylint.messages_control]` as "owned by ruff
  PLW0603", the same pattern as `W0611` → ruff `F401`. Each `global` site then carries one
  suppression (`# noqa: PLW0603  # <reason>`), not two.
- **`PL` as a whole stays off**: it would enable `PLR`, pylint's refactor category, which is
  off here (#1163).
- **One small code change.** `hub/ui/tree_model.py::_bold()` becomes an
  `functools.lru_cache(maxsize=1)` function like `_qcolor` next to it; the module-level
  `_BOLD` global goes. Every other `global` keeps its module-level state (tests reset or
  patch it).
- **No new runtime behaviour.** `PLW2901` fixes are loop-variable renames; rebase grants
  already follow the toolkit (`rebase_permissions.py` reads `llm_permissions`), only the
  test mocks are aligned.
- **Unchanged:** `[tool.mcp-tools-py] pylint-timeout = 600` (still used by direct
  `run_pylint_check` calls and `check@full`); the CI job name `pylint`; its install
  `.[dev,langchain,hub]` and the Qt libs script. `--jobs 0` goes on the CI command, never
  in `[tool.pylint.*]` (mcp-tools-py#333 reads `jobs` from `pyproject.toml` for local runs).

## Steps

| Step | Commit | Content |
|---|---|---|
| 1 | ruff `PLE`/`PLW` | `pyproject.toml` select + pylint `W0603` disable; fix all 25 hits; drop stale `noqa: PLW0127` |
| 2 | pylint on every push | `ci.yml` move + `--jobs 0` + comments; CI-facing docs |
| 3 | local gates without pylint | rebase test mocks; CLAUDE.md, `knowledge_base/python.md`; gate/toolkit docs |

## Files modified (none created besides `pr_info/steps/*`)

Step 1:
- `pyproject.toml`
- `src/mcp_coder/hub/ui/tree_model.py`
- `src/mcp_coder/llm/mlflow_logger.py`
- `src/mcp_coder/utils/ssl_setup.py`
- `src/mcp_coder/utils/toolkit_runner.py`
- `src/mcp_coder/workflows/vscodeclaude/detection.py`
- `src/mcp_coder/hub/ui/delegate.py`
- `src/mcp_coder/install/_phases.py`
- `src/mcp_coder/llm/providers/langchain/_mcp_tools.py`
- `src/mcp_coder/toolkits/command/config.py`
- `tests/llm/providers/claude/test_bash_grants_integration.py`
- `tests/integration/test_verify_llm_integration.py`
- `tools/mlflow/_source_transcripts.py`, `tools/mlflow/analyze_bash_commands.py`,
  `tools/mlflow/analyze_permission_events.py`, `tools/mlflow/get_mlflow_config.py`
- `tools/workflow_timing/build_timeline.py`, `tools/workflow_timing/extract_llm_timing.py`

Step 2:
- `.github/workflows/ci.yml`
- `docs/repository-setup/quality-and-security-checks.md`
- `docs/repository-setup/python.md`
- `docs/architecture/enforcement.md`

Step 3:
- `tests/workflows/rebase/test_rebase_permissions.py`
- `tests/cli/commands/test_rebase.py`
- `.claude/CLAUDE.md`
- `.claude/knowledge_base/python.md`
- `docs/configuration/toolkits.md`
- `docs/migration/multi-language.md`
- `docs/architecture/architecture.md`
- `docs/repository-setup/claude-code.md`
- `docs/processes-prompts/refactoring-guide.md`

## Outside the steps

- **Propagation** (issue scope 4): already filed, each citing #1860 — mcp-tools-py#336,
  mcp-workspace#496, mcp-coder-utils#98, mcp-tools-sql#111, agent-workbench#40 (CI move or
  `--jobs 0`, ruff `PLE` + `PLW` with that repo's hits re-measured and fixed, the rules
  text, copying `.claude/knowledge_base/python.md` from mcp_coder's `main` after #1860
  merges). AutoRunner stays unchanged by decision. The implement workflow must not file
  these issues again.
- **After merge** (not doable with MCP tools): check the `pylint` job on a feature-branch
  push and its duration; check the `protect main` ruleset's required checks.
