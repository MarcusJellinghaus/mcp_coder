# Step 2 — Manual rebase tests at `test@unattended`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 is already done. Write the tests first, then the implementation. Keep changes minimal.
One commit.

## WHERE

- `src/mcp_coder/utils/toolkit_runner.py` — `DEFAULT_BINDINGS`
- `src/mcp_coder/workflow_steps/rebase/prompt.py` — `_marker_filter_text`
- `tests/workflow_steps/rebase/test_prompt.py` — `TestMarkerFilterText`, `_COMMAND_CONFIG`
- `tests/cli/commands/verify/test_project_toolkit.py`
- `tests/utils/test_toolkit_permissions.py`
- `tests/utils/test_prompt_slots.py` — `TestRebaseScope`
- `tests/workflow_steps/rebase/test_command_toolkit_binding.py` — `_CONFIG`
- `src/mcp_coder/workflow_steps/rebase/engine.py` — `run_llm_rebase` docstring only
- `docs/configuration/toolkits.md`, `docs/cli-reference.md`,
  `docs/architecture/toolkit-interface.md`

`engine.py` code does not change: `_fix_turn` keeps calling
`_marker_filter_text(run.project_dir, run.automated, perms)`. Only the `run_llm_rebase`
docstring changes: it says `automated` "adds the toolkit's unattended test-filter
instruction to the regression-fix prompt", which is false once the manual `rebase` binding
requests `test@unattended`. New wording: "``automated`` runs every check through the
``rebase_automated`` binding instead of ``rebase``. The regression-fix prompt gets the
toolkit's unattended test-filter instruction when the active binding requests
``test@unattended`` (both by default)."

## WHAT

```python
DEFAULT_BINDINGS["rebase"] = ("check@standard", "test@unattended")   # was test@standard

def _marker_filter_text(
    project_dir: Path, automated: bool, permissions: Sequence[str]
) -> str:   # signature unchanged
```

Add `get_binding` to the existing `toolkit_runner` import in `prompt.py`.

## ALGORITHM (`_marker_filter_text`)

```
entry = "rebase_automated" if automated else "rebase"
if "test@unattended" not in get_binding(project_dir, entry): return ""
if not bash_grants_of(permissions) and bash_grants_of(llm_permissions(project_dir, "claude", entry)):
    return ""                                   # provider dropped the Bash grants
return get_fragment(load_toolkit(project_dir), "check_instructions.unattended")
```

Update the docstring: the filter depends on whether the active entry's binding requests
`test@unattended`, not on `automated` alone; `permissions` are the fix session's permissions
for that entry.

## DATA

Returns the `check_instructions.unattended` fragment, or `""` (binding without
`test@unattended`, dropped Bash grants, or no fragment).

## Tests (write first)

`tests/workflow_steps/rebase/test_prompt.py` › `TestMarkerFilterText` — patch
`mcp_coder.workflow_steps.rebase.prompt.get_binding` in every test (tmp_path has no config):
- Replace `test_not_automated_is_empty` with
  `test_binding_without_unattended_is_empty`: `get_binding` returns `("check@standard",)` →
  `""`, `load_toolkit` not called; parametrize over `automated` True / False.
- Add `test_manual_entry_with_unattended_returns_fragment`: `automated=False`,
  `get_binding` returns `DEFAULT_BINDINGS["rebase"]` → fragment; `get_binding` called with
  `(tmp_path, "rebase")`.
- Existing automated tests: patch `get_binding` to return `("test@unattended",)`.
- `test_dropped_bash_grants_are_empty`: unchanged expectation
  (`llm_permissions` called with `(tmp_path, "claude", "rebase_automated")`).

`tests/cli/commands/verify/test_project_toolkit.py`:
- `_ALL_DEPTHS["test"]` → `["quick", "unattended"]` (every depth the default bindings request).
- `test_requests_default_bindings`: drop `("test", "standard")`;
  `("test", "unattended"): ["rebase", "rebase_automated"]`.
- `test_undeclared_unattended_is_error`: `actions` test → `["quick"]`; row reads
  `"not declared (requested by rebase, rebase_automated)"`.
