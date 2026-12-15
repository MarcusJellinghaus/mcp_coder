# Step 2 — `mcp-coder watch --follow FILE`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 (`src/mcp_coder/utils/watch_follow.py`) is done. Add the `--follow FILE` option to
`src/mcp_coder/cli/commands/watch.py`: a shared defaults dict, the "no other option" check in
`validate_watch`, the dispatch in `execute_watch`. Tests first in `tests/cli/commands/test_watch.py`,
then the code, then the `--follow` line in `docs/cli-reference.md`. One commit; all checks pass.

## WHERE

- `src/mcp_coder/cli/commands/watch.py`
- `tests/cli/commands/test_watch.py`
- `docs/cli-reference.md` (`### watch` section)

## WHAT

```python
from ...utils.watch_follow import follow   # stdlib-only module, top-level import is fine

WATCH_DEFAULTS: dict[str, object] = {
    "issue": None, "issues": None, "epic": None, "repo": None,
    "idle": 20.0, "stall": 60.0, "report": 120.0,
    "output": None, "watch_only": False, "since": None, "log_dir": Path(".scratch"),
}
"""Every watch option's default (argparse dest → value); --follow allows none to differ."""
```

- `configure_watch`: `default=WATCH_DEFAULTS["idle"]` / `["stall"]` / `["report"]` / `["log_dir"]`
  (help texts unchanged). Add
  `parser.add_argument("--follow", type=Path, metavar="FILE", help="Print the event lines of a --output FILE until its RESULT: line")`.
- `validate_watch`: first check, before the existing ones.
- `execute_watch`: dispatch inside the `try`.
- Module docstring: one sentence on `--follow` (tails an `--output` file via `utils.watch_follow`,
  no engine, no `hub` import).

## HOW / ALGORITHM

```python
# validate_watch, first lines
if args.follow is not None:
    others = [name for name, default in WATCH_DEFAULTS.items() if getattr(args, name) != default]
    if others:
        parser.error("argument --follow: not allowed with other watch options")

# execute_watch, inside try, before `return _watch(args)`
if args.follow is not None:
    return follow(args.follow)
```

`validate_watch` receives the top-level parser, so `parser.get_default` cannot be used — hence the
dict. `--log-level` is a top-level option, not in the dict, so it stays allowed. `run_command`
(`cli/pipeline.py`) still runs `_setup` first; the existing `except Exception` in `execute_watch`
turns a crash into `mcp-coder watch: crashed: <exc>` and exit 1.

## DATA

`follow` returns 0 / 1 / 3 (step 1); `execute_watch` returns it unchanged. Bad combination → exit 2
(`SystemExit` from `parser.error`, usage on stderr, no stdout).

## Tests (write first) — `tests/cli/commands/test_watch.py`

New class `TestFollow`:

1. `test_follow_with_another_option_exit_2`, parametrised over one argv per `WATCH_DEFAULTS` key:
   `--issue 43`, `--issues 43`, `--epic 5`, `--repo other`, `--idle 5`, `--stall 5`, `--report 5`,
   `--output x.out`, `--watch-only`, `--since 30`, `--log-dir logs` — each with `--follow f.out`,
   through `_main` → `SystemExit` code 2, `captured.out == ""`, `"--follow"` in `captured.err`.
   Add one assertion that the parametrisation covers every key of `watch.WATCH_DEFAULTS`
   (e.g. a module-level dict argv-by-key used for the parametrisation, asserted equal in keys).
2. `test_follow_allows_log_level`: `create_parser().parse_args(["--log-level", "DEBUG", "watch", "--follow", "f.out"])`
   then `watch.validate_watch(args, parser)` does not raise.
3. `test_follow_dispatches_without_hub_import(tmp_path, monkeypatch, capsys)`: write
   `[10:00:00] #12 running\n  log: x\n[10:00:01] RESULT: idle\n` to `tmp_path / "watch_1.out"`;
   `monkeypatch.setitem(sys.modules, name, None)` for `"mcp_coder.hub.core.watch"` and
   `"mcp_coder.hub.core.repos"` (an import of either then raises); `_execute("--follow", str(file)) == 0`;
   stdout is the two event lines. This covers the dispatch and the "no `hub` import" requirement.
4. `test_follow_crash_exit_1`: `monkeypatch.setattr(watch, "follow", <raises RuntimeError("boom")>)`;
   `_execute("--follow", "f.out") == 1`; `"mcp-coder watch: crashed: boom"` in stderr.
5. Extend `TestArguments.test_defaults` with `assert args.follow is None`.

## Docs — `docs/cli-reference.md`, `### watch`

- Usage block: add a second line `mcp-coder watch --follow FILE`.
- One bullet: `--follow FILE` prints the event lines (`[HH:MM:SS] …` and `  label:` lines) of a
  watch's `--output` FILE as it grows, resuming from `FILE.cursor`, and ends after the `RESULT:` line;
  no other watch option allowed. Exit codes: 0 after `RESULT:`, 1 FILE gone or stdout failed,
  3 its parent process is gone or 35 min without a new line.
- Keep the section short (the file has about 46 lines of room).
