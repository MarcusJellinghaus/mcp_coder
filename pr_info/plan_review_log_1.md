# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_3.md:23 — medium — Step 3 makes `_print_project_section` / `_print_file_access_section` return None and `_format_tools_exposed_section` return rows only, but it neither lists nor gives a rewrite rule for the tests that depend on those return values. `test_verify_project_section.py::TestExecuteVerifyProjectExit::test_project_result_drives_exit_code` forces exit 1 by patching `return_value=False`, which no longer has any effect. The step must name these tests and replace the old check with `RecordingSectionBuilder().exit_code`/`.failed`. Affected files:
- `_print_project_section(...) is False` / `ok = ...`: `test_verify_project_section.py`, `test_verify_project_keys.py`, `test_verify_setup.py`, `test_verify_sections.py`, `tests/utils/test_no_toolkit_error.py`
- `ok = _print_file_access_section(...)`: `test_verify_file_access_section.py`
- `lines, ok = _format_tools_exposed_section(...)` unpacking: `test_verify_format_mcp_section.py`, `test_verify_label_map.py`

pr_info/steps/step_7.md:26 — medium — The conversion recipe (also in step_8.md:28) has no row for several `verify.py` names that tests patch today, which are neither probes nor fed through `tmp_path`. The issue's Q1 decision requires each to become a probe or a `tmp_path` fixture. Without a rule the implementer must invent one, and the step 10 guard fails on them:
- `load_prompts`, `is_claude_md`, `get_project_prompt_path` (`test_verify.py`, `test_verify_prompts_context.py`)
- `required_mcp_servers` (`test_verify_required_servers.py:45`)
- the `_format_mcp_section` spy (`test_verify_orchestration.py:427`)

pr_info/steps/step_8.md:11 — medium — Step 8 converts 16 test files (step 7: 13) in one commit, mechanically. The files include several large ones (e.g. `test_verify_alignment.py`, `test_verify_mcp_*`). That is too much for one LLM context and one fix-and-commit cycle; split each into 2–3 steps by file group.

pr_info/steps/summary.md:35 — low — `with RecordingSectionBuilder() as out: ... return out.exit_code` fails mypy. Upstream `SectionBuilder.__enter__` is annotated `-> "SectionBuilder"`, so `out` gets type `SectionBuilder` and has no `exit_code`. Use `out = RecordingSectionBuilder(); with out: ...` here and in step_3.md:54, as the step 3 `run_verify` algorithm already does.

pr_info/steps/step_4.md:17 — low — `tests/cli/commands/test_verify_jenkins_orchestration.py:9` imports `_BASE_URL, _DOCS` from `tests.cli.commands.test_verify_jenkins`. `move_file` will not rewrite that import; the step needs to name it.

pr_info/steps/step_10.md:49 — low — The guard regex only matches string literals that start with `mcp_coder.cli.commands.verify`. It misses `f"{verify_file_access_section.__name__}.verify_file_access"` (`test_verify_file_access_section.py:184`) and `patch.object(verify_sections, "version", ...)` (`test_verify_alignment.py:132`). So it does not enforce the done-when line "no test patches a name inside the verify package". Extend it to `patch.object(` / `monkeypatch.setattr(` on verify modules and to `.__name__}.` f-strings.

pr_info/steps/step_16.md:12 — low — The issue's Step 1 puts the `docs/repository-setup/github.md` #499 fix there because the doc is already wrong on `main`; the plan defers it to step 16. Move the github.md edit into step 1 or step 3.

pr_info/steps/summary.md:149 — low — The issue's Step 1 asks for the audit table to be recorded in the PR. The plan only keeps it in `summary.md`, and `pr_info/` is deleted later. Add a task in step 3 or 16 to copy the confirmed table into the PR description.

**Decisions**:

tasks

- In pr_info/steps/step_3.md, list every test that depends on the old return values and give a rewrite rule for each: replace `return_value=False` / `... is False` / `ok = ...` checks with `RecordingSectionBuilder().exit_code` / `.failed`. Cover `_print_project_section` in test_verify_project_section.py (including TestExecuteVerifyProjectExit::test_project_result_drives_exit_code), test_verify_project_keys.py, test_verify_setup.py, test_verify_sections.py and tests/utils/test_no_toolkit_error.py. Cover `_print_file_access_section` in test_verify_file_access_section.py. Cover the `lines, ok = _format_tools_exposed_section(...)` unpacking in test_verify_format_mcp_section.py and test_verify_label_map.py.
- In the conversion recipe in pr_info/steps/step_7.md (and its copy in step_8.md), add rows for the patched verify.py names the recipe does not cover. Say for each whether it becomes an injected probe or a `tmp_path` fixture, per the issue's Q1 decision: `load_prompts`, `is_claude_md`, `get_project_prompt_path` (test_verify.py, test_verify_prompts_context.py), `required_mcp_servers` (test_verify_required_servers.py:45), and the `_format_mcp_section` spy (test_verify_orchestration.py:427).
- Split the test-conversion work of pr_info/steps/step_7.md (13 files) and step_8.md (16 files) into smaller steps of a few files each, grouped by related test files, with the large files (test_verify_alignment.py, test_verify_mcp_*) in their own steps. Renumber the later steps and update summary.md to match.
- In pr_info/steps/summary.md:35 and pr_info/steps/step_3.md:54, replace `with RecordingSectionBuilder() as out: ... return out.exit_code` with `out = RecordingSectionBuilder()` followed by `with out: ...`. Upstream `SectionBuilder.__enter__` returns `SectionBuilder`, so the current form fails mypy.
- In pr_info/steps/step_4.md, state that `move_file` does not rewrite the `from tests.cli.commands.test_verify_jenkins import _BASE_URL, _DOCS` import at tests/cli/commands/test_verify_jenkins_orchestration.py:9, and add a task to update it to the new module path.
- In pr_info/steps/step_10.md, extend the guard so it also flags `patch.object(` / `monkeypatch.setattr(` calls on verify-package modules and `.__name__}.` f-string patch targets, e.g. test_verify_file_access_section.py:184 and test_verify_alignment.py:132. Without that it does not enforce 'no test patches a name inside the verify package'.
- Move the docs/repository-setup/github.md #499 fix from pr_info/steps/step_16.md into step 1 or step 3, as the issue's Step 1 requires.
- Add a task to pr_info/steps/step_3.md or step_16.md to copy the confirmed audit table from summary.md into the PR description before pr_info/ is deleted.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

