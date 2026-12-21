# Step 2 — Argv: `extra_mcp_config` in `build_claude_argv` and `orchestrate`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) only. Write the tests first, then the code. Make all
project checks pass and produce exactly one commit. Nothing reads the config key
yet; that is step 3.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`
- `tests/workflows/vscodeclaude/test_session_setup_env.py`
- `tests/workflows/vscodeclaude/test_session_setup_untrusted.py`
- `tests/workflows/vscodeclaude/test_session_setup_flow.py`
- `tests/workflows/vscodeclaude/test_startup_script.py`
- `tests/workflows/vscodeclaude/test_startup_script_posix.py`

## WHAT

```python
def build_claude_argv(
    spec: SessionSpec,
    *,
    prompt: str | None = None,
    session_id: str | None = None,
    extra_mcp_config: str | None = None,
) -> list[str]: ...

def orchestrate(
    spec: SessionSpec,
    cwd: Path,
    env: dict[str, str],
    *,
    extra_mcp_config: str | None = None,
) -> None: ...
```

## ALGORITHM (`build_claude_argv`)

```
paths = [spec.mcp_config]
if extra_mcp_config and not spec.untrusted_body: paths.append(extra_mcp_config)
argv = ["claude", "--mcp-config", *paths, "--strict-mcp-config"]
if prompt is None: return argv
if session_id: argv += ["--resume", session_id]
return argv + [prompt]
```

`orchestrate`: pass `extra_mcp_config=extra_mcp_config` to all four
`build_claude_argv` calls (intervention / repo session, untrusted review, single
command, final resumed launch). Leave `build_step_argv` and `run_first_step`
unchanged.

Docstrings:
- `build_claude_argv`: one `--mcp-config` takes both paths and
  `--strict-mcp-config` ends the list, so it must stay between the paths and
  `--resume` / the prompt. The untrusted rule lives here because the
  intervention branch calls this function bare.
- `orchestrate`: document the new argument.

## Tests (write first)

Use an absolute extra path built from `tmp_path`, e.g. `str(tmp_path / "extra.json")`.

`test_session_setup_env.py`, class `TestBuildClaudeArgv`:
- Unset → existing bare-shape assertion still holds (unchanged).
- Bare with extra → `["claude", "--mcp-config", ".mcp.json", extra, "--strict-mcp-config"]`.
- Prompt with extra → same prefix, `argv[-1] == prompt`, no `--resume`.
- Resume with extra → prefix, then `["--resume", "abc-123", "mcp-coder commit"]`.
- Untrusted spec with extra → equals `build_claude_argv(spec)` (add an
  `untrusted_body` parameter to the local `_make_spec`).
- `build_step_argv` output does not contain the extra path: the function has no
  such parameter, so assert its `--mcp-config` value is `spec.mcp_config` and
  is followed by `--timeout`.

`test_session_setup_untrusted.py`:
- `orchestrate(_make_spec(), tmp_path, {}, extra_mcp_config=extra)` →
  argv == `build_claude_argv(spec, prompt=UNTRUSTED_REVIEW_PROMPT)` and
  `extra not in argv`.
- Same for `is_intervention=True` → argv == `build_claude_argv(spec)`.

`test_session_setup_flow.py`:
- Intervention, single command and multi command `orchestrate(..., extra_mcp_config=extra)`:
  every `claude` argv contains `extra` right after `.mcp.json`; no `prompt`
  (mcp-coder step) argv contains `extra`.
- Repo session (`issue_number=None`) `orchestrate(..., extra_mcp_config=extra)`:
  the single bare `claude` argv contains `extra` right after `.mcp.json`.

`test_startup_script.py`: in the single-command spec test, add
`build_claude_argv(spec, prompt=..., extra_mcp_config=extra)` and assert
`argv[1:5] == ["--mcp-config", spec.mcp_config, extra, "--strict-mcp-config"]`.

`test_startup_script_posix.py`: in the parametrized MCP-flag matrix (prompt and
intervention variants), also build with `extra_mcp_config=extra` and assert the
platform file comes first, then `extra`, then `--strict-mcp-config`.

## DATA

`build_claude_argv` returns `list[str]`; unchanged when `extra_mcp_config` is
`None` or the spec is untrusted.
