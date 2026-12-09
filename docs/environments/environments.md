# Python Environments Architecture

## Two Environment Types

When mcp-coder works on a project, two distinct Python environments are involved:

### 1. Tool Environment

For **running** mcp-coder and related tools. This is the stable, installed version.

Example: `C:\Jenkins\environments\mcp-coder-dev\.venv` (Python 3.13)

**Contains:** mcp-coder, mcp-workspace, and their dependencies. mcp-tools-py (with pytest, pylint, mypy and the other checkers) comes with the `python` extra (`pip install "mcp-coder[python]"`), not with mcp-coder itself; only Python projects need it.

### 2. Project Environment

For **developing** a new version of mcp-coder and related tools. This is where you install updated dependencies to test against. Lives at `<project_directory>\.venv`.

Example: `C:\Users\Marcus\Documents\VSCC\mcp_coder_598\.venv`

**Contains:** the project's library dependencies.

## Environment Variables Reference

| Variable | Points to | Purpose | Set by | Read by |
|----------|-----------|---------|--------|---------|
| `VIRTUAL_ENV` | Project env venv root | Standard Python venv indicator; identifies the active project environment | venv `activate.bat` | `env.py`, `.mcp.json`, batch launchers |
| `MCP_CODER_PROJECT_DIR` | Project root directory | Tells MCP servers where project source code lives | `env.py`, `templates.py`, batch launchers | `.mcp.json`, `interface.py`, `claude_code_cli.py` |
| `MCP_CODER_VENV_DIR` | Tool env venv root | Tells MCP servers where tool env is (for `PYTHONPATH`) | `env.py`, `templates.py`, batch launchers | `.mcp.json` (workspace server `PYTHONPATH`) |
| `MCP_CODER_VENV_PATH` | Tool env `Scripts` dir | Added to PATH so MCP server executables are found | `templates.py` (vscodeclaude startup) | PATH resolution, `.mcp.json` `command` fields |
| `PYTHONPATH` | Project `src/` or tool env `Lib/` | Module discovery for MCP server processes | `.mcp.json` `env` section | Python import system |
| `DISABLE_AUTOUPDATER` | `1` | Prevents Claude CLI auto-updates during automation | `llm/env.py` (default `DISABLE_AUTOUPDATER_DEFAULT` from `llm/claude_settings.py`), `command_templates.py`, batch launchers | Claude CLI |
| `MCP_TIMEOUT` | `30000` (ms) | MCP server startup timeout for Claude CLI, so cold-start servers are not marked failed; in `-p` mode it also bounds how long the CLI waits for MCP servers before the first turn (`CLAUDE_CODE_MCP_STARTUP_WAIT_MS` overrides that wait; not set in production) | `llm/env.py` (default `MCP_TIMEOUT_MS` from `llm/claude_settings.py`), the test-command templates in `command_templates.py`, `vscodeclaude/session_setup.py`, batch launchers | Claude CLI |

### Variable relationships

```
Tool env venv root:     C:\Jenkins\environments\mcp-coder-dev\.venv
                        ↑ MCP_CODER_VENV_DIR (venv root)
                        ↑ MCP_CODER_VENV_PATH = {root}\Scripts (executables)

Project env venv root:  C:\Users\Marcus\Documents\VSCC\project\.venv
                        ↑ VIRTUAL_ENV (set by activate.bat)

Project root:           C:\Users\Marcus\Documents\VSCC\project
                        ↑ MCP_CODER_PROJECT_DIR
```

## Who Sets the Environments?

There are two paths that set up environment variables: batch launchers (for interactive use) and Python code (for programmatic LLM invocation).

### Entry Point Matrix

