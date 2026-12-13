"""Tests for hub.core.sources.pr_health_rules: ``is_final``."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.sources.pr_health_rules import is_final
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.core.sources.test_pr_health import FINAL_VARIANTS, NON_FINAL


@pytest.mark.parametrize("health", NON_FINAL.values(), ids=NON_FINAL.keys())
def test_is_final_false(health: PrHealth) -> None:
    assert is_final(health) is False


@pytest.mark.parametrize("health", FINAL_VARIANTS.values(), ids=FINAL_VARIANTS.keys())
def test_is_final_true(health: PrHealth) -> None:
    assert is_final(health) is True
