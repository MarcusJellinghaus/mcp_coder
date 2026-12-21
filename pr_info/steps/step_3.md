# Step 3 — Unnamed running build held until named

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` with TDD: tests first, then code. Contract row: WC-96. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/builds.py` — new `named()`
- `src/mcp_coder/hub/core/watch/step.py` — `Watch._build_lines`
- `src/mcp_coder/hub/core/watch/epic_watch.py` — `EpicWatch._baseline`
- Tests: `tests/hub/core/watch/test_scenarios_issue.py`, `tests/hub/core/watch/test_scenarios_epic.py`

## WHAT

```python
# builds.py
from mcp_coder.jenkins_operations.executor import is_unnamed

def named(build: BuildInfo) -> bool:
    """Return whether the build has a display name of its own (not ``""`` or ``#<n>``).

    An executor build waiting for an agent keeps ``#<n>`` until the pipeline
    sets its name from ``LABEL``. Same test as ``since.py`` and the hub's
    waiting-build cells (``is_unnamed``).
    """
    return not is_unnamed(build.display_name, build.number)
```

## HOW / ALGORITHM

`_build_lines`: filter once at the top, before both printing and recording `statuses`:

```
own = [b for listed in builds.values() for b in listed
       if b.status != "running" or named(b)]
... unchanged: shown, build_lines(...), self._state.statuses = {...own...}
```

`EpicWatch._baseline`: in the loop that records `statuses`, skip `build.status == "running" and not named(build)`.

An unnamed running build is thus neither printed nor recorded; once named, its status is "new" and `running  #9  <name>` prints. Nothing else filters: `any_running`, label results and hub rules still see the build.

`hub/core/watch` already imports from `jenkins_operations` (`builds.describe`, `console_log`), so the new import needs no contract change.

## Tests (write first)

- `test_wc96_running_line_waits_for_the_build_name` (issue mode): `replace(make_build(9, status="running"), display_name="#9")` — keep `label` set so the build maps to #43. After the start no `running` line; then `harness.jenkins.put(replace(build, display_name="mcp_coder - #43 - implement - #9"))` → exactly one `running  #9  mcp_coder - #43 - implement - #9` line.
- Epic: a key newly watched after the start with an unnamed running build prints its `running` line once the build is named (follow the WC-72 join tests for the harness setup).
- Existing WC-31 tests (unnamed build with `label=None`) stay green.

## DATA

`named(build: BuildInfo) -> bool`.
