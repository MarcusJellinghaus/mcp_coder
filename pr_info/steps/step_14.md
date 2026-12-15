# Step 14 — `execute_icoder` at C901 ≤ 15

## Goal
Use the shared project-dir helper from step 13 in `execute_icoder` and extract functions until C901 ≤ 15.
`icoder` keeps its own order (`Starting iCoder...` first; `TuiChecker` between Claude cwd and llm resolution)
and its boundary (`TuiPreflightAbort` → `e.exit_code`, `KeyboardInterrupt` → 1, `Exception` → 1 with traceback).

## WHERE
- `src/mcp_coder/cli/commands/icoder.py`; `noqa: C901` removed from `execute_icoder`
- Tests: icoder command tests (`tests/cli/commands/` and `tests/icoder/` files that call `execute_icoder`)

## WHAT
Private helpers, bodies moved verbatim:
```python
def _resolve_resume_log_path(args, project_dir: Path, provider: str) -> tuple[bool, Path | None]
    # (ok, path): ok=False after logging the .json / not-found errors → caller returns 1
def _build_langchain_permissions(config, mcp_config: str | None, env_vars, provider: str
    ) -> tuple[MCPManager | None, LangchainEnforcementGateway | None, ApprovalEngine | None, bool]
    # (mcp_manager, gateway, approval_engine, permission_degraded); all None/False unless langchain + mcp_config
def _build_frame_map(skills, provider: str, config) -> dict[str, SkillFrame]
```
(Use the real types already imported in `icoder.py`; `SkillFrame` under `TYPE_CHECKING` if it is not imported yet.)

## ALGORITHM
```
log OUTPUT "Starting iCoder..."
try:
    project_dir = resolve_existing_project_dir(...); None → return 1
    project_dir = resolve_claude_cwd(project_dir); TuiChecker().run_all_checks()
    provider / mcp_config / settings_file as today; setup_icoder_environment (own except → return 1)
    config = load_permission_config(project_dir); mcp_manager, gateway, engine, degraded = _build_langchain_permissions(...)
    ok, resume_log_path = _resolve_resume_log_path(...); not ok → return 1; session id as today
    registry / skills / frame_map = _build_frame_map(...) / register_skill_commands / service / app run — unchanged
except TuiPreflightAbort / KeyboardInterrupt / Exception — unchanged
```

## HOW
Extract only; keep every comment that explains a decision (D1/D2/D3/D9/D12, the `ENFORCE_SKILL_TOOLS` note)
with the code it describes. The `.importlinter` ignores for `cli.commands.icoder` stay valid (same imports).

## Tests (first)
- `_resolve_resume_log_path`: `.json` path → `(False, None)` + the "now expects a .jsonl" error; missing /
  non-`.jsonl` → `(False, None)` + "Log file not found"; valid `.jsonl` → `(True, path)`;
  `--continue-session` with no logs → `(True, None)` + "No previous sessions in this project.".
- `_build_langchain_permissions`: non-langchain provider or no `mcp_config` → `(None, None, None, False)`.
- Existing `execute_icoder` tests stay green unchanged.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_14.md`. Implement step 14 only: write the tests for
> the extracted helpers first, then use `resolve_existing_project_dir` in `execute_icoder` and extract the
> resume resolution, the langchain permission setup and the frame-map build into functions until
> `execute_icoder` is at C901 ≤ 15; remove its `noqa: C901`. Pure extract-function: output, order, log texts
> and exit codes unchanged.
