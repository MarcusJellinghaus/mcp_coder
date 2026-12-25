"""Test configuration for tools/github_traffic: puts the tool folder on sys.path."""

import sys
from pathlib import Path

_TOOL_DIR = Path(__file__).resolve().parents[3] / "tools" / "github_traffic"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))
