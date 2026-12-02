"""Test configuration for tools/mlflow tests: puts ``tools/mlflow`` on sys.path.

The scripts import their helpers by bare name (``_mlflow_reader``,
``_mlflow_trace``, ``_permission_common``), so the tests load them the same way.
"""

import sys
from pathlib import Path

_TOOL_DIR = Path(__file__).resolve().parents[3] / "tools" / "mlflow"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))
