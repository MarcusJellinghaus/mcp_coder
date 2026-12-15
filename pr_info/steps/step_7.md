# Step 7 — `VerifyProbes`; the script and its helpers call probes

Read `pr_info/steps/summary.md` first (design changes 2 and 3, the probe table). This step adds the injection
seam without breaking any existing patch: the real probes are built **at call time** inside `verify.py` from the
names the tests patch today, so old patches still take effect until steps 8–19 convert the tests.

## LLM prompt

> Implement step 7 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_7.md`.
> Add `VerifyProbes` (new `src/mcp_coder/cli/commands/verify_probes.py`), build the real probes in `verify.py`,
> pass them into `_run_verify`, and make every domain call in the script and its helpers go through a probe.
> Add the `fake_probes` builder and let `run_verify` take probes. Existing tests must keep passing unchanged.
> Tests first for `fake_probes` defaults. One commit.

## WHERE

- New `src/mcp_coder/cli/commands/verify_probes.py` — `VerifyProbes` dataclass only
- `src/mcp_coder/cli/commands/verify.py` — `_real_probes()`, lazy LangChain wrappers, `_run_verify(args, out, probes)`
- `verify_sections.py` (`_print_environment_section`, `_print_project_section`, `_print_langchain_readiness_warning`),
  `verify_toolkit_rows.py` (`toolkit_rows`), `verify_setup.py` (`setup_rows`),
  `verify_file_access_section.py` (`_print_file_access_section`), `verify_mcp_edit_smoke.py` (`_run_mcp_edit_smoke_test`)
- `tests/cli/commands/conftest.py` — `fake_probes`, `run_verify(probes=None, **arg_overrides)`,
  update `_mock_print_project_section`'s side-effect signature (`**kwargs`)
- `tests/cli/commands/test_verify_project_section.py` — the `side_effect` of `test_project_result_drives_exit_code`
  (step 3) takes `**kwargs`
- `tests/cli/commands/test_verify_mcp_edit_smoke.py` — unit tests pass `prompt_llm=` explicitly

## WHAT

```python
@dataclass(frozen=True)
class VerifyProbes:
    verify_config: Callable[[], dict[str, Any]]
    verify_git: Callable[..., dict[str, Any]]
    verify_github: Callable[[Path], dict[str, Any]]
    github_security_rows: Callable[[Path], dict[str, Any]]
    verify_jenkins: Callable[[], tuple[dict[str, Any], dict[str, Any]]]
    verify_claude: Callable[[], dict[str, Any]]
    find_claude_executable: Callable[..., str | None]
    parse_claude_mcp_list: Callable[..., list[ClaudeMCPStatus] | None]
    verify_langchain: Callable[..., dict[str, Any]]
    verify_mcp_servers: Callable[..., dict[str, Any]]
    load_langchain_config: Callable[[], dict[str, Any]]
    prompt_llm: Callable[..., Any]
    mcp_edit_smoke: Callable[..., Row]
    verify_mlflow: Callable[..., dict[str, Any]]
    verify_toolkit: Callable[..., list[VerifyItem]]
    diagnose_setup: Callable[..., Any]
    resolve_llm_method: Callable[..., tuple[str, str]]
    resolve_mcp_config_path: Callable[..., str | None]
    resolve_claude_settings_path: Callable[..., str | None]
    prepare_llm_environment: Callable[[Path], dict[str, str]]
    verify_file_access: Callable[[Path], dict[str, Any]]
    lookup_reference_projects: Callable[..., tuple[list[tuple[str, Path]], list[tuple[str, str]]]]
    find_context_claude_md: Callable[[Path], list[Path]]
    package_version: Callable[[str], str]

def _real_probes() -> VerifyProbes: ...                       # verify.py
def _run_verify(args, out: SectionBuilder, probes: VerifyProbes) -> None: ...
def execute_verify(args) -> int: ...                          # unchanged signature

