# Step 4: Staged check `check_setup` and the `check` runner

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`) only. It extends `src/mcp_coder/install/setup_state.py`
from step 3. Write the tests first, then the code. Run pylint, mypy and the
fast pytest selection, format, and commit once.

## WHERE

- `src/mcp_coder/install/setup_state.py`
- `tests/install/test_setup_state.py`

## WHAT

```python
CHECK_TIMEOUT = 60  # seconds for one `check` command; not the step's timeout

@dataclass(frozen=True)
class SetupCheckResult:
    status: Literal["current", "outdated", "no_record"]
    reason: str | None = None   # outdated only
    output: str = ""            # captured output of a failed `check`

class SetupCheckError(Exception):
    """A `check` command could not start or timed out; message is user-facing."""
    def __init__(self, message: str, *, timed_out: bool) -> None: ...

def check_setup(project_dir: Path, config: SetupConfig, *, skip_overrides: bool) -> SetupCheckResult: ...
def _run_check(step: SetupStep, project_dir: Path, overlay: dict[str, str]) -> tuple[bool, str]: ...
```

The caller loads the config (and handles its `ValueError`); `check_setup`
never loads it, so `verify` can pass the config it already has.

## HOW

- Imports: `resolve_executable`, `setup_env_overlay`, `venv_python` from
  `..utils.executable`; `CommandOptions`, `execute_subprocess` from
  `..utils.subprocess_runner`.
- `_run_check` is its own call (not `_run_argv_step`): `capture_output=True`,
  `timeout_seconds=CHECK_TIMEOUT`, `cwd=str(project_dir)`, `env=overlay or None`.

## ALGORITHM

```
if not config.steps: return current
record = read_record(project_dir); if record is None: return no_record
current = _snapshot(config, project_dir, skip_overrides)
if [s["hash"] for s in record] != [s["hash"] for s in current]: return outdated("setup steps changed")
if config.uses_python() and venv_python(project_dir / ".venv") is None: return outdated("environment missing")
for rec, cur in zip(record, current): for p, h in cur["inputs"].items(): if rec["inputs"].get(p) != h: return outdated(f"{p} changed")
after_python = False; for step: track after_python; if step.check: ok, out = _run_check(step, dir, setup_env_overlay(dir, after_python));
    if not ok: return outdated(f"{step.label} check failed", output=out)
return current
```

`_run_check`: `resolve_executable(check[0], project_dir, path=overlay.get("PATH"))`
is None → `SetupCheckError(f"{label}: check {check[0]!r} not found", timed_out=False)`;
`result.timed_out` → `SetupCheckError(f"{label}: check timed out after {CHECK_TIMEOUT}s", timed_out=True)`;
`result.execution_error` → `SetupCheckError(f"{label}: check {error}", timed_out=False)`;
return `(result.return_code == 0, stdout + stderr joined, stripped)`.

## DATA

`SetupCheckResult` as above. Reason strings (used verbatim in the CLI message
and `verify`): `setup steps changed`, `environment missing`, `<path> changed`,
`<label> check failed`.

## Tests (write first)

Patch `execute_subprocess`, `resolve_executable` and `venv_python` in
`mcp_coder.install.setup_state`; build records with `write_record` (patch
`_record_ignored` → True) or by writing JSON directly.

- No steps → current, no record needed.
- No record / corrupt record → `no_record`.
- Added, removed or changed step → `setup steps changed`; renamed step or
  changed `timeout` → still current.
- `python` step + no venv interpreter → `environment missing` (checked before
  inputs).
- Changed input → `<path> changed`; input created or deleted after the record
  → changed; first mismatch wins.
- Failing `check` → outdated with label and captured output; passing → current;
  inputs and check both declared → both evaluated; neither → current.
- Order: a changed input stops before any `check` runs.
- `check` after a `python` step gets the overlay (`env` has `VIRTUAL_ENV`);
  before it, `env is None`.
- Options: `capture_output=True`, `timeout_seconds == CHECK_TIMEOUT`.
- `check[0]` not found → `SetupCheckError(timed_out=False)`; timeout →
  `SetupCheckError(timed_out=True)`; execution error → `timed_out=False`.
