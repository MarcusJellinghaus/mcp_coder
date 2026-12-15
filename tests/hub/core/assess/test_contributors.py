"""Tests for hub.core.assess: the ``CONTRIBUTORS`` registry."""

from __future__ import annotations

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.attention import AttentionContributor
from mcp_coder.hub.core.assess.awaiting_blocker import AwaitingBlockerContributor
from mcp_coder.hub.core.assess.epic import EpicContributor
from mcp_coder.hub.core.assess.hold import HoldContributor
from mcp_coder.hub.core.assess.interactive_session import (
    InteractiveSessionContributor,
)
from mcp_coder.hub.core.assess.jenkins_cell import JenkinsCellContributor
from mcp_coder.hub.core.assess.jenkins_mismatch import (
    JenkinsMismatchContributor,
)
from mcp_coder.hub.core.assess.kept_merged import KeptMergedContributor
from mcp_coder.hub.core.assess.next_action import (
    NextActionContributor,
)
from mcp_coder.hub.core.assess.pr_cell import PrCellContributor
from mcp_coder.hub.core.assess.priority import PriorityContributor
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.assess.tasks import TasksContributor
from mcp_coder.hub.core.assess.unowned import UnownedContributor
from mcp_coder.hub.core.assess.whose_turn import WhoseTurnContributor
from mcp_coder.hub.core.assess.work_order import WorkOrderContributor


def test_contributor_spec() -> None:
    assert [(c.name, c.order) for c in CONTRIBUTORS] == [
        ("status", 100),
        ("pr_cell", 110),
        ("attention", 120),
        ("tasks", 130),
        ("hold", 150),
        ("work_order", 165),
        ("unowned", 170),
        ("jenkins_cell", 150),
        ("jenkins_mismatch", 200),
        ("epic", 200),
        ("priority", 250),
        ("interactive_session", 310),
        ("awaiting_blocker", 320),
        ("next_action", 330),
        ("kept_merged", 300),
        ("whose_turn", 160),
    ]
    assert isinstance(CONTRIBUTORS[0], StatusContributor)
    assert isinstance(CONTRIBUTORS[1], PrCellContributor)
    assert isinstance(CONTRIBUTORS[2], AttentionContributor)
    assert isinstance(CONTRIBUTORS[3], TasksContributor)
    assert isinstance(CONTRIBUTORS[4], HoldContributor)
    assert isinstance(CONTRIBUTORS[5], WorkOrderContributor)
    assert isinstance(CONTRIBUTORS[6], UnownedContributor)
    assert isinstance(CONTRIBUTORS[7], JenkinsCellContributor)
    assert isinstance(CONTRIBUTORS[8], JenkinsMismatchContributor)
    assert isinstance(CONTRIBUTORS[9], EpicContributor)
    assert isinstance(CONTRIBUTORS[10], PriorityContributor)
    assert isinstance(CONTRIBUTORS[11], InteractiveSessionContributor)
    assert isinstance(CONTRIBUTORS[12], AwaitingBlockerContributor)
    assert isinstance(CONTRIBUTORS[13], NextActionContributor)
    assert isinstance(CONTRIBUTORS[14], KeptMergedContributor)
    assert isinstance(CONTRIBUTORS[15], WhoseTurnContributor)
    assert max(c.order for c in CONTRIBUTORS) == NextActionContributor.order
