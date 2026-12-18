"""Tests for hub.core.footer.repo_alerts: the ``🛡 N alerts in M repos`` segment."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.footer.base import hhmm
from mcp_coder.hub.core.footer.repo_alerts import (
    MAX_TOOLTIP_REPOS,
    REPO_ALERTS_SEGMENT,
    render_repo_alerts,
)
from mcp_coder.hub.core.model import (
    Attention,
    Fact,
    FooterItem,
    HubSnapshot,
    PartKey,
    RepoName,
    RepoState,
)
from mcp_coder.hub.core.sources.repo_alerts import REPO_ALERTS, RepoAlertsEntry
from mcp_coder.mcp_workspace_github import RepoAlertItem, RepoAlertKind, RepoAlerts
from mcp_coder.workflows.pr_health.repo_alerts import parse_fetched_at
from tests.hub.builders import NOW, make_snapshot

FETCHED_AT = "2026-12-18T10:00:00+00:00"
EARLIER_AT = "2026-12-18T08:30:00+00:00"


def _item(severity: str | None) -> RepoAlertItem:
    return {"severity": severity, "title": "alert", "url": ""}


def _kind(
    severities: dict[str, int] | None = None,
    *,
    count: int | None = None,
    items: list[str | None] | None = None,
    truncated: bool = False,
    unavailable: str | None = None,
) -> RepoAlertKind:
    counts = severities or {}
    return {
        "count": sum(counts.values()) if count is None else count,
        "truncated": truncated,
        "items": [_item(severity) for severity in items or []],
        "unavailable": unavailable,
        "severity_counts": counts,
    }


def _alerts(
    dependabot: RepoAlertKind | None = None,
    secret_scanning: RepoAlertKind | None = None,
    code_scanning: RepoAlertKind | None = None,
    fetched_at: str = FETCHED_AT,
) -> RepoAlerts:
    return {
        "dependabot": dependabot or _kind(),
        "secret_scanning": secret_scanning or _kind(),
        "code_scanning": code_scanning or _kind(),
        "fetched_at": fetched_at,
    }


def _snapshot(
    entries: dict[str, RepoAlertsEntry], shown: tuple[str, ...] | None = None
) -> HubSnapshot:
    names = tuple(entries) if shown is None else shown
    facts: dict[PartKey[Any], Fact[Any]] = {
        REPO_ALERTS: Fact({RepoName(n): e for n, e in entries.items()}, NOW)
    }
    return make_snapshot(
        global_facts=facts, repos={RepoName(n): RepoState() for n in names}
    )


def _render(**alerts: RepoAlerts) -> FooterItem:
    item = render_repo_alerts(
        _snapshot({name: RepoAlertsEntry(a) for name, a in alerts.items()})
    )
    assert item is not None
    return item


def _checked(text: str) -> str:
    when = parse_fetched_at(text)
    assert when is not None
    return f"checked {hhmm(when)}"


def _tooltip(item: FooterItem) -> list[str]:
    assert item.tooltip is not None
    return item.tooltip.split("\n")


def test_dependabot_high_is_red_with_severity_line() -> None:
    item = _render(repo=_alerts(dependabot=_kind({"high": 1, "low": 1})))
    assert item == FooterItem(
        "🛡 2 alerts in 1 repo",
        "\n".join(
            [
                "repo: 2 Dependabot (1 high, 1 low)",
                _checked(FETCHED_AT),
                "click for the list",
            ]
        ),
        Attention.RED,
    )


def test_tooltip_line_names_only_the_counted_severity() -> None:
    item = _render(repo=_alerts(dependabot=_kind({"high": 1}, count=2)))
    assert _tooltip(item)[0] == "repo: 2 Dependabot (1 high)"


def test_only_medium_is_yellow() -> None:
    item = _render(repo=_alerts(dependabot=_kind({"medium": 3})))
    assert item.attention is Attention.YELLOW
    assert item.text == "🛡 3 alerts in 1 repo"


def test_code_scanning_note_only_is_yellow() -> None:
    item = _render(repo=_alerts(code_scanning=_kind({"note": 1})))
    assert item.attention is Attention.YELLOW
    assert item.text == "🛡 1 alert in 1 repo"
    assert _tooltip(item)[0] == "repo: 1 code scanning (1 note)"


def test_high_beyond_the_stored_items_still_red() -> None:
    kind = _kind({"medium": 5, "high": 1}, items=["medium"] * 5)
    item = _render(repo=_alerts(dependabot=kind))
    assert item.attention is Attention.RED
    assert "(1 high, 5 medium)" in _tooltip(item)[0]


def test_any_secret_is_red() -> None:
    item = _render(repo=_alerts(secret_scanning=_kind(count=1)))
    assert item.attention is Attention.RED
    assert _tooltip(item)[0] == "repo: 1 secret"


def test_no_fact_or_no_alerts_hides_the_segment() -> None:
    assert render_repo_alerts(make_snapshot()) is None
    assert render_repo_alerts(_snapshot({})) is None
    assert render_repo_alerts(_snapshot({"repo": RepoAlertsEntry(_alerts())})) is None


def test_never_read_repo_hides_the_segment() -> None:
    entries = {"repo": RepoAlertsEntry(None, error="boom")}
    assert render_repo_alerts(_snapshot(entries)) is None


def test_unreadable_kind_without_alerts_hides_the_segment() -> None:
    alerts = _alerts(secret_scanning=_kind(unavailable="403: no access"))
    assert render_repo_alerts(_snapshot({"repo": RepoAlertsEntry(alerts)})) is None


def test_unreadable_kind_is_noted_without_changing_colour() -> None:
    item = _render(
        repo=_alerts(
            dependabot=_kind({"medium": 1}),
            secret_scanning=_kind(unavailable="403: no access"),
        )
    )
    assert item.attention is Attention.YELLOW
    assert _tooltip(item)[0] == (
        "repo: 1 Dependabot (1 medium); not readable: secret (403: no access)"
    )


def test_unreadable_only_repo_is_listed_next_to_repos_with_alerts() -> None:
    item = _render(
        a=_alerts(dependabot=_kind({"low": 1})),
        b=_alerts(code_scanning=_kind(unavailable="403: off")),
    )
    assert item.text == "🛡 1 alert in 1 repo"
    assert _tooltip(item)[:2] == [
        "a: 1 Dependabot (1 low)",
        "b: not readable: code scanning (403: off)",
    ]


def test_truncated_kind_gives_plus_in_total() -> None:
    item = _render(
        a=_alerts(dependabot=_kind({"low": 100}, truncated=True)),
        b=_alerts(dependabot=_kind({"low": 1})),
    )
    assert item.text == "🛡 101+ alerts in 2 repos"
    assert _tooltip(item)[0] == "a: 100+ Dependabot (100 low)"


def test_twelve_repos_list_ten_worst_first_then_more_line() -> None:
    alerts = {f"r{n:02}": _alerts(dependabot=_kind({"low": n + 1})) for n in range(11)}
    alerts["worst"] = _alerts(dependabot=_kind({"critical": 1}))
    item = _render(**alerts)
    lines = _tooltip(item)
    assert item.attention is Attention.RED
    assert item.text == "🛡 67 alerts in 12 repos"
    assert len(lines) == MAX_TOOLTIP_REPOS + 3
    assert lines[0] == "worst: 1 Dependabot (1 critical)"
    assert lines[1].startswith("r10: 11 Dependabot")
    assert lines[MAX_TOOLTIP_REPOS] == "+ 2 more repos"


def test_red_repos_sort_before_worse_ranked_yellow_ones() -> None:
    item = _render(
        a=_alerts(dependabot=_kind({"medium": 9})),
        b=_alerts(secret_scanning=_kind(count=1)),
        c=_alerts(dependabot=_kind({"high": 1})),
    )
    assert [line.split(":")[0] for line in _tooltip(item)[:3]] == ["b", "c", "a"]


def test_checked_uses_the_oldest_fetched_at_and_click_line_last() -> None:
    item = _render(
        a=_alerts(dependabot=_kind({"low": 1})),
        b=_alerts(dependabot=_kind({"low": 1}), fetched_at=EARLIER_AT),
    )
    lines = _tooltip(item)
    assert lines[-2] == _checked(EARLIER_AT)
    assert lines[-1] == "click for the list"


def test_hidden_repo_is_ignored() -> None:
    entries = {
        "shown": RepoAlertsEntry(_alerts(dependabot=_kind({"low": 1}))),
        "hidden": RepoAlertsEntry(_alerts(secret_scanning=_kind(count=4))),
    }
    item = render_repo_alerts(_snapshot(entries, shown=("shown",)))
    assert item is not None
    assert item.text == "🛡 1 alert in 1 repo"
    assert item.attention is Attention.YELLOW
    assert "hidden" not in (item.tooltip or "")


def test_segment_is_left_order_33_with_the_dialog_action() -> None:
    assert REPO_ALERTS_SEGMENT.id == "repo_alerts"
    assert REPO_ALERTS_SEGMENT.order == 33
    assert REPO_ALERTS_SEGMENT.zone == "left"
    assert REPO_ALERTS_SEGMENT.action == "security_alerts_dialog"
    assert REPO_ALERTS_SEGMENT.render is render_repo_alerts
