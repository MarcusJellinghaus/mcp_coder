# Step 1 — Scanner and test-isolation fixture

## LLM prompt

> Read `pr_info/steps/summary.md` (sections 1 and 6) and this file. Implement step 1 only:
> write the tests in `tests/llm/test_claude_settings.py` first, then the scanner in
> `src/mcp_coder/llm/claude_settings.py`, then the autouse fixture in `tests/conftest.py`.
> Run pylint, mypy and the fast unit tests (`-n auto`, integration markers excluded);
> all must pass. One commit.

## WHERE

- `src/mcp_coder/llm/claude_settings.py` (extend; keep `MCP_TIMEOUT_MS`,
  `DISABLE_AUTOUPDATER_DEFAULT` unchanged)
- `tests/llm/test_claude_settings.py` (new)
- `tests/conftest.py` (new autouse fixture)

## WHAT

```python
GUARDED_ENV_VARS: tuple[str, ...] = (
    "VIRTUAL_ENV", "MCP_CODER_VENV_PATH", "MCP_CODER_VENV_DIR", "MCP_CODER_PROJECT_DIR",
)
MANAGED_SETTINGS_FILES: dict[str, Path] = {
    "win32": Path(r"C:\Program Files\ClaudeCode\managed-settings.json"),
    "darwin": Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
    "linux": Path("/etc/claude-code/managed-settings.json"),
}

class ClaudeSettingsEnvError(RuntimeError):
    """A Claude settings file overrides a variable the launchers set."""

class EnvOverride(NamedTuple):
    file: str   # display path, home replaced by "~"
    key: str    # key as written in the file

    @property
    def message(self) -> str: ...
    # f"{self.file}: env.{self.key} overrides the launcher's value; remove the key"

def scan_claude_settings_env(
    cwd: Path,
    *,
    settings_file: str | Path | None,
    env: Mapping[str, str],
    platform: str = sys.platform,
) -> tuple[list[EnvOverride], list[str]]: ...

def raise_if_overridden(
    cwd: Path,
    *,
    settings_file: str | Path | None,
    env: Mapping[str, str],
    platform: str = sys.platform,
) -> list[str]: ...
```

Private helpers as needed (`_sources`, `_display(path, home, platform) -> str`,
`_is_guarded`); keep them small.

### Managed-settings paths (settled — no check needed during implementation)

Checked against https://code.claude.com/docs/en/managed-settings ("Deploy a managed
settings file", "Split a file-based policy across teams", "Where each mechanism stores
the policy"):
- Paths per platform: exactly the three `MANAGED_SETTINGS_FILES` values above
  (Windows `C:\Program Files\ClaudeCode\managed-settings.json`, macOS
  `/Library/Application Support/ClaudeCode/managed-settings.json`, Linux and WSL
  `/etc/claude-code/managed-settings.json`). Values stay `Path`, not tuples.
- Legacy Windows path: the docs state "Claude Code doesn't read the legacy Windows path
  `C:\ProgramData\ClaudeCode\managed-settings.json`" → do not scan it.
- Drop-in directory: Claude reads `managed-settings.d/` next to `managed-settings.json`.
  It merges `managed-settings.json` first, then every `*.json` file in the directory in
  alphabetical order, and ignores hidden files and files not ending in `.json`; `env`
  blocks merge key by key → scan the drop-ins (see ALGORITHM).
- Out of scope (not file-based, not scanned): server-managed settings, MDM / macOS
  configuration profile, Windows registry (`HKLM` / `HKCU\SOFTWARE\Policies\ClaudeCode`),
  `policyHelper`, SDK `managedSettings`. Name them in the docstring as not scanned.

Record these results in the module docstring: the confirmed path per platform, the
legacy Windows path not being read, the drop-in directory being read, the not-scanned
managed sources, and the docs URL above.

## ALGORITHM

```
managed = MANAGED_SETTINGS_FILES.get(platform, MANAGED_SETTINGS_FILES["linux"])
home = env.get("USERPROFILE" if platform == "win32" else "HOME")
user = Path(env["CLAUDE_CONFIG_DIR"]) / "settings.json" if env.get("CLAUDE_CONFIG_DIR") else (home/.claude/settings.json if home else None)
sources = [managed, *drop_ins, settings_file,
           cwd/.claude/settings.local.json, cwd/.claude/settings.json, user]   # skip None
# drop_ins = sorted(p for p in (managed.parent / "managed-settings.d").glob("*.json")
#                   if not p.name.startswith("."))   # Claude ignores hidden files; missing dir -> []
for path in sources: skip if normcase(resolve) seen or not is_file;
    read json (utf-8-sig); OSError/ValueError -> warning "Cannot read Claude settings <display>: <exc>"
    env_block = data.get("env") if isinstance(data, dict) else <malformed>; None -> continue; non-dict -> warning
    errors += [EnvOverride(display(path), k) for k in env_block if guarded(k)]   # upper() on win32
```

