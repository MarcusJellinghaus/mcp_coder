# Step 6: `verify` Setup row shows the setup state

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_6.md`) only. It uses `check_setup` / `SetupCheckError`
from step 4. Write the tests first, then the code. Run pylint, mypy,
lint-imports, tach and the fast pytest selection, format, and commit once.

## WHERE

- `src/mcp_coder/cli/commands/verify_setup.py`
- `tests/cli/commands/test_verify_setup.py`
- `docs/configuration/setup.md`, `docs/configuration/project-config.md`,
  `docs/repository-setup/README.md`

## WHAT

`setup_rows(project_dir, symbols, out, *, indent=4) -> bool` keeps its
signature. New private helper:

```python
def _setup_state(project_dir: Path, config: SetupConfig) -> tuple[str, str | None, tuple[str, str] | None]:
    """Return (status, state text, problem) from check_setup."""
```

## HOW

- Import `check_setup`, `SetupCheckError` from `...install.setup_state`.
- Static loop: resolve both `step.argv[0]` and, when set, `step.check[0]` with
  the same path and the same rule (warning after `python` with no `.venv`,
  else error). Message for a check: `f"{step.label}: check {check[0]!r} not found"`.
- Per `argv` step, each declared input with `not (project_dir / p).is_file()`
  → warning `f"{step.label}: input {p!r} not found"`.
- Then `check_setup(project_dir, config, skip_overrides=False)`.
- No duplicate rows: the `SetupCheckError` message for a missing `check[0]`
  equals the static message (`f"{label}: check {check[0]!r} not found"`), so
  a `SetupCheckError` whose message is already in `problems` is dropped. Each
  step's error shows once.

## ALGORITHM

```
try: result = check_setup(...)
except SetupCheckError as exc: problem = ("warning" if exc.timed_out else "error", str(exc)); state = None
    (problem not appended when str(exc) is already a message in problems)
else: state = "current" | f"outdated: {reason}" | "no record"; status = "ok" if current else "warning"
summary = base summary (unchanged); if config.steps and state: summary += f"; {state}"
worst over problems + state status; add Setup row, then one sub-row per problem
return "error" not in statuses
```

The state is a warning, never an error; with no steps the summary stays
`nothing to do`.

## DATA

Row examples: `Setup [OK] default: python built-in; current`,
`Setup [WARN] 1 step(s) from mcp-coder.toml; outdated: package-lock.json changed`,
`Setup [WARN] default: python built-in; no record`.

## Tests (write first)

- Add an autouse fixture patching `f"{_MODULE}.check_setup"` to return
  `SetupCheckResult("current")`, so existing tests stay independent of the
  record; update their expected summaries to include `; current`.
- no record / outdated → `[WARN]`, summary text, returns True.
- `SetupCheckError(timed_out=True)` → warning sub-row, True;
  `timed_out=False` → error sub-row, False.
- `check[0]` unresolvable → error; after `python` with no venv → warning.
- `check[0]` unresolvable and the patched `check_setup` raises
  `SetupCheckError("<label>: check '<cmd>' not found", timed_out=False)` →
  exactly one error sub-row with that message; returns False.
- Declared input missing → warning sub-row.
- No steps → `nothing to do`, `check_setup` result not appended.
- `check_setup` called with `skip_overrides=False`.

## Docs

- `docs/configuration/setup.md` "Check the config": drop "no step runs"; the
  row runs the same check as `setup --check` (which may run `check` commands)
  and shows `current`, `outdated: <reason>` or `no record` (warnings);
  `check[0]` resolved like `argv[0]`; missing inputs warned; a `check` that
  cannot start is an error, a timeout a warning.
- `docs/configuration/project-config.md` `setup` row / `docs/repository-setup/README.md`
  line on the `Setup` row: mention the setup state.
