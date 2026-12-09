# Step 2 — Move `create_default_config` to `user_config_template.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`). Do everything below in
> ONE commit: the test rename, the move, the consumer imports and all 11 patch-target changes. A missed
> patch target still resolves but redirects nothing, and the test then writes the real
> `~/.mcp_coder/config.toml`. Rename the test file first with `move_file`, then update the tests, then
> move the source, then run the checks.

## WHERE

- Rename: `tests/utils/test_user_config_create_default.py` → `tests/utils/test_user_config_template.py`
- Create: `src/mcp_coder/utils/user_config_template.py`
- Modify:
  - `src/mcp_coder/utils/user_config.py` (function out, `log_function_call` import out)
  - `src/mcp_coder/utils/__init__.py`
  - `src/mcp_coder/cli/commands/init.py`
  - `src/mcp_coder/cli/commands/coordinator/commands.py`
  - `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py`
  - `tests/cli/commands/test_init.py`

## WHAT (moved unchanged)

```python
@log_function_call
def create_default_config() -> bool: ...   # True if created, False if config.toml already exists
```

## Tests first

1. `mcp__mcp-workspace__move_file("tests/utils/test_user_config_create_default.py", "tests/utils/test_user_config_template.py")`
2. `tests/utils/test_user_config_template.py`
   - Module docstring (lines 1–5): keep all of it, including the "Split out of ``test_user_config.py``, following the existing ``test_user_config_schema`` / ``test_user_config_repo_matching`` convention." sentence. Replace only a file/module name in it that no longer exists after this PR, with its new name; change nothing else. Do not delete the sentence. (All three names it cites still exist after this PR, so the expected result is an unchanged docstring.)
   - `from mcp_coder.utils.user_config import create_default_config` → `from mcp_coder.utils.user_config_template import create_default_config`
   - All 10 `"mcp_coder.utils.user_config.get_config_file_path"` → `"mcp_coder.utils.user_config_template.get_config_file_path"` (`edit_file` with `replace_all=True`).
3. `tests/cli/commands/test_init.py`, `test_init_template_content_valid_toml_with_sections` (stays in `TestInitCommand`):
   - function-local `from mcp_coder.utils.user_config import (` → `from mcp_coder.utils.user_config_template import (` (keep the parenthesised form)
   - `"mcp_coder.utils.user_config.get_config_file_path",` → `"mcp_coder.utils.user_config_template.get_config_file_path",`

All other `create_default_config` patches target the CLI modules (`mcp_coder.cli.commands.init.create_default_config`, `...coordinator.commands.create_default_config`, `...coordinator.commands_vscodeclaude.create_default_config`). They keep working because each CLI module still binds the plain name. Do not touch them.

## Implementation

### ALGORITHM

```
block = user_config.py from "@log_function_call" above "def create_default_config"
        through its "    return True"
create user_config_template.py = docstring + 2 imports + 2 blank lines + block
delete block (and the 2 blank lines before it) from user_config.py; remove "from .log_utils import log_function_call"
for each consumer: drop create_default_config from the .user_config import, add an import from .user_config_template
```

### New module header (HOW)

```python
"""Default user config file (config.toml) writer.

Creates ~/.mcp_coder/config.toml from a commented template on first use.
"""

from .log_utils import log_function_call
from .user_config import get_config_file_path
```

`log_function_call` comes from `.log_utils`, not via `.user_config`. No logger needed.

### Consumer imports (DATA)

- `src/mcp_coder/utils/__init__.py` (`# isort: skip_file`: keep the position, new line directly after the `.user_config` line):
  ```python
  from .user_config import get_config_file_path, get_config_values
  from .user_config_template import create_default_config
  ```
  `__all__` unchanged.
- `src/mcp_coder/cli/commands/init.py`:
  ```python
  from ...utils.user_config import get_config_file_path
  from ...utils.user_config_template import create_default_config
  ```
- `src/mcp_coder/cli/commands/coordinator/commands.py`:
  ```python
  from ....utils.user_config import (
      get_config_file_path,
      get_dispatch_delay_seconds,
      load_config,
  )
  from ....utils.user_config_template import create_default_config
  ```
- `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py`:
  ```python
  from ....utils.user_config import (
      get_config_file_path,
      load_config,
  )
  from ....utils.user_config_template import create_default_config
  ```

Call sites `create_default_config()` stay unchanged.

## Checks

1. `mcp__mcp-workspace__search_files(pattern="mcp_coder\\.utils\\.user_config\\.get_config_file_path", glob="tests/utils/test_user_config_template.py")` → 0 matches. Same for `glob="tests/cli/commands/test_init.py"` → 0 matches. Otherwise fix before continuing.
2. `mcp__mcp-workspace__search_files(pattern="create_default_config", glob="src/**/*.py")`: only the 4 import lines above, the `__all__` entry, the definition in `user_config_template.py` and the unchanged call sites.
3. `mcp__mcp-tools-py__run_format_code`
4. `mcp__mcp-tools-py__run_mypy_check`
5. `mcp__mcp-tools-py__run_ruff_check`
6. `mcp__mcp-tools-py__run_lint_imports_check`
7. `mcp__mcp-tools-py__run_pytest_check` with the unit filter from `summary.md` and `extra_args=["tests/utils/test_user_config_template.py", "tests/utils/test_user_config.py", "tests/cli/commands/test_init.py", "tests/cli/commands/test_init_gitignore.py", "tests/cli/commands/test_init_file_access.py", "tests/cli/commands/coordinator", "tests/workflows/vscodeclaude/test_active_set_invariant.py"]`
8. `tests/utils/test_user_config_template.py` collects 10 tests (`--collect-only -q`).

If a check fails and the fix needs an edit outside the allowed edits in `summary.md`, write one line to `pr_info/.blocked.txt` and stop.

## Commit

`refactor(user_config): move create_default_config to user_config_template`
