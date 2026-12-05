"""The /issue_approve skill's promotion table must mirror labels.json.

The skill runs in repos without mcp-coder's labels.json, so it carries its
own copy of the targets; this test keeps that copy equal to get_promotions().
"""

import re
from pathlib import Path

from mcp_coder.config.label_config import (
    get_labels_config_path,
    get_promotions,
    load_labels_config,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL = REPO_ROOT / ".claude" / "skills" / "issue_approve" / "SKILL.md"
_HEADER = "| current | next | next when blocked |"
_ROW_RE = re.compile(
    r"^\s*\| `([^`]+)` \| `([^`]+)` \| (?:`([^`]+)`|—) \|\s*$", re.MULTILINE
)


def test_header_present() -> None:
    """The step-3 table carries the three-column header."""
    assert _HEADER in SKILL.read_text(encoding="utf-8")


def test_table_equals_labels_json() -> None:
    """Every table row equals one promotion of the bundled labels.json."""
    rows = [
        (current, nxt, blocked or None)
        for current, nxt, blocked in _ROW_RE.findall(SKILL.read_text(encoding="utf-8"))
    ]
    expected = get_promotions(load_labels_config(get_labels_config_path()))
    assert sorted(rows, key=str) == sorted(expected, key=str)
