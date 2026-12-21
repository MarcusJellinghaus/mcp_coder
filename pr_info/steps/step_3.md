# Step 3 — Session-start check and wiring, remaining docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`) only. Steps 1 and 2 are done: the config key exists
in the schema, and `build_claude_argv` / `orchestrate` accept `extra_mcp_config`.
Write the tests first, then the code. Make all project checks pass and produce
exactly one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`
- `tests/workflows/vscodeclaude/conftest.py`
- `tests/workflows/vscodeclaude/test_session_setup_extra_mcp.py` (new)
- `docs/coordinator-vscodeclaude.md`
- `.claude/CLAUDE.md`

## WHAT

New imports in `session_setup.py`:

```python
from ...llm.providers.claude.claude_mcp_guard import load_mcp_server_names
from ...utils.user_config import get_config_values
```

```python
def _starts_claude(spec: SessionSpec) -> bool:
    """True unless an issue session has neither commands nor intervention."""

def _extra_mcp_config(spec: SessionSpec, cwd: Path) -> str | None:
    """Return the checked extra MCP config path, or None (unset / skipped).

    Raises:
        ValueError: relative path, unreadable/malformed file, broken config.toml,
            or a server name defined in both files.
    """
```

`_claude_settings_ok`: replace its inline skip condition with
`if not _starts_claude(spec): return True`. Behaviour is unchanged.

## ALGORITHM (`_extra_mcp_config`)

```
if spec.untrusted_body or not _starts_claude(spec): return None   # before any config read
raw = get_config_values([("vscodeclaude", "extra_mcp_config", None)])[("vscodeclaude", "extra_mcp_config")]
if not isinstance(raw, str): return None
path = os.path.expanduser(os.path.expandvars(raw)); relative -> ValueError naming path and key
extra = load_mcp_server_names(path); if not extra: print(f"WARNING: {path} defines no MCP servers")
try repo = load_mcp_server_names(spec.mcp_config, str(cwd)) except ValueError: return path
shared = extra & repo -> ValueError naming sorted(shared), spec.mcp_config and path; else return path
```

## HOW (`run_session`)

Order: banner → `_claude_settings_ok` → extra-config check → setup → orchestrate.

```python
try:
    extra_mcp_config = _extra_mcp_config(spec, cwd)
except ValueError as e:
    print(f"ERROR: {e}")
    input("Claude not started (Enter to close)...")
    return
...
orchestrate(spec, cwd, env, extra_mcp_config=extra_mcp_config)
```

The own pause is needed because `main` pauses only on exceptions and the
launcher only on a non-zero exit. Update the `run_session` docstring order line.

## Test isolation (write first)

`tests/workflows/vscodeclaude/conftest.py`: add an autouse fixture

```python
@pytest.fixture(autouse=True)
def _no_user_extra_mcp_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's real [vscodeclaude] extra_mcp_config out of tests."""
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.session_setup.get_config_values",
        lambda keys: {(s, k): None for s, k, _ in keys},
    )
```

Tests that need a value patch the same target with their own lambda, through a
small helper such as `_set_extra(monkeypatch, value)`.

## Tests (write first), new file `tests/workflows/vscodeclaude/test_session_setup_extra_mcp.py`

New class `TestExtraMcpConfig` in its own file (keeps `test_session_setup_flow.py`
under the file-size limit). Use a local recording fake for
`session_setup.subprocess.run` (patched by string target, as in the flow file)
that returns `types.SimpleNamespace(returncode=0, stdout="", stderr="")`, not
`subprocess.CompletedProcess`. This file must not import `subprocess`:
`.importlinter` allows that import only in `test_session_setup_flow`. Use files under `tmp_path`, the repo file
`tmp_path / ".mcp.json"` with `{"mcpServers": {"a": {}}}`, and the extra file
`{"mcpServers": {"wiki": {}}}`.

`_extra_mcp_config` directly:
- unset → `None`;
- valid absolute file → returns the path;
- `~` expansion: patch `HOME` and `USERPROFILE` to `tmp_path`; `"~/extra.json"` → absolute path under `tmp_path`;
- env var expansion: `"$X/extra.json"` with `X` set → expanded;
- unknown env var stays literal, giving a relative path → `ValueError` whose message contains the literal `$UNKNOWN_...`;
- relative path → `ValueError`;
- missing file / non-JSON file → `ValueError` naming the file;
- file without `mcpServers` → returns the path, stdout contains `WARNING:`;
- shared server name → `ValueError` containing the name, `.mcp.json` and the extra path;
- repo MCP file missing → returns the path (shared-name check skipped);
- `untrusted_body=True` → `None` (no read, even for a missing file);
- issue spec with no commands and no intervention → `None`.

`run_session` (with `fake_run` and a recorded `input`):
- missing extra file → `fake_run.calls == []`, `ERROR:` and the file name in stdout, exactly one prompt;
- config error (getter raises `ValueError("Config error ...")`) → same stop;
- untrusted spec, getter raises `ValueError` → no `ERROR:`, no `input` prompt, the session proceeds (setup and the untrusted `claude` run);
- valid file, one command → the `claude` argv contains the extra path after `.mcp.json`; no prompt.

Existing `_claude_settings_ok` tests stay green (`_starts_claude` refactor).

## Docs

`docs/coordinator-vscodeclaude.md`:
- In `### 2. Configuration`, add `# extra_mcp_config = "~/.claude.json"` to the TOML example.
- Add a short subsection `### Extra MCP servers (optional)` right after it:
  - sessions run Claude with `--strict-mcp-config`, so user-scope servers are hidden;
  - `extra_mcp_config` adds one file to interactive launches only;
  - `~/.claude.json` is the recommended value, as it reuses the user-scope servers;
  - not used for headless steps or untrusted-body sessions, since wiki write tools are pre-approved;
  - checked at session start: relative path, unreadable / malformed file, or a server name shared with the repo file → error, Claude not started; no servers → warning;
  - the automated first step of a multi-step session has no extra servers.

`.claude/CLAUDE.md`, section `## Obsidian knowledge base`: after its first
paragraph ("Shared knowledge base across my repos ..."), insert:

```markdown
Automated runs (headless `mcp-coder` steps, bots) have no wiki: skip it there. Its absence is not an MCP outage.
```

## DATA

`_extra_mcp_config` returns `str | None`: an absolute, expanded path, or `None`.
`_starts_claude` returns `bool`.
