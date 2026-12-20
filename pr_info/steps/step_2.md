# Step 2 — Warn about `test` steps without a JUnit report in `CommandToolkit.verify()`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_2.md`) only; step 1 (hint rows) is already in place.
> Write the tests first, then the code. Keep the change minimal. Make one commit
> containing tests, code and the doc changes, with all project checks passing.

## WHERE

- `src/mcp_coder/toolkits/command/toolkit.py`: `CommandToolkit.verify()` and module constants
- `tests/toolkits/command/test_toolkit_describe.py`
- `tests/cli/commands/verify/test_project_toolkit.py`: extend `test_command_project_passes`
- `docs/configuration/toolkits.md`

## WHAT

Module constants in `toolkit.py`:

```python
_JUNIT_DOCS_URL = (
    "https://github.com/MarcusJellinghaus/mcp_coder/blob/main/"
    "docs/configuration/toolkits.md#npm"
)
_NO_JUNIT_MESSAGE = "no JUnit report; failures come back as one finding per step"
_NO_JUNIT_HINT = (
    'set parser = "junit" and report = "reports/junit.xml" on the step, with a '
    f"test reporter that writes that file; see {_JUNIT_DOCS_URL}"
)
```

`verify()` keeps its signature:
`def verify(self, project_dir: Path, action: str | None = None) -> list[VerifyItem]`.
Update its docstring: the return value also includes a warning per `test` step
without the `junit` parser.

## HOW

Only the existing step loop in `verify()` changes. The missing-executable check stays as it is.
`run()`, `parse_config` and the format pre-flight are unchanged.

## ALGORITHM

```
for step_action, depths in parsed.steps.items():
    if action is not None and step_action != action: continue
    for depth, steps in depths.items():
        for index, step in enumerate(steps, start=1):
            (existing missing-executable check, unchanged)
            if step_action == "test" and step.parser != "junit":
                items.append(VerifyItem(name=f"test.{depth}[{index}]", status="warning",
                    message=f"{step.label}: {_NO_JUNIT_MESSAGE}", hint=_NO_JUNIT_HINT))
```

## DATA

- One `VerifyItem(status="warning")` per non-`junit` `test` step. The list is no
  longer empty for such configs, so the single `ok` fallback item does not apply.
- No warning for `junit` steps, for `format` / `check` steps, or when
  `action` is another action.

## Tests (write first)

`tests/toolkits/command/test_toolkit_describe.py` (class `TestVerify`):

- `test_clean_config_is_single_ok`: change the test step to a `junit` one, e.g.
  `_UNIT_JUNIT = {"argv": ["fakenpm", "test", "--unit"], "parser": "junit", "report": "r.xml"}`.
  The expected result stays `[VerifyItem(name="command", status="ok")]`.
- New parametrized test `test_junit_warning` (parameters: config, `action`
  passed to `verify()`, default `None`):
  - `{"test": {"quick": [_UNIT]}}` → exactly one item:
    name `"test.quick[1]"`, status `"warning"`,
    message `"fakenpm test --unit: no JUnit report; failures come back as one finding per step"`,
    and a hint containing `parser = "junit"`, `reports/junit.xml` and `toolkits.md`;
  - `{"test": {"quick": [_UNIT_JUNIT]}}` → `[VerifyItem(name="command", status="ok")]`;
  - `{"check": {"quick": [_LINT]}}` → `[VerifyItem(name="command", status="ok")]`;
  - `{"check": {"quick": [_LINT]}, "test": {"quick": [_UNIT]}}` with
    `action="check"` → `[VerifyItem(name="command", status="ok")]` (the
    per-action call `_verify_actions` makes; the exit-code test step is out of
    scope).

`tests/cli/commands/verify/test_project_toolkit.py`:

- Extend `test_command_project_passes`. Its `_COMMAND_TOML` uses exit-code test
  steps for `quick`, `standard` and `unattended`. Additionally assert:
  - `ok is True` (already asserted) and no `[ERR]` line (already asserted);
  - one `[WARN]` row per test depth whose label starts with `test.` and ends with `[1]`;
  - a line whose stripped text starts with `-> set parser = "junit"`.
- The existing `@`-depth-row regex does not match the `test.<depth>[1]` labels; keep it.
- Assert that the `command [OK]` row moves into the groups (issue Constraints):
  `test` now returns only warnings, so nothing is shared. With the default
  `indent=4`:
  - no line starts with `"      command "` (6 spaces: the global-item indent
    directly under the Toolkit row);
  - the line right after the `"      format"` header and the line right after
    the `"      check"` header each start with `"        command "` (8 spaces)
    and contain `[OK]`.

## Docs — `docs/configuration/toolkits.md`

- § Command toolkit → § Errors: add the bullet
  "`mcp-coder verify` warns about each `test` step whose parser is not `junit`:
  its failures come back as one finding per step instead of one per failing
  test. The hint points to the [npm example](#npm). The warning doesn't fail verify."
- § Bindings, the `mcp-coder verify` list, "command toolkit only" bullet:
  add "and warns about `test` steps without a JUnit report".
- § Examples → npm, in the bullets after the config block, add:
  "vitest: add a `junit` reporter writing `reports/junit.xml` next to the
  default reporter, e.g. `--reporter=default --reporter=junit
  --outputFile.junit=reports/junit.xml` (not verified against vitest)."
  The existing "Gitignore `reports/`" bullet stays and covers it.
