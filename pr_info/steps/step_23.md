# Step 23 — Extract the remaining sections from `_run_verify`

Read `pr_info/steps/summary.md` first (design changes 5 and 6). Extract function, behaviour unchanged: each
inline section of `_run_verify` becomes one section function in its package module; `_run_verify` becomes a
top-to-bottom script of section calls and its `# noqa: C901` goes.

## LLM prompt

> Implement step 23 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_23.md`.
> Extract each inline section of `_run_verify` (`verify/command.py`) into a function in its section module.
> Output, ordering and streaming stay identical. Remove the `noqa: C901` of `_run_verify`; no new one. One commit.

## WHERE / WHAT

All in `src/mcp_coder/cli/commands/verify/`; every function takes `out` plus plain arguments and returns only
what later steps need.

```python
# config.py
def print_config_section(probes: VerifyProbes, out: SectionBuilder) -> None
# prompts.py
def print_prompts_section(project_dir: Path, active_provider: str, probes: VerifyProbes, out: SectionBuilder) -> None
# git_github.py
def print_git_github_sections(project_dir: Path, probes: VerifyProbes, out: SectionBuilder) -> dict[str, Any]  # github_result (hints)
# jenkins.py
def print_jenkins_sections(probes: VerifyProbes, out: SectionBuilder) -> None
# claude.py
def print_claude_section(active_provider: str, probes: VerifyProbes, out: SectionBuilder) -> dict[str, Any] | None  # claude_result when active
# llm_provider.py
_LANGCHAIN_WARN_KEYS: frozenset[str]
def print_llm_provider_sections(args, active_provider: str, source: str, mcp_config: str | None,
                                probes: VerifyProbes, out: SectionBuilder) -> dict[str, Any] | None  # langchain_result
# mcp.py
def print_mcp_sections(args, project_dir: Path, active_provider: str, mcp_config: str | None,
                       env_vars: dict[str, str], probes: VerifyProbes, out: SectionBuilder) -> bool | None  # mcp_config_ok
# llm_test.py — returns the timestamp taken after the smoke test, before the test prompt (as today)
def print_llm_test_section(project_dir: Path, active_provider: str, mcp_config: str | None, env_vars: dict[str, str],
                           settings_file: str | None, probes: VerifyProbes, out: SectionBuilder) -> datetime.datetime
# mlflow_section.py
_MLFLOW_WARN_KEYS: frozenset[str]
def print_mlflow_section(since: datetime.datetime, probes: VerifyProbes, out: SectionBuilder) -> None
# install_hints.py
def print_install_instructions(results: list[dict[str, Any]], out: SectionBuilder) -> None
```

`project_dir` resolution, `resolve_llm_method`, settings path, `scan_claude_settings_env`, MCP config path and
`prepare_llm_environment` stay in the script as plain local variables.

## HOW

- Streaming unchanged: `print_llm_provider_sections` closes LLM PROVIDER before `probes.verify_langchain`;
  `print_llm_test_section` opens LLM TEST before the smoke test.
- `_DropUnexpandedWarnings` add/remove stays one `try`/`finally` inside `print_mcp_sections`.
- `_MLFLOW_WARN_KEYS` moves into `mlflow_section.py`; `_LANGCHAIN_WARN_KEYS` into `llm_provider.py`.
- Each new function at C901 ≤ 15; split further inside its module if needed.

## ALGORITHM (`_run_verify` after the step)

```
_print_environment_section; print_config_section; project_dir, provider, source = ...
print_prompts_section; claude_env = scan(...); _print_project_section; blocked = provider == "claude" and bool(claude_env[0])
mcp_config, env_vars = probes.resolve_mcp_config_path(...), probes.prepare_llm_environment(...); _print_file_access_section
github = print_git_github_sections; print_jenkins_sections; claude = print_claude_section; langchain = print_llm_provider_sections
mcp_ok = print_mcp_sections
since = print_llm_test_section(...) if mcp_ok is not False and not blocked else datetime.now(UTC)  # MLflow keeps since= when skipped
print_mlflow_section(since); print_install_instructions([r for r in (github, langchain, claude) if r])
```

## DATA

Return values as listed; no shared context object.

## Tests

- Existing end-to-end tests pass unchanged (output identical).
- Add one unit test per new section function only where a branch was not covered before (e.g. Claude available
  but inactive line, no Jenkins config → no section).
