# Step 19 — Remove the legacy patch surface; guard test; `execute_verify` test seam

Read `pr_info/steps/summary.md` first (design changes 2 and 3). After steps 8–18 nothing relies on patching
verify module globals. This step removes the transition aids.

## LLM prompt

> Implement step 19 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_19.md`.
> Add the guard test and the direct `execute_verify` test first. Then remove the verify autouse fixtures, the `None`
> defaults of the injected callables, the "bound as module globals on purpose" re-imports in `verify.py`, move the
> real-probe factory to `verify_probes.py` as `real_probes()`, and give `execute_verify` an optional keyword-only
> `probes` argument. One commit.

## WHERE

- `tests/cli/commands/test_verify_no_patch_targets.py` (new guard test)
- `tests/cli/commands/test_verify_command.py` — one direct `execute_verify` test with fake probes (see Tests)
- `tests/cli/commands/conftest.py` — delete `_mock_verify_config`, `_mock_verify_github`, `_neutral_jenkins_verify`,
  `_mock_verify_git`, `_mock_print_project_section`, `_mock_verify_file_access`, `_mock_lookup_reference_projects`,
  `_mock_smoke_test_prompt_llm`, `_mock_github_security_rows`, `_make_verify_mocks`; remove
  `"mcp_coder.cli.commands.verify"` from `_mock_resolve_claude_settings_path`; `run_verify` defaults to `fake_probes()`
- Test modules/classes that override `_mock_print_project_section` with a no-op fixture (steps 15, 16, 18) —
  delete those overrides
- `tests/conftest.py` — remove the `verify_toolkit_rows.verify_toolkit` patch
- `src/mcp_coder/cli/commands/verify_probes.py` — add `real_probes()` with direct imports and the lazy LangChain wrappers
- `src/mcp_coder/cli/commands/verify.py` — remove `_real_probes`, the lazy wrappers, imports used only by them, and the
  re-import comment; `execute_verify(args, *, probes=None)` calls `real_probes()` when `probes` is `None`
- Helpers from step 7 — the injected callables become required keyword arguments; module-global fallbacks and their
  imports go (`verify_toolkit` in `verify_toolkit_rows.py`, `prompt_llm` in `verify_mcp_edit_smoke.py`, `version` in
  `verify_sections.py`, …)
- `tests/integration/test_verify_llm_integration.py` — `real_probes()` from `verify_probes`
- `vulture_whitelist.py` — remove entries for deleted fixtures; add entries only if vulture reports new false positives

## WHAT

```python
def real_probes() -> VerifyProbes: ...            # verify_probes.py
def execute_verify(args: argparse.Namespace, *, probes: VerifyProbes | None = None) -> int: ...  # None → real_probes()
def run_verify(probes: VerifyProbes | None = None, **arg_overrides: Any) -> int: ...  # None → fake_probes()
```

## HOW

- `execute_verify` is the test seam for the public entry point: `probes = probes or real_probes()`, then
  `out = RecordingSectionBuilder()`, `with out: _run_verify(args, out, probes)`, return `out.exit_code`. Callers
  (`cli/main.py`, `cli/commands/__init__.py`) pass no `probes`, so the CLI behaviour is unchanged.
- `_print_project_section` is now called directly with `probes.verify_toolkit` / `probes.diagnose_setup`.
- `_run_mcp_edit_smoke_test(..., *, prompt_llm)` required; `real_probes()` uses `partial(_run_mcp_edit_smoke_test, prompt_llm=prompt_llm)`.
- Any test still relying on a removed autouse fixture fails loudly; convert it with the conversion recipe in `pr_info/steps/step_8.md`.
- Tests that need the module object use `import` statements (no string), so the guard only sees patch-style strings.
  A string that is not a patch target (e.g. a registry assertion) goes into an explicit allow-list in the guard,
  with a reason.

## ALGORITHM (guard test)

```
PREFIX = "mcp_coder.cli.commands.verify"            # matches verify.py, verify_*.py and the verify/ package
for path in <tests root, from Path(__file__)>.rglob("*.py") excluding this file:
    tree = ast.parse(path.read_text())
    # names bound to a verify module object in this file
    mods = {alias.asname or alias.name for `import PREFIX… as alias`}
         | {alias.asname or alias.name for `from mcp_coder.cli.commands[.verify] import alias`
            where f"{module}.{alias.name}" starts with PREFIX}
    for node in ast.walk(tree):
        flag if node is a str Constant starting with PREFIX                        # "…commands.verify….name"
        flag if node is a Call to patch.object / monkeypatch.setattr
                whose first argument is a Name in mods                              # patch.object(verify_sections, …)
        flag if node is a JoinedStr with a FormattedValue `Name-in-mods.__name__`   # f"{verify_x.__name__}.name"
    hits += [f"{path}:{node.lineno}" for each flagged node]
assert hits == []
```

Cases it must catch (add a parametrized self-test over source snippets): `patch("mcp_coder.cli.commands.verify.x")`,
`patch.object(verify_sections, "version", …)` (as in `test_verify_alignment.py:132`),
`monkeypatch.setattr(verify_formatting, "x", …)`, and
`patch(f"{verify_file_access_section.__name__}.verify_file_access")` (as in
`test_verify_file_access_section.py:184`). Plain imports and calls of verify functions are not flagged.

## DATA

None new.

## Tests

- The guard test passes (write it first; it fails before the fixtures are removed).
- Direct `execute_verify` test (write it first; it fails until `execute_verify` takes `probes`), parametrized over
  two cases: `execute_verify(_make_args(project_dir=str(tmp_path)), probes=fake_probes())` returns 0, and with
  `fake_probes(verify_git=MagicMock(return_value={"branch": {"ok": False, "value": "x"}, "overall_ok": False}))`
  returns 1. A broken `return out.exit_code` wiring fails one of the two cases.
- Full unit suite passes; test count unchanged apart from the guard test and the `execute_verify` test.
