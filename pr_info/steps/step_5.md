# Step 5: CLI `mcp-coder setup --check`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_5.md`) only. It uses `check_setup` from step 4. Write the
tests first, then the code. Run pylint, mypy and the fast pytest selection,
format, and commit once.

## WHERE

- `src/mcp_coder/cli/parsers.py` — `add_setup_parser`
- `src/mcp_coder/cli/commands/setup.py` — `execute_setup`
- `tests/cli/commands/test_setup_command.py`
- `tests/install/test_setup_integration.py` — end-to-end record + `--check`
- `docs/cli-reference.md`, `docs/configuration/setup.md`

## WHAT

```python
def execute_setup(args: argparse.Namespace) -> int: ...          # branches on args.check
def _execute_check(project_dir: Path, skip_overrides: bool) -> int: ...
def _update_command(project_dir: Path, skip_overrides: bool) -> str: ...
def _quote(arg: str) -> str: ...  # win32: f'"{arg}"'; else shlex.quote(arg)
```

## HOW

- Parser: put `--refresh` and a new `--check` in
  `setup_parser.add_mutually_exclusive_group()`; argparse then exits 2 on
  both. `--check` help: "Report whether setup is current; run no step. Exit
  0 current, 1 outdated or no setup record, 2 error." `--skip-overrides` stays
  outside the group.
- `execute_setup`: when `args.check`, a missing project dir returns **2**
  (logged as today), else `return _execute_check(...)`. Without `--check`
  behaviour is unchanged (missing dir → 1). Update the docstring.
- `_execute_check`: `load_setup_config` `ValueError` → `logger.error`, 2;
  `SetupCheckError` → `logger.error`, 2; result printed with `print`.
- Executable: `get_bin_dir(Path(sys.prefix)) / ("mcp-coder.exe" if
  sys.platform == "win32" else "mcp-coder")` (import `get_bin_dir` from
  `...utils.mcp_verification`). Not `sys.argv[0]`, not `sys.executable`'s folder.

## ALGORITHM

```
config = load_setup_config(project_dir)          # ValueError -> 2
result = check_setup(project_dir, config, skip_overrides=...)   # SetupCheckError -> 2
if result.status == "current": return 0
first = f"No setup record in {dir}." if no_record else f"Project setup is outdated in {dir} ({result.reason})."
print(first); if result.output: print(result.output)
print("Update it with:"); print("  " + _update_command(dir, skip_overrides)); return 1
```

`_update_command`: `f"{_quote(exe)} setup --project-dir {_quote(str(dir))}"`
plus `" --skip-overrides"` when given.

## DATA

Exit code `int`: 0 / 1 / 2. Output example:

```text
Project setup is outdated in C:\Users\me\repo (package-lock.json changed).
Update it with:
  "C:\path\to\tool-env\Scripts\mcp-coder.exe" setup --project-dir "C:\Users\me\repo"
```

## Tests (write first)

Patch `mcp_coder.cli.commands.setup.check_setup` and `.load_setup_config`.

- Parser: `--check` defaults False; `["setup", "--check", "--refresh"]` →
  `SystemExit` with code 2; `--check --skip-overrides` accepted.
- current → 0, nothing printed, `run_setup` not called.
- no record → 1; first line `No setup record in <dir>.`; command line present.
- outdated → 1; reason in first line; captured output printed after it.
- Command uses `get_bin_dir(Path(sys.prefix))`; includes `--skip-overrides`
  only when given; quoting: patch `sys.platform` to `"win32"` → double quotes,
  to `"linux"` → `shlex.quote` (a path with a space is quoted).
- Invalid config (`ValueError`) → 2; `SetupCheckError` → 2; missing project
  dir with `--check` → 2 (and still 1 without `--check`).
- `check_setup` receives `skip_overrides` from the flag.

`tests/install/test_setup_integration.py` (marker `setup_integration`; real
git, nothing mocked — proves the `"No paths are ignored."` parsing and the
record write): extend the npm test. The npm step it uses must declare
`inputs = ["package-lock.json", "package.json"]` — add it to `_npm_fixture`
or to a fixture variant used only by the `--check` test; without those inputs
an edited `package-lock.json` does not make `--check` return 1. Commit the
fixture with a `.gitignore`
containing `node_modules/` and `/.mcp-coder/*`, run `setup` → 0, then
`setup --check` → 0; edit `package-lock.json` (e.g. bump `version`), then
`setup --check` → 1 with `package-lock.json` in the output. Add a
`--check` variant of `_run_setup` (or pass `"--check"` as an extra arg).

## Docs

- `docs/cli-reference.md` `setup` section: synopsis with `--check`; `--check`
  runs no step; exit codes 0 / 1 / 2 and that 1 means something else without
  `--check`; `--skip-overrides` allowed and compared against the record (the
  printed command repeats it); `--refresh` with `--check` is an error (2).
- `docs/configuration/setup.md`: new section "Is setup current?" — the stage
  order (record, step list, `.venv` interpreter for `python`, inputs, checks;
  first reason wins); `check` runs with the step PATH overlay, output shown
  only on failure, fixed 60 s timeout (not `timeout`); the `python` built-in's
  inputs (`pyproject.toml`, `uv.lock` when present) and environment check, and
  why it does not use `uv sync --check` (install-from-github overrides); a
  project with no steps is current; launchers and `verify` check without
  `--skip-overrides`, so after a setup with it they report "setup steps
  changed". Extend the npm example:
  `{ name = "deps", argv = ["npm", "ci", "--no-audit", "--no-fund"], inputs = ["package-lock.json", "package.json"], check = ["npm", "ls", "--all"] }`
  with one line on what the hash and `npm ls --all` each catch. Add `--check`
  to the command line at the top of the page.