| Entry point | Sets tool env how | Sets project env how | Two-env aware? |
|---|---|---|---|
| `.vscodeclaude_start.bat` (coordinator) → `session_setup` | `MCP_CODER_VENV_PATH` on PATH, `MCP_CODER_VENV_DIR` = tool env | runs `mcp-coder setup`; sets `VIRTUAL_ENV` only when `.venv` has an interpreter | **Yes** |
| `claude.bat` / `claude.sh` | Active `VIRTUAL_ENV` that is not the project's `.venv`, else the first `mcp-coder` on PATH; runs `mcp-coder setup --check` before Claude starts (`10` pauses, `11` and unknown codes stop) | activates `.venv`, sets `VIRTUAL_ENV`; without `.venv` the tool env serves as both | **Yes** |
| `claude_local.bat` / `claude_local.sh` | Requires `.venv`, activates it first, then takes the first `mcp-coder` on PATH — the project `.venv` is the tool env; warns when mcp-coder is not editable-installed; runs `mcp-coder setup --check` before Claude starts (`10` and unknown codes pause, `11` stops) | activates `.venv`, sets `VIRTUAL_ENV` | **No** — one env for both |
| `env.py` (`prepare_llm_environment()`) | Sets `MCP_CODER_VENV_DIR` from a pre-set value or `sys.prefix` (the running mcp-coder interpreter) | Sets `MCP_CODER_PROJECT_DIR` from `project_dir` arg; project Python reaches the servers via `${VIRTUAL_ENV}` in `.mcp.json` | **Yes** — tool env tracks the runtime, not the active venv |

> All launcher scripts (`claude.bat`, `claude_local.bat`, `icoder_local.bat`) print MCP server versions (`mcp-workspace --version`, `mcp-tools-py --version`) at startup after tool verification. A missing `mcp-tools-py` prints a warning ("only Python projects need it") with an install hint, and the launcher continues without its version line.

### How `.vscodeclaude_start.bat` Does It (Coordinator)

The thin launcher runs `python -m mcp_coder.workflows.vscodeclaude.session_setup <CWD>` with the tool env's Python. `session_setup` then:

