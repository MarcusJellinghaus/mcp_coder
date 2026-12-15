# Summary — #1885 refactor(verify): exit code from the printed rows, injected probes, one module per section

Parent epic: #1884 (every function at C901 ≤ 15). Blockers #1883 and mcp-workspace#498/#499 are merged; the installed
mcp-workspace already renders failed warning-severity rows as `[WARN]`.

Paths are relative to `src/mcp_coder/cli/commands/` unless they start with a top-level folder.

## Goal

- `verify` exits 1 **if and only if** it prints an `[ERR]` row.
- Domain calls (network, subprocess, home-directory config) are injected through one `VerifyProbes` object;
  tests pass fakes instead of `patch("…commands.verify.<name>")`.
- `verify.py` + 9 `verify_*.py` modules become the package `cli/commands/verify/`, one module per section;
  tests mirror it under `tests/cli/commands/verify/`.
- `_run_verify` (C901 44), `_compute_exit_code` (16) and `toolkit_rows` (20) end at C901 ≤ 15 or are gone;
  their `# noqa: C901` comments are removed.

## Architectural / design changes

### 1. Exit code = "was an `[ERR]` row printed?"

| Before | After |
|---|---|
| `_run_verify` keeps ~10 `*_ok` flags; `_compute_exit_code` (16 parameters, 15 rules) re-decides which failures count | `RecordingSectionBuilder(SectionBuilder)` overrides `add()` and sets one flag when a `Row` carries `STATUS_SYMBOLS["failure"]`; `execute_verify` returns `out.exit_code` |
| Exit-neutral failures printed as `[ERR]` | Exit-neutral failures printed as `[WARN]` |

`SectionBuilder.section()` calls `add()`, so every row passes the recorder. Section printers no longer return ok flags
(`_print_project_section`, `_print_file_access_section`, `_format_tools_exposed_section`; step 4). Row helpers
(`toolkit_rows`, `setup_rows`, …) keep their `bool` return (tested, harmless).

### 2. One test seam; callers unchanged

```
execute_verify(args, *, probes=None) -> int:         # only public entry point; callers pass args only
    out = RecordingSectionBuilder()      # not `with … as out`: SectionBuilder.__enter__ returns SectionBuilder (mypy)
    with out:
        _run_verify(args, out, probes or real_probes())
    return out.exit_code
```

The optional keyword-only `probes` (step 19) lets one direct test cover `execute_verify`'s exit-code wiring with fake
probes; `cli/main.py` and `cli/commands/__init__.py` keep calling `execute_verify(args)`.

Tests call `_run_verify` through one helper `run_verify(probes=None, **arg_overrides) -> int`
(tests/…/conftest). The helper passes a test-side spy subclass of `RecordingSectionBuilder` that also keeps
every `Row`, and asserts the invariant on every call:
`exit_code == (1 if any(row.marker == STATUS_SYMBOLS["failure"]) else 0)`. Every end-to-end test gets the
invariant for free; it compares row markers, never the substring `[ERR]`.

### 3. Injected probes