`raise_if_overridden`: `errors, warnings = scan(...)`; if errors → raise
`ClaudeSettingsEnvError(errors[0].message + (f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""))`;
else return warnings.

`_display`: when `home` is set and the path equals home or lies under it **as a path** →
`"~"` joined with the relative rest (e.g. `~\.claude\settings.json`); else the full path.
Compare paths, not string prefixes: build `PureWindowsPath` on `platform == "win32"`
(case-insensitive comparison) and `PurePosixPath` otherwise, then use
`path.is_relative_to(home)` / `path.relative_to(home)`. With home `C:\Users\bob`, a
file under `C:\Users\bobby\...` is not shortened.

## DATA

- `scan_claude_settings_env` → `(errors, warnings)`; `errors` in source precedence order,
  `warnings` are complete one-line strings naming the (display) file.
- Missing files produce nothing. A malformed file never raises.

## Module docstring

Rewrite: the module holds the Claude env-var defaults **and** the guarded-`env` scanner
(sources, precedence, why the guarded set excludes `MCP_TIMEOUT` and `PATH`), plus the
managed-settings results from "Managed-settings paths" above (confirmed paths, legacy
Windows path not read, drop-in directory read, managed sources not scanned, docs URL).

## Tests (`tests/llm/test_claude_settings.py`, written first)

Use `tmp_path`, pass `env` explicitly, patch `MANAGED_SETTINGS_FILES` via `monkeypatch`.
- no `env` block / unrelated keys only → `([], [])`
- each guarded key in each source (managed file, managed drop-in
  `managed-settings.d/10-x.json`, `--settings`, `settings.local.json`, `settings.json`,
  user) → one finding with that file
- drop-ins: two files reported in alphabetical order after the managed file; a hidden
  `managed-settings.d/.x.json` and a non-`.json` file are ignored; missing
  `managed-settings.d/` → nothing
- `CLAUDE_CONFIG_DIR` from the passed env wins over home; home from `USERPROFILE`
  (`platform="win32"`) and `HOME` (`platform="linux"`)
- missing file → nothing; malformed JSON, non-dict document, non-dict `env` → one warning,
  no exception
- BOM-prefixed file (`"\ufeff{...}"` written as UTF-8) → finding detected
- `--settings` equal to `<cwd>/.claude/settings.local.json` → one finding, not two
- `platform="win32"`: `virtual_env` flagged; `platform="linux"`: `virtual_env` not flagged
- `MCP_TIMEOUT` and `PATH` never flagged
- `message` is one line, starts with the file, contains `env.<KEY>` and "remove the key";
  a file under home shows as `~...`
- `_display` called directly (pure, no files needed), parametrized: home `C:\Users\bob`,
  `platform="win32"` → `C:\Users\bobby\proj\.claude\settings.json` stays the full path
  (not `~by\...`); `C:\Users\Bob\.claude\settings.json` → `~\.claude\settings.json`;
  home `/home/bob`, `platform="linux"` → `/home/bobby/x.json` stays full,
  `/home/bob/.claude/settings.json` → `~/.claude/settings.json`
- `raise_if_overridden`: raises `ClaudeSettingsEnvError` (a `RuntimeError`) with
  `(+1 more)` for two findings; returns warnings when clean

## Autouse fixture (`tests/conftest.py`)

```python
@pytest.fixture(autouse=True)
def _isolate_claude_settings(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Generator[None, None, None]:
    """Keep the real user and managed Claude settings out of every test."""
```
- Skip (plain `yield`) for tests marked `claude_cli_integration` or `llm_integration`
  (they spawn the real Claude, whose credentials live in the config dir).
- Otherwise: `config_dir = tmp_path_factory.mktemp("claude_config")`; use
  `patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(config_dir)})` and
  `patch.object(claude_settings, "MANAGED_SETTINGS_FILES", {k: config_dir / "managed" / "managed-settings.json" for k in ("win32", "darwin", "linux")})`
  inside an `ExitStack` (use `patch`, not `monkeypatch`, like the neighbouring fixtures).
