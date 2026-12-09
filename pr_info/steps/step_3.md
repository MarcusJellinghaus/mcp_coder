# Step 3 — Move `TestFormatTomlError` to `tests/config/test_toml_utils.py`; final verification

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly.
> Pure test move (rules: `.claude/knowledge_base/refactoring_principles.md`): cut the whole class and paste
> it unchanged; besides that, edit imports only. Then run the full verification listed below.
> Produce exactly one commit.

## WHERE

- Modify: `tests/utils/test_user_config.py` (class out, imports)
- Modify: `tests/config/test_toml_utils.py` (class in at the end of the file, imports)

No source change: the class tests `mcp_coder.config.toml_utils.format_toml_error`, so its test belongs in the `toml_utils` test file.

## WHAT (moved unchanged)

```python
class TestFormatTomlError:   # 8 tests, no markers, uses only tmp_path, tomllib, pytest, format_toml_error
```

## Tests (the move itself)

### ALGORITHM

```
block = test_user_config.py from "class TestFormatTomlError:" through the line before the 2 blank lines above "class TestLoadConfig:"
append "\n\n" + block to the end of test_toml_utils.py
delete block and the 2 blank lines after it from test_user_config.py
test_user_config.py: remove "import tomllib" and "from mcp_coder.config.toml_utils import format_toml_error"
test_toml_utils.py: add "import tomllib"; add format_toml_error to the toml_utils import
```

### Imports afterwards (DATA)

`tests/config/test_toml_utils.py`:
```python
import logging
import tomllib
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.toml_utils import (
    TomlReadError,
    find_mcp_coder_table_lenient,
    format_toml_error,
    mcp_coder_section,
)
```

`tests/utils/test_user_config.py`:
```python
from pathlib import Path

import pytest

from mcp_coder.utils.user_config import (
    get_cache_refresh_minutes,
    get_config_file_path,
    get_config_values,
    load_config,
)
```

`tmp_path` is a built-in fixture; there is no file-local fixture to carry over.

## Checks

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_mypy_check`
3. `mcp__mcp-tools-py__run_ruff_check`
4. `mcp__mcp-tools-py__run_pytest_check` with the unit filter from `summary.md` and `extra_args=["tests/utils/test_user_config.py", "tests/config/test_toml_utils.py"]`

## Final verification (whole PR)

1. Test count: `mcp__mcp-tools-py__run_pytest_check(extra_args=["-o", "addopts=", "-p", "no:tach", "--collect-only", "-q", "tests/utils/test_user_config.py", "tests/utils/test_user_config_template.py", "tests/utils/test_user_config_schema.py", "tests/config/test_toml_utils.py", "tests/cli/commands/test_init.py", "tests/cli/test_resolver_utils.py", "tests/utils/test_user_config_dispatch_delay.py"])` → **161** in total, per-file numbers as in the "After" column of `summary.md`.
2. File size: `mcp__mcp-workspace__check_file_size(max_lines=650)` → none of these is listed: `src/mcp_coder/utils/user_config.py`, `src/mcp_coder/utils/user_config_schema.py`, `src/mcp_coder/utils/user_config_template.py`, `tests/utils/test_user_config.py`, `tests/utils/test_user_config_template.py`, `tests/utils/test_user_config_schema.py`, `tests/config/test_toml_utils.py`. Other files over 650 are out of scope.
3. Compact diff: `mcp__mcp-workspace__git(command="diff", args=["main"])` → only moved blocks, imports, the two new module docstrings, the 11 patch targets and the two test docstrings from `summary.md`.
4. Full unit suite: `mcp__mcp-tools-py__run_pytest_check` with the unit filter only.
5. `mcp__mcp-tools-py__run_pylint_check`
6. `mcp__mcp-tools-py__run_vulture_check`
7. `mcp__mcp-tools-py__run_lint_imports_check`
8. `mcp__mcp-tools-py__run_tach_check`

If a check fails and the fix needs an edit outside the allowed edits in `summary.md`, write one line to `pr_info/.blocked.txt` and stop.

## Commit

`refactor(tests): move TestFormatTomlError to test_toml_utils`
