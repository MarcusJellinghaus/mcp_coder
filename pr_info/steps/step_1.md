# Step 1 — `jenkins_operations/executor.py`: Executor conventions and `find_waiting_build`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
only. Follow TDD: move/write the tests first, then the code. Run the checks listed in the
summary, then commit with the message at the end. Do not touch other steps' files.

## Precondition

`find_waiting_build` and `build_jenkins_label` are defined in
`src/mcp_coder/cli/commands/coordinator/core.py`. If not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/jenkins_operations/executor.py`
- Modified: `src/mcp_coder/jenkins_operations/builds.py`,
  `src/mcp_coder/cli/commands/coordinator/core.py`, `commands.py`, `command_templates.py`,
  `tools/jenkins_watch_labels.py`, `tools/jenkins_watch_issues.py`
- Tests: `git mv` (use `mcp__mcp-workspace__move_file`)
  `tests/cli/commands/coordinator/test_core_capacity.py` → `tests/jenkins_operations/test_executor.py`;
  modify `tests/cli/commands/coordinator/test_commands_output_lines.py`

## WHAT

```python
# executor.py
LABEL_SEPARATOR = " - "
SECTION_START_MARKER = "command execution"
SECTION_END_MARKER = "archive after execution"
UNNAMED_WARNING_AFTER = timedelta(minutes=60)

def build_jenkins_label(repo_name: str, identifier: str, action: str) -> str: ...
def is_unnamed(display_name: str, number: int) -> bool: ...
def find_waiting_build(jenkins_client: JenkinsClient, job_path: str) -> BuildInfo | None: ...
```

Module docstring: the Executor job's conventions. The label is
`<repo> - <identifier> - <action>`; the Executor job (outside this repo) appends
` - #<build>` to form the display name. The markers are echoed around the mcp-coder
command (start marker only by the Windows template).

## HOW

- `find_waiting_build`, `UNNAMED_WARNING_AFTER` and their docstrings move verbatim from
  `core.py`; the waiting filter becomes `[b for b in builds if is_unnamed(b.display_name, b.number)]`.
  New module logger `logging.getLogger(__name__)`.
- Imports in `executor.py`: `from ..utils.log_utils import OUTPUT`, `from .models import BuildInfo`,
  `JenkinsClient` only under `if TYPE_CHECKING:` (with `from __future__ import annotations`
  or a string annotation) — `client → builds → executor → client` would be circular.
- `builds.log_filename`: replace `display_name and display_name != f"#{number}"` with
  `not is_unnamed(display_name, number)`; `from .executor import is_unnamed`.
- `core.py`: delete `build_jenkins_label`, `UNNAMED_WARNING_AFTER`, `find_waiting_build`;
  `dispatch_workflow` imports `build_jenkins_label` from `....jenkins_operations.executor`;
  drop now-unused imports (`timedelta`, `datetime`/`UTC` if unused, `BuildInfo`,
  `job_url_path` if unused, `OUTPUT` if unused); remove "Executor capacity check" from the module docstring.
- `commands.py`: import `build_jenkins_label`, `find_waiting_build` from
  `....jenkins_operations.executor` instead of `.core`.
- `command_templates._windows_template`: interpolate the markers in the rf-string —
  `echo {SECTION_START_MARKER}  =====================================` and
  `echo {SECTION_END_MARKER} =======================================`. The rendered text
  must be byte-identical to today. Linux and test templates are not changed.
- `tools/jenkins_watch_labels.py`, `tools/jenkins_watch_issues.py`: import
  `find_waiting_build` from `mcp_coder.jenkins_operations.executor`
  (`load_repo_config` stays imported from coordinator core until step 3).

## ALGORITHM

```
build_jenkins_label: return LABEL_SEPARATOR.join((repo_name, identifier, action))
is_unnamed:          return display_name in ("", f"#{number}")
find_waiting_build:  builds = client.get_recent_builds(path=job_path, statuses=["running"])
                     waiting = [b for b in builds if is_unnamed(b.display_name, b.number)]
                     warn for each waiting build older than UNNAMED_WARNING_AFTER
                     return None if not waiting; log OUTPUT busy line; return waiting[-1]
```

## DATA

`build_jenkins_label("mcp_coder", "#12", "implement") == "mcp_coder - #12 - implement"`;
`is_unnamed("", 5)`, `is_unnamed("#5", 5)` are True; `is_unnamed("#4", 5)` and
`is_unnamed("x - #1 - plan - #5", 5)` are False.

## Tests (first)

- `tests/jenkins_operations/test_executor.py`: the moved capacity tests with
  `from mcp_coder.jenkins_operations.executor import find_waiting_build` and
  `LOGGER_NAME = "mcp_coder.jenkins_operations.executor"` (otherwise the "no warning"
  tests check nothing). Add tests for `build_jenkins_label` and `is_unnamed`.
- `test_commands_output_lines.py`: import `find_waiting_build` from the new module.
- A test asserting `IMPLEMENT_COMMAND_WINDOWS` contains
  `f"echo {SECTION_START_MARKER}  ====="` and `f"echo {SECTION_END_MARKER} ====="`
  (add to the existing command-template test file).
- Existing `tests/jenkins_operations/test_builds.py` `log_filename` tests must still pass.

## Commit

`refactor(jenkins_operations): move Executor conventions and find_waiting_build`
