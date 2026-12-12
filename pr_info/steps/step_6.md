# Step 6 — CLI `mcp-coder config get`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only. Write the tests first, then the code. One commit.

## Precondition
`docs/cli-reference.md` is at most 638 lines (step 4). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/cli/command_catalog.py`
- `src/mcp_coder/cli/parsers.py`
- New `src/mcp_coder/cli/commands/config.py`
- `src/mcp_coder/cli/main.py`
- New `tests/cli/commands/test_config_get.py`
- `tests/cli/commands/test_help.py`
- `docs/cli-reference.md`, `docs/configuration/config.md`

## WHAT

### `command_catalog.py`
`COMMAND_DESCRIPTIONS["config get"] = "Print readable config.toml values with their source"`; append `"config get"` at the end of the TOOLS list.

### `parsers.py`
```python
def add_config_parsers(subparsers: Any) -> None:
    """Add the config command parsers (get)."""
```
- `config` parser (`help="Read user config values"`), sub-parsers `dest="config_subcommand"`, `metavar="SUBCOMMAND"`.
- `get` sub-parser: `help=COMMAND_DESCRIPTIONS["config get"]`, `formatter_class=WideHelpFormatter`, epilog with exit codes (0 ok, 1 wrong TOML type or unparseable config.toml, 2 key not readable via config get / usage error).
- Positional `key`, `nargs="?"`, `default=None`, `metavar="SECTION[.KEY]"`, help: "Readable key or section; omit for all readable keys".
- `--json`, `action="store_true"`, help: "Print {key: {value, source[, warning]}} as JSON".

### `cli/commands/config.py`
```python
def execute_config(args: argparse.Namespace) -> int: ...      # routes subcommands
def execute_config_get(args: argparse.Namespace) -> int: ...
def _format(value: object) -> str: ...                         # None -> "", else str(value)
```

### ALGORITHM
```
execute_config: if not getattr(args, "config_subcommand", None):
    logger.error("Please specify a config subcommand (e.g., 'get')"); logger.log(OUTPUT, "Try 'mcp-coder config --help' ..."); return 1
  return execute_config_get(args)
execute_config_get:
  try values = get_readable_values(args.key) except ValueError as e: print(e, file=sys.stderr); return 1
    # raised only for an unparseable config.toml (any form) or a wrong TOML type in the single-key form
    # (with or without --json); in section / all-keys forms (with or without --json) a wrong-typed key
    # arrives as default + "warning" → exit 0
  if not values: print(f"{args.key}: not readable via config get", file=sys.stderr); return 2
  print each entry's "warning" to stderr ("Warning: ...")
  if args.json: print(json.dumps(values)) / elif args.key in values: print(_format(value)) / else: print(f"{k} = {_format(v)}") per key
  return 0
```

### `main.py`
Import `add_config_parsers` (from `.parsers`) and `execute_config` (from `.commands.config`); call `add_config_parsers(subparsers)` after `add_git_tool_parsers(subparsers)`; add `elif args.command == "config": return execute_config(args)`.

### Docs
- `docs/cli-reference.md`: Tools table row `| [`config get`](#config-get) | Print readable config.toml values with their source |` (after `git-tool compact-diff`), and before `## Common Patterns`:
  ```
  ### config get

  Print the effective value of allowlisted `config.toml` keys, for skills that cannot read the file: `mcp-coder config get [SECTION[.KEY]] [--json]`. One key prints the bare value; a section or no argument prints `key = value` lines; `--json` adds each value's `source`. Other keys exit 2. Readable keys, output and exit codes: [Configuration](configuration/config.md#config-get).

  ---
  ```
- `docs/configuration/config.md`: new `### config get` section (e.g. after `### [epic_run]`): readable keys list; the three forms with examples (`2`, `epic_run.lanes = 2`, the JSON shape with `value` / `source` / optional `warning`); unset value → empty line / `key = ` / `null`; `source` = `config` / `env` / `default`; warnings on stderr; exit codes 0 / 1 / 2; matching by dotted segments (`epic` ≠ `epic_run`); note that exit 2 is also argparse's usage error and what an older `mcp-coder` without `config` returns ("invalid choice: 'config'"), so callers must match the message text `not readable via config get`, not the exit code alone.

## Tests (write first)
- `tests/cli/commands/test_help.py`: 29 commands, `"config get"` in the expected list and at the end of the TOOLS order.
- `tests/cli/commands/test_config_get.py` — drive `main()` with `patch("sys.argv", [...])`, patch `mcp_coder.utils.user_config.load_config`, use `capsys`:
  - `config get epic_run.lanes` with `{}` → stdout exactly `"2\n"`, exit 0.
  - `config get coordinator.executor_capacity` with `{}` → stdout `"\n"`.
  - `config get epic_run` with `{"epic_run": {"merge": "on"}}` → stdout lines `epic_run.lanes = 2`, `epic_run.merge = on`.
  - `config get` (no key) → five lines, registry order; `coordinator.executor_capacity = ` line present.
  - `config get epic_run --json` → `json.loads(stdout) == {"epic_run.lanes": {"value": 2, "source": "default"}, "epic_run.merge": {"value": "on", "source": "config"}}`.
  - Out of range `{"epic_run": {"lanes": 0}}`, single key → stdout `"2\n"`, warning on stderr, exit 0; with `--json` → entry has `"source": "default"` and a `"warning"`.
  - Wrong type `{"epic_run": {"lanes": "3"}}`: `config get epic_run.lanes` → exit 1, error on stderr, stdout empty. `config get epic_run.lanes --json` → exit 1, error on stderr, stdout empty. `config get epic_run` → exit 0, stdout has `epic_run.lanes = 2`, stderr has a warning naming `lanes`. `config get epic_run --json` → exit 0, entry `epic_run.lanes` has `"value": 2`, `"source": "default"` and a `"warning"`; warning also on stderr.
  - Unparseable config (`load_config` raising `ValueError`) → exit 1.
  - Parametrized `github.token`, `llm.langchain.api_key`, `jenkins.api_token`, `epic`, `nosuch.key` → exit 2, stderr contains `not readable via config get`, stdout empty.
  - Bare `mcp-coder config` (caplog) → exit 1, "Please specify a config subcommand".
- `tests/docs/test_cli_reference.py` passes unchanged (section, row, `--json` exists on `config get`).

## DATA
Exit codes 0 / 1 / 2 as above. JSON on stdout is the `get_readable_values` dict as-is.
