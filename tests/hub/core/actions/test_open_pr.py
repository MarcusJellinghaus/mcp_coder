"""Tests for hub.core.actions.open_pr: open the row's PR in the browser."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.actions import ACTIONS, open_pr
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.open_pr import OPEN_CI_RUN, OPEN_PR
from mcp_coder.hub.core.assess.pr_cell import CI_FAILING, PR_CELL, PrCell, PrFlag
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import make_registry, make_row, make_snapshot

PR_URL = "https://github.com/owner/repo/pull/518"


def _row(cell: PrCell | None) -> RowView:
    values: dict[str, object] = {} if cell is None else {PR_CELL.name: cell}
    return make_row(cells=CellMap(values))


def _ctx() -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("a"),
        snapshot=make_snapshot(),
        repo=None,
    )


def _patch_open(monkeypatch: pytest.MonkeyPatch, returns: bool) -> list[str]:
    calls: list[str] = []

    def fake_open(url: str) -> bool:
        calls.append(url)
        return returns

    monkeypatch.setattr(f"{open_pr.__name__}.webbrowser.open", fake_open)
    return calls


def test_applies_when_pr_cell_has_number() -> None:
    row = _row(PrCell(number=518, url=PR_URL))
    assert OPEN_PR.applies(row, None, make_snapshot()) is True


def test_applies_to_merged_cell_with_remembered_number() -> None:
    url = "https://github.com/owner/repo/pull/42"
    cell = PrCell(number=42, url=url, flags=(PrFlag("merged", "label"),))
    assert OPEN_PR.applies(_row(cell), None, make_snapshot()) is True


@pytest.mark.parametrize("text", ["CI failing", "merged"])
def test_does_not_apply_when_pr_cell_has_no_number(text: str) -> None:
    row = _row(PrCell(flags=(PrFlag(text, "source"),)))
    assert OPEN_PR.applies(row, None, make_snapshot()) is False


def test_does_not_apply_without_pr_cell() -> None:
    assert OPEN_PR.applies(_row(None), None, make_snapshot()) is False


def test_does_not_apply_without_row() -> None:
    assert OPEN_PR.applies(None, None, make_snapshot()) is False


def test_run_opens_pr_url(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_PR.run(_ctx(), _row(PrCell(number=518, url=PR_URL)))
    assert calls == [PR_URL]
    assert result == ActionResult(ok=True)


def test_run_browser_failure_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_open(monkeypatch, returns=False)
    result = OPEN_PR.run(_ctx(), _row(PrCell(number=518, url=PR_URL)))
    assert result.ok is False
    assert result.message == f"could not open {PR_URL}"


def test_run_without_pr_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_PR.run(_ctx(), _row(None))
    assert calls == []
    assert result == ActionResult(ok=False, message="no PR")


def test_open_pr_is_registered_row_action() -> None:
    assert OPEN_PR in ACTIONS
    assert OPEN_PR.id == "open_pr"
    assert OPEN_PR.label == "Open PR"
    assert OPEN_PR.order == 100
    assert OPEN_PR.scope == "row"
    assert OPEN_PR.busy_label is None


RUN_URL = "https://github.com/owner/repo/actions/runs/77"
FAILING = (PrFlag(CI_FAILING, "checks"),)


def _open_pr_cell(flags: tuple[PrFlag, ...] = FAILING) -> PrCell:
    return PrCell(number=518, url=PR_URL, head_sha="abc123", flags=flags)


def test_open_ci_run_applies_to_pr_with_failing_ci() -> None:
    assert OPEN_CI_RUN.applies(_row(_open_pr_cell()), None, make_snapshot()) is True


def test_open_ci_run_does_not_apply_without_failing_ci() -> None:
    cell = _open_pr_cell(flags=(PrFlag("CI passed", "checks"),))
    assert OPEN_CI_RUN.applies(_row(cell), None, make_snapshot()) is False


def test_open_ci_run_applies_to_branch_only_cell_with_run_url() -> None:
    cell = PrCell(flags=FAILING, ci_run_url=RUN_URL)
    assert OPEN_CI_RUN.applies(_row(cell), None, make_snapshot()) is True


def test_open_ci_run_does_not_apply_to_branch_only_cell_without_run_url() -> None:
    cell = PrCell(flags=FAILING)
    assert OPEN_CI_RUN.applies(_row(cell), None, make_snapshot()) is False


def test_open_ci_run_does_not_apply_without_pr_cell_or_row() -> None:
    assert OPEN_CI_RUN.applies(_row(None), None, make_snapshot()) is False
    assert OPEN_CI_RUN.applies(None, None, make_snapshot()) is False


def test_open_ci_run_opens_pr_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_CI_RUN.run(_ctx(), _row(_open_pr_cell()))
    assert calls == [f"{PR_URL}/checks"]
    assert result == ActionResult(ok=True)


def test_open_ci_run_opens_branch_run_url(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_CI_RUN.run(_ctx(), _row(PrCell(flags=FAILING, ci_run_url=RUN_URL)))
    assert calls == [RUN_URL]
    assert result == ActionResult(ok=True)


def test_open_ci_run_merged_pr_number_targets_run_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    merged_url = "https://github.com/owner/repo/pull/42"
    cell = PrCell(number=42, url=merged_url, flags=FAILING, ci_run_url=RUN_URL)
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_CI_RUN.run(_ctx(), _row(cell))
    assert calls == [RUN_URL]
    assert result == ActionResult(ok=True)


def test_open_ci_run_browser_failure_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_open(monkeypatch, returns=False)
    result = OPEN_CI_RUN.run(_ctx(), _row(_open_pr_cell()))
    assert result == ActionResult(ok=False, message=f"could not open {PR_URL}/checks")


def test_open_ci_run_without_target_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_CI_RUN.run(_ctx(), _row(None))
    assert calls == []
    assert result == ActionResult(ok=False, message="no failing CI run")


def test_open_ci_run_is_registered_row_action() -> None:
    assert OPEN_CI_RUN in ACTIONS
    assert ACTIONS.index(OPEN_CI_RUN) == ACTIONS.index(OPEN_PR) + 1
    assert OPEN_CI_RUN.id == "open_ci_run"
    assert OPEN_CI_RUN.label == "Open CI run"
    assert OPEN_CI_RUN.order == 105
    assert OPEN_CI_RUN.scope == "row"