`VerifyProbes` — a frozen dataclass of callables (`Callable[..., <return type>]`). `real_probes()` builds it from the
real functions; LangChain probes import their target on call (lazy imports stay lazy). Tests build fakes with
`fake_probes(**overrides)`, every probe defaulting to an OK `MagicMock` (also fixes #1696).
`dataclasses.replace(real_probes(), …)` serves the integration test.

| Field | Real function |
|---|---|
| `verify_config` | `utils.user_config.verify_config` |
| `verify_git` | `mcp_workspace_git.verify_git` |
| `verify_github` | `mcp_workspace_github.verify_github` |
| `github_security_rows` | `mcp_workspace_github.github_security_rows` |
| `verify_jenkins` | `jenkins_operations.verify_jenkins.verify_jenkins` |
| `verify_claude` | `llm.providers.claude.claude_cli_verification.verify_claude` |
| `find_claude_executable` | `llm.providers.claude.claude_executable_finder.find_claude_executable` |
| `parse_claude_mcp_list` | `utils.mcp_verification.parse_claude_mcp_list` |
| `verify_langchain` | lazy `llm.providers.langchain.verification.verify_langchain` |
| `verify_mcp_servers` | lazy `llm.providers.langchain.verification.verify_mcp_servers` (raises `ImportError` on call when extras missing) |
| `load_langchain_config` | lazy `llm.providers.langchain._config_source._load_langchain_config` (readiness warning) |
| `prompt_llm` | `llm.interface.prompt_llm` (test prompt) |
| `mcp_edit_smoke` | `partial(_run_mcp_edit_smoke_test, prompt_llm=prompt_llm)` → `Row` |
| `verify_mlflow` | `llm.mlflow_verify.verify_mlflow` |
| `verify_toolkit` | `utils.toolkit_runner.verify_toolkit` |
| `diagnose_setup` | `install.setup_state.diagnose_setup` (new, step 6) |
| `resolve_llm_method` | `cli.utils.resolve_llm_method` |
| `resolve_mcp_config_path` | `cli.utils.resolve_mcp_config_path` |
| `resolve_claude_settings_path` | `cli.utils.resolve_claude_settings_path` |
| `prepare_llm_environment` | `llm.env.prepare_llm_environment` |
| `verify_file_access` | `mcp_workspace.verify_file_access` |
| `lookup_reference_projects` | `_lookup_reference_projects` (file-access section) |
| `find_context_claude_md` | `cli.utils.find_context_claude_md` |
| `package_version` | `importlib.metadata.version` |

Project files are read for real; tests use `tmp_path` as `project_dir`.

### 4. Rule: the verify package renders, probe code lives outside it

Two modules whose own tests patch internals move out of `cli/commands` so no test patches a name inside the
verify package:
- `verify_jenkins.py` → `jenkins_operations/verify_jenkins.py` (pure move; its docstring already calls the CLI
  location a deliberate exception).
- `_static_problems` / `_setup_state` of `verify_setup.py` → `install/setup_state.py`, behind one new
  `diagnose_setup()`; `setup_rows` keeps the rendering.

### 5. One readable script

`_run_verify` stays a top-to-bottom sequence of section calls. Dependencies are local variables and `if`s:
no LLM TEST on a malformed `.mcp.json` or a blocked Claude settings override; MLflow's `since=` is the timestamp
taken before LLM TEST (also when it is skipped); the provider decides the order of the two MCP sections.
No shared context object, no list of checks. A new check = one section function + one line in the script.

### 6. Package layout `cli/commands/verify/`

| Module | Content (origin) |
|---|---|
| `__init__.py` | docstring only (#1845); does **not** import `execute_verify` |
| `command.py` | `execute_verify`, `_run_verify` script (`verify.py`) |
| `probes.py` | `VerifyProbes`, `real_probes()` (`verify_probes.py`, step 7) |
| `formatting.py` | `_format_section`, `_LABEL_MAP`, `_looks_like_key`, `RecordingSectionBuilder` (`verify_formatting.py`) |
| `environment.py` | ENVIRONMENT (`verify_sections.py`) |
| `config.py` | CONFIG section, retired env-var warning |
| `prompts.py` | PROMPTS section, `_prompt_source` |
| `project.py` | `_print_project_section`, `_format_code_row` |
| `project_toolkit.py` | toolkit rows, `check_type_hints_row` (`verify_toolkit_rows.py`) |
| `project_setup.py` | `setup_rows`, `claude_settings_rows` (`verify_setup.py`) |
| `project_keys.py` | key warnings (`verify_project_keys.py`) |
| `file_access.py` | FILE ACCESS, `_lookup_reference_projects`, `_reference_project_args` |
| `git_github.py` | GIT, GITHUB, GITHUB SECURITY |
| `jenkins.py` | JENKINS, JENKINS JOBS (rendering only) |
| `claude.py` | BASIC VERIFICATION / Claude CLI availability line |
| `llm_provider.py` | LLM PROVIDER, EFFECTIVE CONFIG, LLM PROVIDER DETAILS, readiness warning, `_PROVIDER_ENV_*` |
| `mcp.py` | MCP CONFIG, `_load_mcp_json`, `_validate_mcp_config`, `_DropUnexpandedWarnings`, both MCP SERVERS sections, MCP CONFIG WARNINGS |
| `llm_test.py` | LLM TEST, test prompt, `_format_tools_exposed_section` |
| `mcp_edit_smoke.py` | smoke test (`verify_mcp_edit_smoke.py`) |
| `mlflow_section.py` | MLFLOW + its marker mapping (`installed` / `enabled` → `[WARN]`) |
| `install_hints.py` | INSTALL INSTRUCTIONS, `_collect_install_hints`, `_install_instructions` (`verify_exit_code.py`) |

Every file stays under 750 lines.

### 7. Tests

- `tests/cli/commands/verify/` mirrors the package; `__init__.py` + `conftest.py` (holds `fake_probes`,
  `run_verify`, `_make_args`, the spy builder).
- End-to-end tests (`run_verify`) are named `test_command_<topic>.py`; unit tests `test_<module>[_<topic>].py`.
- A guard test fails on any patch of a name inside the verify modules: a string literal naming
  `mcp_coder.cli.commands.verify…`, a `patch.object(` / `monkeypatch.setattr(` on a verify module object, or an
  `f"{<verify module>.__name__}.…"` target (step 19).

## Output changes (deliberate)

| Situation | Today | After |
|---|---|---|
| Claude active, Claude MCP list unreadable (parse ran, returned `None`) | no row, exit 1 | `[ERR]` row in MCP SERVERS (via Claude Code), generic text, exit 1 |
| MLflow not installed | `[ERR]`, exit 0 | `[WARN]` (pip hint kept), exit 0 |
| MLflow disabled | `[ERR]`, exit 0 | `[WARN]`, exit 0 |
| Failures in a "for completeness" MCP section | `[ERR]`, exit 0 | `[WARN]`, exit 0 |
| ENVIRONMENT: required package missing | `[ERR]`, exit 0 | `[WARN]`, exit 0 |
| `--check-models`: `available_models` fails | `[ERR]`, exit 0 | `[WARN]`, exit 0 |
| `langchain_core` missing | `[ERR]`, not counted | `[ERR]`, counted → exit 1 |
| GitHub host unreachable | only `[WARN]`, exit 0 | unchanged |

Unchanged: "Claude MCP list unreadable" while LangChain is active (for-completeness section) prints no row; a
malformed `.mcp.json` skips the parse (MCP CONFIG's `[ERR]` explains the exit).

## Audit: `_compute_exit_code` rules → the row that shows them (analytical; step 3 tests confirm)

| Rule | Row that shows it |
|---|---|
| `config_has_error` | CONFIG row from an entry with `status="error"` (`verify_config` sets `has_error` only next to one) |
| `mcp_config_ok is False` | MCP CONFIG `.mcp.json [ERR]` |
| `not prompts_ok` | PROMPTS `System/Project prompt [ERR] … configured but not found` |
| `not project_ok` | any PROJECT `[ERR]` (computed from rows) |
| `not file_access_ok` | any FILE ACCESS `[ERR]` (mcp-workspace formatter) |
| `not test_prompt_ok` | LLM TEST `Test prompt [ERR] FAILED (…)` |
| GitHub `overall_ok` False | GITHUB error-severity `[ERR]` (mcp-workspace ≥ #499) |
| Git `overall_ok` False | GIT error-severity `[ERR]` |
| `jenkins_ok is False` | JENKINS / JENKINS JOBS `[ERR]` |
| Claude `overall_ok` (Claude active) | BASIC VERIFICATION `Claude CLI Found` / `Executable Works` / `API Integration` `[ERR]` |
| LangChain `overall_ok` (LangChain active) | LLM PROVIDER DETAILS `[ERR]`: backend, backend package, contract findings, Ollama rows, MCP adapters, LangGraph |
| LangChain `mcp_result` (LangChain active) | MCP SERVERS (via langchain-mcp-adapters) `[ERR]` |
| `claude_mcp_ok is False` (Claude active) | MCP SERVERS (via Claude Code) `[ERR]`; `None` had **no row** → new row (step 2) |
| `tools_exposed_ok is False` | LLM TEST `Tools exposed to model [ERR]` |
| MLflow enabled and broken | MLFLOW `[ERR]` on tracking URI / connection / experiment / artifact location / tracking data |

`[ERR]` rows not counted today: the rows of the output-changes table, plus LangChain "unscoped" `model` /
`api_key` — those only occur together with a counted `backend` `[ERR]`, so no exit change.

## Constraints kept

- Streaming: LLM PROVIDER closes before `verify_langchain`; LLM TEST opens before the smoke test.
- `_DropUnexpandedWarnings` add/remove around `verify_mcp_servers` stays one `try`/`finally`.
- Lazy LangChain imports (`# noqa: PLC0415  # provider loading`) stay lazy inside the probes.
- Symbols come from `STATUS_SYMBOLS`; the exit code is derived from row markers.
- `test_verify_alignment.py` keeps passing.
- #1766's registry names `execute_verify`'s module as a string; whichever issue lands second updates it.
- Hub: `repo_extras._verify_run` uses the exit code; the `langchain_core` change shows there; no code change.

## Files

**Created**
- `src/mcp_coder/cli/commands/verify/` — `__init__.py`, `command.py`, `probes.py`, `formatting.py`, `environment.py`,
  `config.py`, `prompts.py`, `project.py`, `project_toolkit.py`, `project_setup.py`, `project_keys.py`,
  `file_access.py`, `git_github.py`, `jenkins.py`, `claude.py`, `llm_provider.py`, `mcp.py`, `llm_test.py`,
  `mcp_edit_smoke.py`, `mlflow_section.py`, `install_hints.py`
- `src/mcp_coder/jenkins_operations/verify_jenkins.py` (moved)
- `src/mcp_coder/cli/commands/verify_probes.py` (step 7; moves into the package in step 20)
- `tests/cli/commands/verify/` — `__init__.py`, `conftest.py`, mirrored test files, `test_no_patch_targets.py`
- `tests/jenkins_operations/test_verify_jenkins.py` (moved)

**Modified**
- `src/mcp_coder/install/setup_state.py` (`diagnose_setup`), `tests/install/test_setup_state.py`
- `src/mcp_coder/cli/main.py`, `src/mcp_coder/cli/commands/__init__.py`
- `src/mcp_coder/jenkins_operations/client_base.py` (comment naming the moved module)
- `tests/conftest.py`, `tests/cli/commands/conftest.py`, `tests/cli/commands/test_auth_error_display.py`,
  `tests/test_pyproject_config.py`, `tests/utils/test_no_toolkit_error.py`,
  `tests/llm/providers/langchain/test_langchain_{base_url_shape,contract_rows,verification}.py`,
  `tests/integration/test_verify_llm_integration.py`
- `vulture_whitelist.py`, `.large-files-allowlist` (only if an entry names a moved file)
- `docs/repository-setup/github.md`, `docs/cli-details.md`, `docs/architecture/toolkit-interface.md`,
  `docs/configuration/optional-dependencies.md`

**Deleted** (content moved): `verify.py`, `verify_exit_code.py`, `verify_file_access_section.py`, `verify_formatting.py`,
`verify_jenkins.py`, `verify_mcp_edit_smoke.py`, `verify_project_keys.py`, `verify_sections.py`, `verify_setup.py`,
`verify_toolkit_rows.py`, `verify_probes.py`; `tests/cli/commands/test_verify*.py` (moved into `verify/`).

## Steps

| # | Step | Issue step |
|---|---|---|
| 1 | Exit-neutral failures render `[WARN]`; `docs/repository-setup/github.md` #499 fix | 1 |
| 2 | "Claude MCP list unreadable" `[ERR]` row | 1 |
| 3 | Recording builder decides the exit code; `_compute_exit_code` removed; invariant helper; audit table for the PR | 1 |
| 4 | Section printers stop returning ok flags; tests check a recording builder instead | 1 |
| 5 | Move `verify_jenkins` to `jenkins_operations` | 2 (prep) |
| 6 | Move the setup diagnosis to `install/setup_state.diagnose_setup` | 2 (prep) |
| 7 | `VerifyProbes`, `real_probes`, `fake_probes`; script and helpers call probes | 2 |
| 8 | Convert exit-code tests to fake probes; conversion recipe | 2 |
| 9 | Convert `test_verify.py` | 2 |
| 10 | Convert command, resolve-LLM and integration-style tests | 2 |
| 11 | Convert orchestration tests | 2 |
| 12 | Convert section-wiring, Jenkins and GitHub security tests | 2 |
| 13 | Convert MCP orchestration and MCP servers tests | 2 |
| 14 | Convert MCP config-warnings and MCP edit smoke (`execute_verify`) tests | 2 |
| 15 | Convert `test_verify_alignment.py` | 2 |
| 16 | Convert required-servers and LLM TEST section tests | 2 |
| 17 | Convert CONFIG and PROMPTS section tests | 2 |
| 18 | Convert project, file-access and unit tests to injected callables | 2 |
| 19 | Remove legacy patch surface; guard test; `execute_verify(probes=)` seam and direct test | 2 |
| 20 | Create the `verify/` package (command, probes) and move the tests folder | 3 |
| 21 | Move formatting, environment, config, prompts, project modules | 3 |
| 22 | Move file access, MCP, LLM, smoke, install-hints modules; delete `verify_sections.py` | 3 |
| 23 | Extract the remaining sections from `_run_verify` | 3 |
| 24 | Split `toolkit_rows` | 3 |
| 25 | Docs | 3 |
