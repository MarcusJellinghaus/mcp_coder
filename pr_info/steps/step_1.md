# Step 1 — Shared mapping helper and platform-file auto-detect

See `pr_info/steps/summary.md` for context.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement step 1 only, test first: add the parametrized resolver tests, watch
> the macOS/Linux cases fail, then add `mcp_coder/utils/mcp_config_file.py`,
> switch `resolve_mcp_config_path` and the two VSCodeClaude modules to it, and
> make all checks pass. One commit.

## WHERE

- New: `src/mcp_coder/utils/mcp_config_file.py`
- `src/mcp_coder/cli/utils.py` (`resolve_mcp_config_path`)
- `src/mcp_coder/workflows/vscodeclaude/workspace.py`
- `src/mcp_coder/workflows/vscodeclaude/startup_script.py`
- `tests/cli/test_resolver_utils.py`
- New: `tests/utils/test_mcp_config_file.py`

## WHAT

```python
# src/mcp_coder/utils/mcp_config_file.py
"""MCP config file name for the current operating system."""

import platform

_MCP_CONFIG_FILES: dict[str, str] = {
    "Windows": ".mcp.json",
    "Darwin": ".mcp.macos.json",
    "Linux": ".mcp.linux.json",
}


def mcp_config_file_name() -> str:
    """Return the MCP config file name for this system; ``.mcp.json`` if unknown."""
    return _MCP_CONFIG_FILES.get(platform.system(), ".mcp.json")
```

Keep `import platform` and the call `platform.system()`. Do not use
`from platform import system`: tests that patch `...workspace.platform.system`
and `...startup_script.platform.system` must still reach the helper. The
helper's docstring should say why.

## HOW

- `cli/utils.py`: `from ..utils.mcp_config_file import mcp_config_file_name`.
- `workspace.py`:
  - Delete `_MCP_CONFIG_FILES`.
  - `from ...utils.mcp_config_file import mcp_config_file_name`.
  - In `validate_mcp_json`: `required_filename = mcp_config_file_name()`.
  - Keep `system = platform.system()` for the error text and keep `import platform`.
- `startup_script.py`:
  - Replace `from .workspace import _MCP_CONFIG_FILES` with `from ...utils.mcp_config_file import mcp_config_file_name`.
  - `mcp_config_filename = mcp_config_file_name()`.
  - Keep `import platform` (used for `is_windows` and the error text).
- VSCodeClaude stays strict: no fallback added there.

## ALGORITHM (resolver auto-detect, replaces the single `.mcp.json` check)

```
candidates = list(dict.fromkeys((mcp_config_file_name(), ".mcp.json")))
for name in candidates:
    candidate = base_dir / name
    if candidate.exists():
        log info "MCP config (auto-detected): <resolved>"; return str(candidate.resolve())
logger.debug("No MCP config found in %s (tried %s)", base_dir, ", ".join(candidates))
return None
```

- Update the docstring priority list. Step 4 becomes: auto-detect the platform
  file (`.mcp.macos.json` / `.mcp.linux.json`) if it exists, then `.mcp.json`.
- Note in the docstring that a platform file that exists is returned even if
  its content is broken.
- The "falling back to auto-detect" warnings stay as they are.

## DATA

- `mcp_config_file_name()` → `str` (file name only, no path).
- `resolve_mcp_config_path` → `str | None`. The return type is unchanged.

## TESTS

New `tests/utils/test_mcp_config_file.py` for the new module: one test of
`mcp_config_file_name()`, parametrized over `("Windows", ".mcp.json")`,
`("Darwin", ".mcp.macos.json")`, `("Linux", ".mcp.linux.json")` and an unknown
system (e.g. `("FreeBSD", ".mcp.json")`). Each case patches
`mcp_coder.utils.mcp_config_file.platform.system` with `monkeypatch.setattr`
and asserts the returned name.

`tests/cli/test_resolver_utils.py`: add one class, for example
`TestResolveMcpConfigPlatformFile`. The file is at ~633 lines and the limit is
750, so keep the class compact.

- Module-level `_PLATFORM_FILES = [("Windows", ".mcp.json"), ("Darwin", ".mcp.macos.json"), ("Linux", ".mcp.linux.json")]`.
- Fixture parametrized over `_PLATFORM_FILES` (ids = system names). It returns
  the expected file name and does three things:
  - patches `platform.system` through `monkeypatch.setattr("mcp_coder.utils.mcp_config_file.platform.system", lambda: system)`;
  - patches `mcp_coder.cli.utils.get_config_values` to return `{("mcp", "default_config_path"): None}`, so a developer's own `[mcp]` setting can't change the result;
  - deletes `MCP_CODER_MCP_CONFIG`.
- Tests, each resolving with `project_dir=str(tmp_path)`:
  1. Platform file wins: platform file and `.mcp.json` exist → platform file.
     On Windows this is the same file, which is fine.
  2. Fallback: only `.mcp.json` exists → `.mcp.json`.
  3. Only the platform file exists → platform file.
  4. Another system's file is ignored: write only the other systems' platform
     files (never `.mcp.json`) → `None`.
  5. Flag, env and config still win: platform file, `.mcp.json` and
     `custom.json` exist. `--mcp-config custom.json` → custom. Env set to
     custom → custom. Config patched to custom (env unset) → custom.
  6. A missing file from env or config falls through to the platform file. Env
     set to a nonexistent path → platform file. Then config set to a
     nonexistent path (env unset) → platform file.
- Existing tests in this file stay unchanged.

Also run the VSCodeClaude tests, which patch `workspace.platform.system` /
`startup_script.platform.system`:

- `tests/workflows/vscodeclaude/test_workspace.py`
- `tests/workflows/vscodeclaude/test_workspace_untrusted.py`
- `tests/workflows/vscodeclaude/test_startup_script.py`
- `tests/workflows/vscodeclaude/test_startup_script_posix.py`
- `tests/workflows/vscodeclaude/test_startup_script_github.py`
- `tests/workflows/vscodeclaude/test_startup_script_mcp_coder_path.py`
- `tests/workflows/vscodeclaude/test_validate_target_repo.py`
- `tests/workflows/vscodeclaude/test_validate_target_repo_setup.py`
- `tests/workflows/vscodeclaude/test_repo_session.py`

Slow / integration tests: none.
