"""Shared rule-building helper for the iCoder permission resolver tests."""

from __future__ import annotations

from mcp_coder.icoder.permissions import Matcher, Policy, Rule


def _rule(
    server: str,
    tool: str,
    policy: Policy,
    layer: str,
    *,
    origin: Rule | None = None,
) -> Rule:
    """Build a Rule from a concrete/wildcard server+tool and a policy."""
    return Rule(
        matcher=Matcher(server=server, tool=tool, origin=origin),
        policy=policy,
        layer=layer,
    )
