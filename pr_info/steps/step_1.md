# Step 1 — Move the config schema to `user_config_schema.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`): cut whole top-level
> statements and paste them unchanged; besides that, edit only imports and the docstrings named here.
> Update the tests first (they fail with ModuleNotFoundError), then do the source move, then run the checks.
> Produce exactly one commit.

## WHERE

- Create: `src/mcp_coder/utils/user_config_schema.py`
- Modify: `src/mcp_coder/utils/user_config.py`
- Modify (imports only, plus one docstring):
  - `tests/utils/test_user_config_schema.py`
  - `tests/utils/test_user_config_dispatch_delay.py`
  - `tests/cli/test_resolver_utils.py`

## WHAT (moved unchanged)

```python
@dataclass(frozen=True, slots=True)
class FieldDef: ...                                    # field_type, required, env_var
_CONFIG_SCHEMA: dict[str, dict[str, FieldDef]] = {...}
def _get_field_def(section: str, key: str) -> FieldDef | None: ...
```

## Precondition

`mcp__mcp-tools-py__list_symbols("src/mcp_coder/utils/user_config.py")` lists `FieldDef`, `_CONFIG_SCHEMA`, `_get_field_def` as the first three symbols, consecutively. If not, write one line to `pr_info/.blocked.txt` and stop.

## Tests first

1. `tests/utils/test_user_config_schema.py`
   - Docstring line 1: `"""Tests for config schema and type validation in user_config module."""` → `"""Tests for config schema and type validation in user_config_schema and user_config modules."""`
   - Imports:
     ```python
     from mcp_coder.utils.user_config import get_config_values
     from mcp_coder.utils.user_config_schema import (
         _CONFIG_SCHEMA,
         FieldDef,
         _get_field_def,
     )
     ```
2. `tests/utils/test_user_config_dispatch_delay.py`
   ```python
   from mcp_coder.utils.user_config import (
       DEFAULT_DISPATCH_DELAY_SECONDS,
       get_dispatch_delay_seconds,
   )
   from mcp_coder.utils.user_config_schema import _get_field_def
   ```
   `_LOAD_CONFIG = "mcp_coder.utils.user_config.load_config"` stays: `load_config` does not move.
3. `tests/cli/test_resolver_utils.py`: `from mcp_coder.utils.user_config import _CONFIG_SCHEMA` → `from mcp_coder.utils.user_config_schema import _CONFIG_SCHEMA`.

No patch target changes in this step.

## Implementation

### ALGORITHM

```
block = user_config.py from "@dataclass(frozen=True, slots=True)" above "class FieldDef"
        through the last line of _get_field_def ("    return None")
create user_config_schema.py = docstring + "from dataclasses import dataclass" + 2 blank lines + block
delete block (and the 2 blank lines after it) from user_config.py
user_config.py: remove "from dataclasses import dataclass"
user_config.py: add "from .user_config_schema import _CONFIG_SCHEMA, FieldDef, _get_field_def"
```

### New module header (HOW)

```python
"""Schema of the user config file (config.toml).

Defines the known sections and fields: each field's type, whether it is
required, and the environment variable that overrides it.
"""

from dataclasses import dataclass
```

No logger (the moved code does not log). No import from `user_config` (keeps the schema dependency-free; no cycle).

### `user_config.py` imports afterwards (DATA)

```python
import logging
import os
import tomllib
from pathlib import Path
from typing import Any

from ..config.toml_utils import format_toml_error
from .config_hints import unknown_key_hint
from .log_utils import log_function_call
from .user_app_data import get_user_app_data_dir
from .user_config_schema import _CONFIG_SCHEMA, FieldDef, _get_field_def
```

All uses of `FieldDef`, `_CONFIG_SCHEMA`, `_get_field_def` in `user_config.py` (`get_config_values`, `_verify_section`, `_verify_wildcard_repos`, `verify_config`) stay textually unchanged.

## Checks

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_mypy_check`
3. `mcp__mcp-tools-py__run_ruff_check`
4. `mcp__mcp-tools-py__run_lint_imports_check`
5. `mcp__mcp-tools-py__run_pytest_check` with the unit filter from `summary.md` and `extra_args=["tests/utils/test_user_config.py", "tests/utils/test_user_config_schema.py", "tests/utils/test_user_config_dispatch_delay.py", "tests/utils/test_verify_config.py", "tests/cli/test_resolver_utils.py"]`

If a check fails and the fix needs an edit outside the allowed edits in `summary.md`, write one line to `pr_info/.blocked.txt` and stop.

## Commit

`refactor(user_config): move config schema to user_config_schema`
