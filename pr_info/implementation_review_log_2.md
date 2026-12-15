# review-implementation review log 2

## Round 1 — 2026-12-15

**Findings**:

`tests/cli/commands/verify/conftest.py:266` — low — The "exit 1 ⇔ `[ERR]` row" invariant can never fail. `_SpyBuilder.add()` collects rows from the same `add()` call that sets the recorder flag, so the assertion compares the recorder with itself. An `[ERR]` printed outside `RecordingSectionBuilder.add()`, such as a bare `print`, would go unnoticed. The issue requires the check to use row markers rather than text, so this only weakens the test; it is not a bug.
`src/mcp_coder/cli/commands/verify/probes.py:59` — low — `diagnose_setup` is typed `Callable[..., Any]` (also at `verify/project.py:52`), although `install/setup_state.py` exports `SetupProblem` / `SetupState`. mypy therefore can't check the `(problems, setup_state)` tuple that `setup_rows` unpacks; the other probe fields have concrete return types.

**Decisions**:

tasks

- In src/mcp_coder/cli/commands/verify/probes.py:59 and src/mcp_coder/cli/commands/verify/project.py:52, replace the `Callable[..., Any]` type of `diagnose_setup` with a concrete signature that returns the `(problems, setup_state)` tuple, using the `SetupProblem` / `SetupState` types exported by `install/setup_state.py` (e.g. `Callable[..., tuple[list[SetupProblem], SetupState]]`, matching the real function's parameters). If a runtime import would create a cycle or break the import-linter contracts, import the types under `TYPE_CHECKING`. Then run mypy so that the unpacking in `setup_rows` is type-checked.

**Changes**:

applied
applied
