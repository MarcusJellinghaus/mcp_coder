"""The /issue_approve skill's promotion table must mirror labels.json.

The skill runs in repos without mcp-coder's labels.json, so it carries its
own copy of the targets and of the ignore_status label names; these tests keep
them equal to get_promotions() and get_ignore_status_label_names().
"""

import re
from pathlib import Path

from mcp_coder.config.label_config import (
    get_ignore_status_label_names,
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


def test_ignore_status_names_equal_labels_json() -> None:
    """The step-3 refusal names exactly the ignore_status labels of labels.json."""
    line = next(
        line
        for line in SKILL.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("- Issue carries")
    )
    names = re.findall(r"`([^`]+)`", line)
    expected = get_ignore_status_label_names(
        load_labels_config(get_labels_config_path())
    )
    assert set(names) == set(expected)