- `test_declared_depth_has_ok_row`: 5 depth rows instead of 6.
- `test_undeclared_action_is_error_and_not_verified`: pairs become
  `("quick", "implement_final")`, `("unattended", "rebase, rebase_automated")`.
- `test_other_toolkit_unrequested_depth_has_no_row`: remove `"test@standard"` from the labels.
- `_COMMAND_TOML`: drop the `test` `standard` line; `test_command_project_passes` expects
  5 depth rows.
- `TestDeclaredDepths.test_requested_depth_is_ok`: `("test@quick", "implement_final")`,
  `("test@unattended", "rebase, rebase_automated")`.
- `test_fallback_warning_unchanged`: no binding requests `test@standard` any more. Keep the
  fallback coverage: give `declared_run` a `bindings: str = ""` keyword that appends
  `"[tool.mcp-coder.toolkit.bindings]\n" + bindings` (as the `run` fixture does) and call it
  with `'rebase = ["check@standard", "test@standard"]\n'`.

`tests/utils/test_toolkit_permissions.py`:
- `_PERMISSIONS["test"]`: rename depth `standard` → `unattended` (same grants), so
  `test_entry_uses_resolved_depth` still yields the same list; update its docstring
  (rebase asks `check@standard` and `test@unattended`).

Existing command-toolkit tests that rely on the default `rebase` binding and declare no
`test.unattended` (`resolve_depth` has no fallback for that depth):
- `tests/utils/test_prompt_slots.py` › `TestRebaseScope.test_rebase_grants_list_only_rebase_binding_steps`:
  flip the expectations — `listed == ["- `npm run lint`", "- `npm run test:ci`"]`, and
  `npm test` (with `npm run lint:quick`, `npm run test:quick`) must not appear in the text.
- `tests/workflow_steps/rebase/test_command_toolkit_binding.py` ›
  `test_run_all_checks_reports_keys_and_fix_texts`: add
  `test.unattended = [{ argv = ["fakenpm", "unit"], name = "unit" }]` to `_CONFIG`, so
  `_run_all_checks` does not raise `CheckRunError` for an unresolved `test@unattended`.
- `tests/workflow_steps/rebase/test_prompt.py` › `test_rendered_prompt_command_toolkit_claude`:
  add `test.unattended = [{{ argv = ["npm", "run", "test:ci"], name = "unit-ci" }}]` to
  `_COMMAND_CONFIG`; the prompt now lists `` `npm run test:ci` `` instead of `` `npm test` ``.

Run the rebase, verify, toolkit and prompt-slot test modules; fix any other test that
pinned `DEFAULT_BINDINGS["rebase"]` to `test@standard`.

## Docs

`docs/configuration/toolkits.md`:
- Bindings table, `rebase` row: `check@standard`, `test@unattended`.
- Step-to-request table, `mcp-coder rebase` row: `check@standard`, `test@unattended`.
- npm example `[tool.mcp-coder.toolkit.command.test]`: delete the `standard = …` line.
- Paragraph after the example: "The `test.unattended` depth is what both rebases request
  (bindings `rebase` and `rebase_automated`: `check@standard`, `test@unattended`). Declare it
  with tests that need no interaction or external services."

`docs/architecture/toolkit-interface.md` (Prompt slots and fragments, lines ~106-108):
replace "`check_instructions.unattended` fills the regression-fix prompt's test-filter
line, in automated rebases only (`rebase_with_llm_fallback`: the review and fix_conflict
rebase fallback). It is empty when the provider dropped the Bash grants." with
"`check_instructions.unattended` fills the regression-fix prompt's test-filter line when
the active rebase binding (`rebase` for `mcp-coder rebase`, `rebase_automated` for the
review and fix_conflict rebase fallback) requests `test@unattended` — both do by default.
It is empty otherwise, and when the provider dropped the Bash grants."

`docs/cli-reference.md` (rebase section): "(by default, an automated rebase tests at
`test@unattended`)" → "(by default, both rebases test at `test@unattended`)".
