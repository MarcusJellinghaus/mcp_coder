# Step 5 — `positive_float`, `since_arg`, `Tee`, `tee_output` move to `utils`

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Shared helpers moved out of modules #1878 deletes") and this file, `pr_info/steps/step_5.md`. Implement only this step, test first. The old watcher (`tools/jenkins_watch.py`, `jenkins_tools/watch_cli.py`) must behave exactly as before; its tests stay green unchanged. Do not edit `src/mcp_coder/jenkins_tools/watch.py`. One commit.

## WHERE

- `src/mcp_coder/utils/argparse_types.py` (add `positive_float`, `since_arg`)
- `src/mcp_coder/utils/tee_output.py` (new: `Tee`, `tee_output`)
- `src/mcp_coder/jenkins_tools/watch_output.py` (remove the moved definitions)
- `src/mcp_coder/jenkins_tools/watch_since.py` (drop the `since_arg` definition and its `positive_float` import; re-export `since_arg`)
- `src/mcp_coder/jenkins_tools/watch_cli.py` (imports from `utils`; keeps its `--output` checks)
- `tests/utils/test_argparse_types.py` (extend or create), `tests/utils/test_tee_output.py` (new)

## WHAT

```python
# utils/argparse_types.py
def positive_float(value: str) -> float: ...          # moved unchanged
def since_arg(value: str) -> float | datetime.time:   # moved unchanged: "HH:MM[:SS]" or positive minutes

# utils/tee_output.py
class Tee:                                            # moved unchanged
    def __init__(self, stream: TextIO, copy: TextIO) -> None: ...
    def write(self, text: str) -> int: ...
    def flush(self) -> None: ...

@contextmanager
def tee_output(output: Path) -> Iterator[None]:
    """Copy stdout to a new file while the block runs.

    Raises:
        FileExistsError: ``output`` exists; nothing is written then.
    """
```

## HOW

- `watch_since.py`: `from mcp_coder.utils.argparse_types import since_arg  # noqa: F401  # re-export for tests until #1878`.
- `watch_cli.py`: keep the behaviour of today's `tee_output(args, parser)` in a small module-level helper outside `main` (its C901 baseline must not grow):

```python
@contextmanager
def _tee(args: argparse.Namespace, parser: argparse.ArgumentParser) -> Iterator[None]:
    if args.output is None:
        yield
        return
    if args.list or args.inspect is not None:
        parser.error("--output: watch mode only, not with --list or --inspect")
    with ExitStack() as stack:
        try:
            stack.enter_context(tee_output(args.output))
        except FileExistsError:
            parser.error(f"--output: {args.output} exists")
        yield
```

  Only entering the context is guarded, so an exception raised inside the block is never taken for an existing file. `main` uses `with _tee(args, parser):` where it used `with tee_output(args, parser):`.
- `utils/tee_output.py` must not import `argparse` (hub-free utility; only the CLI and the old watcher use it).

## ALGORITHM (`tee_output`)

```
output.parent.mkdir(parents=True, exist_ok=True)
copy = open(output, "x", encoding="utf-8")        # FileExistsError propagates
stdout = sys.stdout; sys.stdout = Tee(stdout, copy)
try: yield
finally: sys.stdout = stdout; copy.close()
```

## DATA

- Unchanged return values; `since_arg` raises `ValueError` / `argparse.ArgumentTypeError` as today (argparse turns both into exit 2).

## Tests (write first)

- `positive_float("1.5") == 1.5`; `"0"`, `"-1"`, `"abc"` raise `ArgumentTypeError`.
- `since_arg("14:32")` is a `time`; `since_arg("120") == 120.0`; `"25:00"` raises `ValueError`.
- `tee_output`: creates missing parent folders; the file holds exactly what was printed; `sys.stdout` is restored after the block and after an exception; an existing file raises `FileExistsError` and is unchanged.
- Old watcher `--output` tests stay green unchanged.
