# Step 8 — Convert the exit-code tests to fake probes (holds the conversion recipe)

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.
Steps 8–17 convert the end-to-end verify tests a few files at a time; each of them uses the **conversion recipe**
below.

## LLM prompt

> Implement step 8 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_8.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe. Every converted test keeps asserting what it asserts today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_exit_codes.py`, `test_verify_exit_codes_git.py`, `test_verify_exit_codes_github.py`
- `tests/cli/commands/test_verify_exit_code_orchestration.py`
- `tests/cli/commands/test_auth_error_display.py` (`TestVerifyAuthDisplay`)

## Conversion recipe (used by steps 8–17)

Probe vs `tmp_path` follows the issue's Q1 decision: network, subprocess and home-directory config are probes;
project files are read for real from `tmp_path`.

| Today | After |
|---|---|
| `patch(f"{_VERIFY}.<probe name>", return_value=X)` | probe: `fake_probes(<field>=MagicMock(return_value=X))` |
| `patch(f"{_LC_VERIFY}.verify_mcp_servers" / "verify_langchain", …)` | probe: `verify_mcp_servers=` / `verify_langchain=` |
| `patch(f"{_LC_CONFIG}._load_langchain_config", …)` | probe: `load_langchain_config=` |
| `patch("…verify_mcp_edit_smoke.prompt_llm")` / `patch(f"{_VERIFY}._run_mcp_edit_smoke_test")` | probe: `mcp_edit_smoke=` |
| `patch("…verify_sections.version", …)` | probe: `package_version=` |
| `find_context_claude_md` patches | probe: `find_context_claude_md=` |
| `patch(f"{_VERIFY}._validate_mcp_config", return_value=(True, …))` | `tmp_path`: write a real `tmp_path / ".mcp.json"`; probe `resolve_mcp_config_path=MagicMock(return_value=str(path))`. A malformed case writes malformed JSON |
| `patch(f"{_VERIFY}.load_prompts", return_value=(…, PromptsConfig(system_prompt=S, project_prompt=P, claude_system_prompt_mode=M)))` | `tmp_path` (project file): write `tmp_path / "pyproject.toml"` with `[tool.mcp-coder.prompts]` `system-prompt = S`, `project-prompt = P`, `claude-system-prompt-mode = M` (omit unset keys) and create the referenced prompt files under `tmp_path`; no table → shipped defaults. Assertions on prompt content length use the written files |
| `patch(f"{_VERIFY}.is_claude_md", return_value=True)` + `patch(f"{_VERIFY}.get_project_prompt_path", …)` | `tmp_path` (project file): `project-prompt = "CLAUDE.md"` (or `.claude/CLAUDE.md`) in the prompts table and that file created in `tmp_path`; the real functions then report the Redundancy row |
| `patch(f"{_VERIFY}.required_mcp_servers", return_value=[…])` | `tmp_path` (project file): it reads the toolkit config (`llm_permissions(project_dir, "claude")`). Write the `[tool.mcp-coder.toolkit]` table that yields the list (mark the test `real_toolkit_config` when the root conftest's injected toolkit would change it). If a required list cannot be produced from project config, write one line to `pr_info/.blocked.txt` and stop |
| `patch(f"{_VERIFY}._format_mcp_section")` spy (`test_verify_orchestration.py:427`, asserts `list_mcp_tools=True` reaches it) | neither probe nor patch: `.mcp.json` in `tmp_path` + `verify_mcp_servers=` probe returning servers with `tool_names`; assert on the output that each tool renders on its own indented line (the `list_mcp_tools` layout) and, as a control, does not without the flag |
| `execute_verify(_make_args(**kw))` | `run_verify(probes, project_dir=str(tmp_path), **kw)` |
| mock call assertions (`mock.assert_called_once_with(...)`) | same assertion on the probe field (`probes.prompt_llm.assert_…`) |
| `main()` path (`test_verify_exit_code_orchestration.py`) | keep one test: `patch("mcp_coder.cli.main.execute_verify", return_value=1)` → `main()` returns 1; the scenarios run through `run_verify` |
| `verify_mcp_servers` raising `ImportError` (adapters missing) | probe with `side_effect=ImportError` |

Field names: see the probe table in `pr_info/steps/summary.md`. Patches of names outside the verify modules
(`sys.argv`, env vars via `monkeypatch`, `mcp_coder.jenkins_operations.*`, `mcp_coder.install.setup_state.*`) stay.

## WHAT

No new helpers beyond `fake_probes` / `run_verify` (step 7). Shared builders such as `_claude_ok()`,
`_langchain_ok()`, `_make_claude_result()` stay where they are.

## HOW (all conversion steps)

- Pass `project_dir=str(tmp_path)` so file reads stay in the test folder.
- Remove now-unused `_VERIFY` / `_LC_VERIFY` / `_LC_CONFIG` constants and imports from converted files.
- The autouse fixtures in `tests/cli/commands/conftest.py` stay (removed in step 19); they patch names the fakes bypass.

## ALGORITHM

None (mechanical conversion).

## DATA

None.

## Tests

- Test count per file unchanged (except the `main()`-path cases merged into one).
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
