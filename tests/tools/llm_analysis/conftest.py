"""Test configuration for tools/llm_analysis: puts the tool folder on sys.path.

The scripts import their helpers by bare name (``_llm_timing_common``,
``_jenkins_join``, ``_sources``), so the tests load them the same way.
"""

import sys
from pathlib import Path

_TOOL_DIR = Path(__file__).resolve().parents[3] / "tools" / "llm_analysis"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))