# helpers gain one optional callable (default None → module global; removed in step 19)
def toolkit_rows(project_dir, symbols, out, *, indent=4, verify_toolkit=None) -> bool
def setup_rows(project_dir, symbols, out, *, indent=4, diagnose=None) -> bool
def _print_project_section(project_dir, symbols, out, claude_env=([], []), *, verify_toolkit=None, diagnose_setup=None) -> None
def _print_file_access_section(project_dir, mcp_config_path, env_vars, symbols, out, *, verify_file_access=None, lookup=None) -> None
def _print_environment_section(out, *, package_version=None) -> None
def _print_langchain_readiness_warning(symbols, out, *, load_config=None) -> None
def _run_mcp_edit_smoke_test(project_dir, provider, mcp_config, symbols, env_vars=None, settings_file=None, *, prompt_llm=None) -> Row
```

Test helpers:

```python
def fake_probes(**overrides: Any) -> VerifyProbes: ...  # every field an OK MagicMock
def run_verify(probes: VerifyProbes | None = None, **arg_overrides: Any) -> int: ...  # None → verify._real_probes()
```

## HOW

- `_real_probes()` is called inside `execute_verify` (and by `run_verify` when `probes is None`), so it reads the
  names at call time: `verify_git=verify_git` etc. from `verify.py`'s globals;
  `verify_file_access=verify_file_access_section.verify_file_access`,
  `lookup_reference_projects=verify_file_access_section._lookup_reference_projects`,
  `verify_toolkit=verify_toolkit_rows.verify_toolkit`, `package_version=verify_sections.version`,
  `mcp_edit_smoke=functools.partial(_run_mcp_edit_smoke_test, prompt_llm=verify_mcp_edit_smoke.prompt_llm)`,
  `diagnose_setup=verify_setup.diagnose_setup` (import the modules, not the names).
- Lazy wrappers in `verify.py` keep the `# noqa: PLC0415  # provider loading` imports inside the function body:
  `_verify_langchain(**kw)`, `_verify_mcp_servers(path, env_vars)`, `_load_langchain_config()`.
- `_run_verify` replaces every domain call by `probes.<field>(...)`. `_print_project_section` is still called through
  `verify.py`'s global (the autouse fixture patches it) and receives `verify_toolkit=probes.verify_toolkit,
  diagnose_setup=probes.diagnose_setup`. Every `side_effect` that replaces it must accept these kwargs (`**kwargs`):
  the autouse `_mock_print_project_section` and the `side_effect` written in step 3 for
  `test_verify_project_section.py::TestExecuteVerifyProjectExit::test_project_result_drives_exit_code`.
- The `_DropUnexpandedWarnings` filter stays added/removed around `probes.verify_mcp_servers(...)` in the same
  `try`/`finally`; `except ImportError: mcp_result = None` stays around it.
- `fake_probes` defaults (all `MagicMock`): config OK (as `_mock_verify_config`), git `{"overall_ok": True}`,
  GitHub / security OK (as today's autouse fixtures), Jenkins `({}, {})`, Claude OK (`_claude_ok()`),
  `find_claude_executable` → `None`, `parse_claude_mcp_list` → `[]`, LangChain OK (`_langchain_ok()`),
  `verify_mcp_servers` → `{"servers": {}, "overall_ok": True}`, `load_langchain_config` → `{}`,
  `prompt_llm` → `_minimal_llm_response()`, `mcp_edit_smoke` → `Row("MCP edit smoke test", "[OK]", "edit verified")`,
  MLflow → `{"installed": {"ok": True, "value": "version x"}, "enabled": {"ok": True, "value": "(config.toml)"}, "overall_ok": True}`,
  `verify_toolkit` → `[]`, `diagnose_setup` → `([], ("ok", "current", None))`,
  `resolve_llm_method` → `("claude", "default")`, `resolve_mcp_config_path` → `None`,
  `resolve_claude_settings_path` → `None`, `prepare_llm_environment` → `{}`,
  `verify_file_access` → the OK dict of `_mock_verify_file_access`, `lookup_reference_projects` → `([], [])`,
  `find_context_claude_md` → `[]`, `package_version` → `"1.0.0"`.

## ALGORITHM (`run_verify`)

```
probes = probes or verify._real_probes()
out = _SpyBuilder(); with out: _run_verify(_make_args(**overrides), out, probes)
failed = any(r.marker == STATUS_SYMBOLS["failure"] for r in out.rows)
assert out.exit_code == (1 if failed else 0)
return out.exit_code
```

## DATA

`VerifyProbes` (frozen; `dataclasses.replace` for overrides).

## Tests (write first)

- `run_verify(fake_probes(), project_dir=str(tmp_path))` → exit 0, no `[ERR]` row, and no real LLM / Claude call
  (`prompt_llm` fake called once).
- `fake_probes(verify_git=MagicMock(return_value={"branch": {"ok": False, "value": "x"}, "overall_ok": False}))` → exit 1.
- `_real_probes()` returns a `VerifyProbes` whose fields are callables (no call made).
- All existing tests pass unchanged (except the smoke unit tests passing `prompt_llm=`).
