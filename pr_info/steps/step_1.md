# Step 1 — Move `install()` to `install/_runner.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Move `install()` and its logger out of `src/mcp_coder/install/__init__.py` into a new
> `src/mcp_coder/install/_runner.py`, keep `install/__init__.py` as a facade, switch
> `install/project_setup.py` to direct imports, and update the stale `patch(...)`
> targets in the tests. Do the move by hand (a move tool may rewrite callers to the
> definition site). Tests first, then code. One commit.

## WHERE

- New: `src/mcp_coder/install/_runner.py`
- Modify: `src/mcp_coder/install/__init__.py`, `src/mcp_coder/install/project_setup.py`
- Modify (patch target strings only):
  - `tests/install/test_install_phases.py` (lines ~79, 306, 315, 338, 401, 403)
  - `tests/install/test_install_post_checks.py` (lines ~348, 355 — f-string inside the
    loop over phase names, 356)
  - `tests/cli/commands/test_install.py` (line ~174)

## TDD order

1. Replace every `"mcp_coder.install.<name>"` patch target (`ensure_system_uv`, `run`,
   `phase_*`) with `"mcp_coder.install._runner.<name>"`, including
   `f"mcp_coder.install.{name}"` → `f"mcp_coder.install._runner.{name}"`.
   Run the changed test files → they fail (module `_runner` does not exist).
2. Implement below → they pass.

Do not change any other test line. Imports such as
`from mcp_coder.install import InstallConfig, _env, _phases, install` stay as they are.

## WHAT

`install/_runner.py`:

```python
"""Run the install phases for a resolved configuration.

Install sources: ``--source git`` (default) ... ``uv pip install -e . --no-deps``.
"""  # paragraph moved verbatim from install/__init__.py

from __future__ import annotations

import logging

from ..utils.log_utils import OUTPUT
from ._env import UV_TRANSIENT_SIGNATURES, InstallConfig, ensure_system_uv, exe, run, venv_bin
from ._phases import (
    phase_bootstrap_pip_uv, phase_install_main, phase_overrides,
    phase_post_install_checks, phase_report_versions, phase_venv,
)

logger = logging.getLogger(__name__)

def install(config: InstallConfig) -> None: ...  # body and docstring unchanged
```

`install/__init__.py` after the step:

```python
"""<existing docstring minus the "Install sources: ..." paragraph>"""

from __future__ import annotations

from ._env import InstallConfig
from ._runner import install

__all__ = ["InstallConfig", "install"]
```

`install/project_setup.py`: replace `from . import InstallConfig, install` with

```python
from ._env import InstallConfig
from ._runner import install
```

## HOW

- `_runner.py` imports `run`, `ensure_system_uv` and the `phase_*` functions **by name**
  so the new patch targets `mcp_coder.install._runner.<name>` resolve.
- `install/__init__.py` must not import `ensure_system_uv`, `phase_*`, `run`, `logging`
  or `OUTPUT`; stale `mcp_coder.install.<name>` patch targets must raise
  `AttributeError`.
- `project_setup.py` imports by name (tests patch
  `mcp_coder.install.project_setup.install` / `.InstallConfig`).
- Logger name becomes `mcp_coder.install._runner`; the `caplog` fixtures on
  `mcp_coder.install` still capture it. No test change for that.

## ALGORITHM

None — code is moved unchanged.

## DATA

No new data structures. Public API of `mcp_coder.install` unchanged: `InstallConfig`,
`install`.

## Done when

- `install()` and `logger` live in `_runner.py`; `install/__init__.py` holds only the
  docstring, two imports and `__all__`.
- The project's checks pass (including the architecture checks, since imports changed).