1. When the session will start Claude, scans the Claude settings ([below](#claude-settings-must-not-set-launcher-variables)). A guarded key prints the finding, pauses and ends the session — before setup runs.
2. Runs `mcp-coder setup --project-dir <CWD> --refresh` (the tool env's `mcp-coder`). Its env has the tool env bin first on `PATH` and **no** `VIRTUAL_ENV` — an inherited one is dropped.
3. Builds the session env **after** setup, so a venv that setup created is picked up:
   - `MCP_CODER_VENV_DIR` → tool env venv root; `MCP_CODER_VENV_PATH` → its bin dir
   - `VIRTUAL_ENV` → `<CWD>/.venv`, and its bin dir second on `PATH` — only when `.venv` has an interpreter (non-Python repos get neither)
   - `PATH` → tool env first (Jenkins, Python 3.13), then project env

The coordinator knows the tool env path because it **runs from it** — `get_mcp_coder_install_path()` in `startup_script.py` detects the installation directory at generation time and bakes it into the startup script.

### How `env.py` Does It (Python Path)

When mcp-coder invokes Claude programmatically (e.g. `mcp-coder prompt`), `prepare_llm_environment()` sets environment variables for the subprocess:

```python
# Tool env = where mcp-coder AND the MCP servers are installed.
# Honor a launcher-provided value, else use the running interpreter — NOT VIRTUAL_ENV.
tool_env = os.environ.get("MCP_CODER_VENV_DIR") or sys.prefix

env_vars = {
    "MCP_CODER_PROJECT_DIR": str(project_dir),
    "MCP_CODER_VENV_DIR": tool_env,
    "MCP_CODER_VENV_PATH": get_bin_dir(tool_env),  # honors a pre-set value too
}
```

`MCP_CODER_VENV_DIR` / `MCP_CODER_VENV_PATH` identify the **tool env** — where the MCP server executables live. The reliable signal is the prefix of the running mcp-coder interpreter (`sys.prefix`), or a value the launcher already set; **`VIRTUAL_ENV` is deliberately not used** for these, since in the two-env model it points at the *project* venv, which need not contain the MCP server executables. (The project's Python still reaches the servers through `${VIRTUAL_ENV}` in `.mcp.json` — `--python-executable`.)

> Earlier this was derived from `VIRTUAL_ENV` first, so running a workflow against a project whose `.venv` lacked `mcp-tools-py`/`mcp-workspace` made the servers fail to start (`tools: []`) and the model run blind. Fixed in #995; the CLI now also aborts fast when a configured MCP server isn't `connected`.

### How `claude.bat` Does It

`claude.bat` and `claude.sh` work the same way:

1. **Tool env discovery** — an active `VIRTUAL_ENV` that is not `<CWD>\.venv` is taken as the tool env; otherwise the first `mcp-coder` on PATH (`where mcp-coder` / `command -v mcp-coder`). A pre-set `MCP_CODER_VENV_PATH` is not read — the launcher sets it from the discovered env.
2. **Project env** — activates `<CWD>\.venv`; without one, the tool env serves as both.
3. **Setup check** — after the env vars are set and before Claude starts, runs the tool env's `mcp-coder setup --check --project-dir <CWD>`, also without a project `.venv`. The launcher compares the exit code exactly:
   - `0` — Claude starts; nothing extra is printed.
   - `10` — warnings (outdated, no record, setup error, unreadable Claude settings file): the message stays on screen, the launcher pauses with "Press Enter to start Claude anyway", then Claude starts.
   - `11` — a Claude settings file sets a guarded variable ([below](#claude-settings-must-not-set-launcher-variables)): the launcher exits non-zero; Claude does not start.
   - any other code (e.g. an argparse error or a traceback) — the launcher stops with "setup check could not run (exit N), fix or upgrade the tool env".

Accepted risk: if discovery picks the project `.venv`'s own mcp-coder (it is first on PATH), the command printed by `--check` names that executable, and running it makes setup rewrite a running executable — blocked on Windows. Run setup from the tool env instead.

Transition after upgrading:

- An existing checkout has no setup record yet, so the first launch pauses once with "No setup record". Run the printed `mcp-coder setup` command once.
- A tool env older than `--check` rejects the flag (argparse exit 2), so the launcher stops with "setup check could not run (exit 2)". Upgrade the tool env.
- A tool env from before exit codes `10`/`11` returns `1` on outdated setup or a missing record; the launcher stops the same way until the tool env is upgraded.

### How `claude_local.bat` Does It

For local development, with one env for both roles. It requires `<CWD>\.venv` (else it exits with a hint to run `tools\reinstall_local.bat`), activates it **first**, and then takes the first `mcp-coder` on PATH — which, after activation, is the project `.venv`'s own copy. So the project `.venv` is the tool env too. It then warns (and continues) when mcp-coder is not editable-installed (pip `-e` mode), since only an editable install makes local source changes take effect immediately. Before Claude starts it runs `mcp-coder setup --check` like `claude.bat` (`claude_local.sh` the same): `10` pauses with the hint to run `tools\reinstall_local.bat` (`tools/reinstall_local.sh`), `11` stops, and any other code prints "setup check could not run (exit N)" and pauses — the tool env is the editable `.venv`, which the branch under development may have broken.

### How `reinstall_local.bat` Does It

`reinstall_local.bat` (and `reinstall_local.sh`) is a thin wrapper over `mcp-coder setup --project-dir <repo> --refresh`, then activates `<repo>\.venv` in the caller's shell. It resolves the driving `mcp-coder` from **outside** the repo venv — `MCP_CODER_VENV_PATH` first, then the PATH hits that are not `<repo>\.venv\Scripts`. The driver has to come from elsewhere because setup rewrites the repo venv's mcp-coder it would otherwise be running from; with no such copy the wrapper fails instead of guessing. The repo has no `[tool.mcp-coder.setup]` table, so setup runs the `python` built-in ([setup.md](../configuration/setup.md#built-in-python)): a `uv.lock`-honoring sync with the `[tool.mcp-coder.install-from-github]` overrides (sibling MCP packages at GitHub HEAD) and `[tool.mcp-coder.install] extras`. No `--extra-packages`: mlflow and langchain-anthropic come with the `dev` extra. A successful run writes the setup record, so `claude.bat` / `claude.sh` see a current setup afterwards. (Note: setup installs Python packages only; callers that need `.mcp.json` + `.claude/` in the target stage those themselves.)

### Claude settings must not set launcher variables

Claude Code applies the `env` block of its settings files on top of the environment it inherits and passes the result on to MCP servers and shells. A settings file that sets a launcher variable silently replaces the launcher's value — e.g. mcp-tools-py then runs pytest/mypy/pylint with the wrong interpreter. So every place that starts Claude checks first and refuses to start it.

**Guarded variables:** `VIRTUAL_ENV`, `MCP_CODER_VENV_PATH`, `MCP_CODER_VENV_DIR`, `MCP_CODER_PROJECT_DIR` (key match case-insensitive on Windows, exact elsewhere). `MCP_TIMEOUT` and `PATH` are not guarded: overriding them does not redirect the tools to another environment, and users set them legitimately.

**Sources scanned**, highest Claude Code precedence first:

1. Managed settings — `C:\Program Files\ClaudeCode\managed-settings.json` (Windows), `/Library/Application Support/ClaudeCode/managed-settings.json` (macOS), `/etc/claude-code/managed-settings.json` (Linux, WSL) — plus the `*.json` files in `managed-settings.d/` next to it. Server-managed, MDM / registry and `policyHelper` policies are not file-based and not scanned.
2. The `--settings` file, where mcp-coder passes one.
3. `<project>/.claude/settings.local.json`, then `<project>/.claude/settings.json`.
4. User settings: `$CLAUDE_CONFIG_DIR/settings.json`, else `~/.claude/settings.json`.

A missing file is skipped; an unreadable or malformed one is a warning, never a stop.

**Where it runs:**

| Caller | On a guarded key |
|---|---|
| Launchers (`claude.*`, `claude_local.*`) via `mcp-coder setup --check` | exit `11` → launcher stops |
| Claude provider (every Claude call: `prompt`, `implement`, the other workflows) | raises before Claude is spawned; workflows end at their `*_failed` label, `implement` posts the finding in its failure comment |
| `.vscodeclaude_start.bat` → `session_setup` | prints, pauses, ends the session |
| `mcp-coder icoder` (Claude provider) | `Environment setup failed` |
| `mcp-coder verify` | `Claude settings [ERR]` row in PROJECT; with the Claude provider LLM TEST is skipped |

The finding names the file and the key: remove the key from that file. **After upgrading mcp-coder**, remove guarded keys from your agent settings first — until then every Claude start on that machine fails.

## The Working Directory Selects the Agent's Rules

Environment variables are not the only thing an entry point hands to Claude. **The working
directory it starts in decides which coding rules it obeys.**

- Claude Code discovers `CLAUDE.md` by walking up from **its own working directory**, and
  reads project-level `.claude/settings.json` / `settings.local.json` from that directory only —
  no parent-directory fallback, so a session started in a subfolder loads neither (Claude Code
  docs: settings). No flag points `CLAUDE.md` discovery somewhere else; cwd is the only lever.
- mcp-coder therefore launches Claude with `cwd = project_dir`: the driven project's rules,
  never the tool env's.

**The trap this removes.** The Windows Jenkins workflow templates in `command_templates.py` run
in `%WORKSPACE%\repo` and use absolute `%WORKSPACE%\repo` paths for `mcp-coder setup` and
`VIRTUAL_ENV`. Only the coordinator smoke test still runs `cd %VENV_BASE_DIR%`, for its bare
`claude --mcp-config .mcp.json` (see below). Before #1113, that `cd` *also* silently chose
whose coding rules the agent followed, because the Claude subprocess inherited the shell's
directory. Two unrelated concerns — which Python runs, and which rules apply — were coupled
through one inherited variable. They are now decoupled: the rules come from `--project-dir`.

**What belongs in the tool env, and what does not:**

| File in the tool env | Verdict |
|---|---|
| `.mcp.json` | **Keep.** The coordinator smoke test in `command_templates.py` runs `claude --mcp-config .mcp.json` from that directory. |
| `.claude/CLAUDE.md` | **Should not exist.** Driven projects never read it; it only misleads whoever inspects the machine next. |

No code in this repo creates either — the installer's scope statement in
`src/mcp_coder/install/__init__.py` is Python packages only, and it leaves staging to the
caller. Since the fix a stale tool-env `CLAUDE.md` is harmless; deleting
it stops it being mistaken for the rules in force.

Every run now reports the Claude working directory and the project instructions files found by
that upward walk, warning only when **none** of them lies inside `project_dir`. Individual files
outside it are normal: the walk reaches every ancestor, so every ancestor hit — including
user-level `~/.claude/CLAUDE.md` — is outside by definition. See
the execution-context decision in [Solution Strategy](../architecture/architecture.md#4-solution-strategy).

## Calling mcp-coder Explicitly

After `claude.bat` or `claude_local.bat` sets up PATH, bare `mcp-coder` resolves to the **tool env** (Jenkins) copy — the stable installed version.

| Target | Command |
|--------|---------|
| Tool env (stable) | `mcp-coder <args>` or `%MCP_CODER_VENV_PATH%\mcp-coder.exe <args>` |
| Local source (dev) | `.venv\Scripts\python -m mcp_coder <args>` |

The `python -m` form always runs the local source code, regardless of PATH order. Use it to test changes before they are installed.

## Which Environment Runs What?

| Operation | Environment | Why |
|-----------|------------|-----|
| `mcp-coder` CLI | Tool env (via PATH) | It's a tool, not part of the project |
| MCP server processes (`mcp-workspace`; `mcp-tools-py` with the `python` extra) | Tool env | MCP servers are tools |
| `pytest` / `pylint` / `mypy` | Project env | Tests import project code and its dependencies |

The MCP server runs in the tool env but launches pytest/pylint/mypy using the **project's Python** via `--python-executable`.

## Configuration (`.mcp.json`)

### Current State (After #613)

```json
{
  "mcp-tools-py": {
    "command": "${MCP_CODER_VENV_PATH}\\mcp-tools-py.exe",
    "args": [
      "--project-dir", "${MCP_CODER_PROJECT_DIR}",
      "--python-executable", "${VIRTUAL_ENV}\\Scripts\\python.exe"
    ]
  },
  "mcp-workspace": {
    "command": "${MCP_CODER_VENV_PATH}\\mcp-workspace.exe",
    "args": ["--project-dir", "${MCP_CODER_PROJECT_DIR}"]
  }
}
```

`command` uses `${MCP_CODER_VENV_PATH}` (tool env Scripts dir), while `--python-executable` stays on `${VIRTUAL_ENV}` (project env).

## Observed Issue: Python Version Mismatch

Because `VIRTUAL_ENV` (project env, Python 3.11) differs from what's first on PATH (tool env, Python 3.13):

| Command | Python used | Source |
|---------|------------|--------|
| `python -m pytest` in shell | 3.13 | PATH → tool env |
| MCP pytest server | 3.11 | `${VIRTUAL_ENV}` → project env |

This caused flaky `caplog` + `pytest-xdist` failures: a known Python 3.11 bug fixed in 3.13. Tests passed when run directly but failed intermittently through the MCP server.

## Special Case: mcp-coder Working on Itself

When the project IS mcp-coder, the tool env already has all project dependencies. A separate project `.venv` is redundant — the tool env's pytest can execute the project's tests directly (with `PYTHONPATH` pointing to `src/`).

However, `mcp-coder setup` still creates a project `.venv` through its default `python` built-in (`uv sync` with the `[tool.mcp-coder.install] extras`), which installs a second copy of everything. This is wasteful but not harmful (except for the Python version mismatch above).

## Project Environment Location

The project environment does not have to be inside the project directory. The launch scripts just need to tell mcp-coder where it is. This supports:
- Project `.venv` inside the repo
- Shared environments in a central location (e.g., `C:\Jenkins\environments\`)
- No separate project environment (when tool env has everything needed)
