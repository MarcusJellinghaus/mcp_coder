# Step 1: Config keys `inputs` and `check`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) only. Write the tests first, then the code. Run
pylint, mypy and the fast pytest selection, format, and commit once.

## WHERE

- `src/mcp_coder/utils/setup_config.py`
- `tests/utils/test_setup_config.py`
- `docs/configuration/setup.md`, `docs/configuration/project-config.md`

## WHAT

```python
_STEP_KEYS = frozenset({"argv", "builtin", "name", "timeout", "inputs", "check"})

@dataclass(frozen=True)
class SetupStep:
    argv: tuple[str, ...] | None
    builtin: str | None
    name: str | None
    timeout: int
    inputs: tuple[str, ...] = ()          # relative file paths, argv steps only
    check: tuple[str, ...] | None = None  # argv run by `setup --check`

def _parse_step(source: str, index: int, raw: Any, project_dir: Path) -> SetupStep: ...
```

`load_setup_config(project_dir)` passes `project_dir` to `_parse_step`.
Defaults keep every existing `SetupStep(argv, builtin, name, timeout)` call valid.

## HOW

- Import `check_path_within` from `mcp_coder.utils.fs` (shim; never from
  `mcp_coder_utils`).
- Unknown-key message lists all keys: `expected argv, builtin, name, timeout,
  inputs or check`.
- On a `builtin` step, `inputs` or `check` raise the same style of error as
  `timeout`: "... inputs is only allowed with argv" / "... check is only
  allowed with argv". Generalise the existing timeout check into a loop over
  `("timeout", "inputs", "check")`.

## ALGORITHM

```
inputs = raw.get("inputs"); if present:
    must be non-empty list of non-empty str, else _invalid(... "a non-empty list of relative paths")
    for p: if Path(p).is_absolute() (or PurePosix/PureWindows absolute) -> _invalid
           try check_path_within(p, project_dir) except (ValueError, OSError) -> _invalid
check = raw.get("check"); if present: non-empty list of str, else _invalid(... "a non-empty list of strings")
return SetupStep(tuple(argv), None, name, timeout, tuple(inputs or ()), tuple(check) if check else None)
```

Reject absolute paths explicitly before `check_path_within` (an absolute path
inside the project would otherwise pass). Treat a path starting with `/` or `\`
or with a drive letter as absolute on every OS, so one config behaves the same
everywhere.

## DATA

`SetupStep.inputs: tuple[str, ...]` (as written in the config),
`SetupStep.check: tuple[str, ...] | None`. All errors are `ValueError` with the
standard `Invalid [tool.mcp-coder.setup] steps[i].<key> in <file>: expected ...`
message.

## Tests (write first)

In `tests/utils/test_setup_config.py`:

- `inputs` and `check` parse into tuples; absent → `()` / `None`.
- Errors: `inputs = []`, `inputs = "x"`, `inputs = [1]`, absolute path
  (`/etc/x`, `C:/x`), `../outside`, `check = []`, `check = [1]`.
- `inputs` / `check` on `{ builtin = "python" }` → error naming the key.
- Unknown key message mentions `inputs` and `check`.

## Docs

- `docs/configuration/setup.md` schema table: rows for `inputs` (no, `argv`
  only; non-empty list of relative file paths inside the project; hashed by
  `setup --check`) and `check` (no, `argv` only; command run by
  `setup --check` in the project dir, exit 0 = current). Both are errors on a
  `builtin` step. Add the note: an older mcp-coder rejects these keys as
  unknown, so upgrade tool envs before a target repo uses them.
- `docs/configuration/project-config.md`: where unknown setup keys are
  mentioned, list the new keys (if no such text exists, add one bullet under
  "Wrong value" for `setup`: unknown step keys are a config error; valid keys
  are `argv`, `builtin`, `name`, `timeout`, `inputs`, `check`).
