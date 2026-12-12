# Step 2 — Split `tests/workflows/vscodeclaude/test_detection.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`).
> This is a pure move of whole top-level blocks by hand. Copy every moved block verbatim and in original relative order, changing nothing inside it.
> Allowed edits: import lines and the module docstrings given below.
> Produce exactly one commit.

## Precondition

Re-read `tests/workflows/vscodeclaude/test_detection.py` and collect it (`--collect-only -q`).
If it does not collect exactly 43 tests, or the classes named below are missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `tests/workflows/vscodeclaude/test_detection_title.py`
- Create `tests/workflows/vscodeclaude/test_detection_grace.py`
- Modify `tests/workflows/vscodeclaude/test_detection.py`

Helpers stay in `tests/workflows/vscodeclaude/_detection_helpers.py`, unchanged.

## WHAT (blocks to move; line numbers as of planning, re-check)

1. To `test_detection_title.py`, in this order:
   - `class TestGatherSignalsTitle` (~L41–155)
   - `_TITLE_38` and `_OTHER_TITLE` (~L597–598). They must stay above the next class because its `parametrize` reads them at import time.
   - `class TestGatherSignalsTitleAuthoritative` (~L601–695)
2. To `test_detection_grace.py`, in this order:
   - `class TestGatherSignalsGrace`, `class TestGatherSignalsRestartGrace`, `class TestGatherSignalsInactiveSeconds` (~L319–528)
   - `class TestLaunchGraceEnd` (~L698–717). Keep its own `self._session` method. It sits beside the module-level `_session` helper that the other grace classes use.
3. Stays in `test_detection.py`: `TestGatherSignalsToVerdict`, `TestGatherSignalsIndependence`, `TestGatherSignalsDirectoryEmpty`, `TestCaptureDetectionSnapshot`.

## HOW (imports)

`test_detection_title.py`:
```python
import logging
from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import assess_liveness
from mcp_coder.workflows.vscodeclaude.detection import gather_signals
from mcp_coder.workflows.vscodeclaude.types import LivenessRule, LivenessVerdict
from tests.workflows.vscodeclaude._detection_helpers import (
    DETECTION,
    _force_windows,
    _session,
    _snapshot,
    _stub_pid_alive,
)
```

`test_detection_grace.py`:
```python
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.detection import (
    LAUNCH_GRACE_SECONDS,
    gather_signals,
    launch_grace_end,
)
from tests.workflows.vscodeclaude._detection_helpers import (
    _force_windows,
    _session,
    _snapshot,
    _stub_pid_alive,
)
```

`test_detection.py`: drop `logging`, `LAUNCH_GRACE_SECONDS` and `launch_grace_end`. Keep `UTC, datetime, timedelta`, `Path`, `MagicMock`, `pytest`, `assess_liveness`, `capture_detection_snapshot`, `clear_vscode_window_cache`, `gather_signals`, `LivenessRule`, `LivenessVerdict` and the five helper imports.

## Docstrings

`test_detection.py`: keep the docstring and remove only the first bullet (title-positive …). The `directory_empty` / `within_grace` bullet stays, because `TestGatherSignalsToVerdict` still asserts `within_grace`.

`test_detection_title.py`:
```
"""Tests for the title signals of ``gather_signals`` (IO/Windows boundary).

Every test mocks the detection helpers, so no real VSCode is required.

- title-positive is authoritative and independent of cmdline (the #38 restore
  case): a window title hit yields ``title_match=True`` even with no cmdline
  reference and no live PID.
"""
```

`test_detection_grace.py`:
```
"""Tests for the age / grace signals of ``gather_signals`` and ``launch_grace_end``.

Every ``gather_signals`` test mocks the detection helpers, so no real VSCode is
required. ``within_grace`` is computed here as a plain bool.
"""
```

## ALGORITHM

```
read test_detection.py; record collect-only count (43)
write test_detection_title.py = docstring + imports + Title class + 2 constants + TitleAuthoritative class
write test_detection_grace.py = docstring + imports + 3 grace classes + TestLaunchGraceEnd
delete the moved blocks from test_detection.py; trim its imports and docstring
verify counts 12 + 16 + 15 == 43, sizes < 650, checks green; commit
```

## DATA / verification

- Collect-only: `test_detection.py` 12, `test_detection_title.py` 16, `test_detection_grace.py` 15 (sum 43).
- `check_file_size(max_lines=650)` reports none of the three files.
- Run the project's checks for the changed test files.

Commit message: `test(vscodeclaude): split test_detection into title and grace files`