pr_info/steps/step_18.md:36 — medium — After step 18, `execute_verify` (the only public entry point) has no hermetic test. `real_probes()` binds its imports inside the verify package, and the guard forbids patching there. The step-3 tests "execute_verify returns 1 / 0" (step_3.md:113) become `run_verify` tests under the step-7 recipe, and `main()` tests patch `execute_verify` out entirely. So a wrong `return out.exit_code` wiring would pass every test. Give `execute_verify` a test seam, e.g. an optional keyword-only `probes` argument that `run_verify` or one dedicated test goes through, and keep one direct `execute_verify` test with fake probes that checks exit 1 and exit 0.

pr_info/steps/step_3.md:16 — medium — Step 3 is too large for one commit. It touches source in 5 modules, rewrites 37 existing exit-code tests plus about 20 new scenario tests through `run_verify`, and rewrites return-value checks in 8 more test files, `test_auth_error_display.py`, the `log_to_mlflow` removal and the audit. Splitting it leaves a working state in between: once `_compute_exit_code` is gone, the `bool` returns of `_print_project_section`, `_print_file_access_section` and `_format_tools_exposed_section` are simply unused. Move the "return None / rows only" change and the "Tests that depend on the removed return values" table (lines 20-22, 66-84) into a separate follow-up step.

pr_info/steps/step_19.md:55 — medium — The rename table maps whole files to one target and breaks the mirror rule ("map each test to the module it calls"):
- `test_verify_sections.py` → `test_environment.py`, but the file also holds `TestPromptSource` (→ `prompts.py`) and `TestProjectSection` (→ `project.py`).
- `test_verify_render.py` → `test_project_render.py` (line 54), but it also tests `_print_retired_env_var_warning` (→ `config.py`).

Split these classes into `test_prompts.py`, `test_project.py` and `test_config.py`.

pr_info/steps/step_6.md:89 — low — Step 6 passes `verify_toolkit=` / `diagnose_setup=` kwargs to the patched `verify._print_project_section` but updates only the autouse fixture's side-effect signature. Step 3's new `side_effect` in `test_project_result_drives_exit_code` also replaces this function and needs `**kwargs`, or "existing tests keep passing unchanged" fails. Name it.

pr_info/steps/step_6.md:67 — low — `_run_mcp_edit_smoke_test(..., *, prompt_llm)` has no default. That contradicts line 60 ("helpers gain one optional callable (default None …; removed in step 18)") and step_18.md:42, which makes it required only there. Pick one.

pr_info/steps/step_4.md:18 — low — The moved `test_verify_jenkins.py` imports `_render` from `.conftest` (`tests/cli/commands/conftest.py`). `tests/jenkins_operations/conftest.py` has no `_render`, so "fix relative imports" needs an explicit target, e.g. `from tests.cli.commands.conftest import _render`.

**Decisions**:

tasks

- In pr_info/steps/step_18.md, give `execute_verify` a test seam: add an optional keyword-only `probes` argument that defaults to `real_probes()`. Add a task for one direct `execute_verify` test that passes fake probes and checks both exit 1 and exit 0, so that a broken `return out.exit_code` wiring fails a test.
- Split pr_info/steps/step_3.md. Keep the `_compute_exit_code` removal and the exit-code test rewrites in step 3. Move the 'return None / rows only' change for `_print_project_section`, `_print_file_access_section` and `_format_tools_exposed_section`, and the 'Tests that depend on the removed return values' table (lines 20-22 and 66-84), into a new follow-up step. Renumber the later steps and update summary.md.
- In the rename table of pr_info/steps/step_19.md, split mixed files by the module each class tests. From test_verify_sections.py, move TestPromptSource to test_prompts.py and TestProjectSection to test_project.py; the rest goes to test_environment.py. From test_verify_render.py, move the `_print_retired_env_var_warning` tests to test_config.py; the rest goes to test_project_render.py.
- In pr_info/steps/step_6.md near line 89, name the `side_effect` in step 3's `test_project_result_drives_exit_code` as needing `**kwargs` to accept the new `verify_toolkit=` / `diagnose_setup=` kwargs, alongside the autouse fixture's signature update.
- In pr_info/steps/step_6.md:67, give `prompt_llm` on `_run_mcp_edit_smoke_test` a default of None, matching line 60 and step_18.md:42, which make it required only in step 18.
- In pr_info/steps/step_4.md:18, give the explicit replacement for the `.conftest` `_render` import in the moved test_verify_jenkins.py: `from tests.cli.commands.conftest import _render`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
