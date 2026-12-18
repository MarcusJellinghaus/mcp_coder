"""Tests for hub.core.actions.security_alerts: the Security alerts dialog input."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.extra_labels import EXTRA_LABELS_DIALOG
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.actions.security_alerts import (
    SECURITY_ALERTS_DIALOG,
    AlertRow,
    SecurityAlertsPayload,
    repo_rows,
    security_alerts_payload,
)
from mcp_coder.hub.core.footer.base import hhmm
from mcp_coder.hub.core.model import Fact, PartKey, RepoName, RepoState
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.repo_alerts import (
    ACTION_ID,
    REPO_ALERTS,
    RepoAlertsEntry,
)
from mcp_coder.mcp_workspace_github import RepoAlertItem, RepoAlertKind, RepoAlerts
from mcp_coder.workflows.pr_health.repo_alerts import parse_fetched_at
from tests.hub.builders import NOW, make_registry, make_snapshot

BASE = "https://github.com/owner/repo"
FETCHED_AT = "2026-12-18T10:00:00+00:00"


def _item(n: int, severity: str | None = "high") -> RepoAlertItem:
    return {"severity": severity, "title": f"alert {n}", "url": f"{BASE}/a/{n}"}


def _kind(
    count: int = 0,
    *,
    items: int | None = None,
    truncated: bool = False,
    unavailable: str | None = None,
) -> RepoAlertKind:
    shown = count if items is None else items
    return {
        "count": count,
        "truncated": truncated,
        "items": [_item(n) for n in range(shown)],
        "unavailable": unavailable,
        "severity_counts": {"high": count} if count else {},
    }


def _alerts(
    dependabot: RepoAlertKind | None = None,
    secret_scanning: RepoAlertKind | None = None,
    code_scanning: RepoAlertKind | None = None,
) -> RepoAlerts:
    return {
        "dependabot": dependabot or _kind(),
        "secret_scanning": secret_scanning or _kind(),
        "code_scanning": code_scanning or _kind(),
        "fetched_at": FETCHED_AT,
    }


def _checked() -> str:
    when = parse_fetched_at(FETCHED_AT)
    assert when is not None
    return f"repo (checked {hhmm(when)})"


def _titles(rows: list[AlertRow]) -> list[str]:
    return [row.title for row in rows]


def test_more_row_links_the_security_tab() -> None:
    entry = RepoAlertsEntry(_alerts(dependabot=_kind(8, items=5)))
    rows = repo_rows("repo", BASE, entry)
    assert _titles(rows) == [f"alert {n}" for n in range(5)] + ["+3 more"]
    assert all(row.kind == "Dependabot" for row in rows)
    assert rows[0].severity == "high"
    assert rows[0].url == f"{BASE}/a/0"
    assert rows[-1].url == f"{BASE}/security/dependabot"
    assert rows[-1].severity == ""
    assert f"{BASE}/security/dependabot" in rows[-1].tooltip


def test_tab_paths_per_kind() -> None:
    entry = RepoAlertsEntry(
        _alerts(secret_scanning=_kind(6, items=5), code_scanning=_kind(7, items=5))
    )
    urls = [row.url for row in repo_rows("repo", BASE, entry) if "more" in row.title]
    assert urls == [
        f"{BASE}/security/secret-scanning",
        f"{BASE}/security/code-scanning",
    ]


def test_truncated_kind_more_row_ends_with_plus() -> None:
    entry = RepoAlertsEntry(_alerts(dependabot=_kind(100, items=5, truncated=True)))
    assert repo_rows("repo", BASE, entry)[-1].title == "+95+ more"


def test_unavailable_kind_is_one_not_readable_row() -> None:
    entry = RepoAlertsEntry(_alerts(secret_scanning=_kind(unavailable="403: no")))
    rows = repo_rows("repo", BASE, entry)
    assert rows == [
        AlertRow(
            repo=_checked(),
            kind="secret",
            severity="",
            title="not readable: 403: no",
            url="",
            tooltip="not readable: 403: no",
        )
    ]


def test_zero_alerts_and_dependabot_off_gives_not_readable_row_only() -> None:
    entry = RepoAlertsEntry(_alerts(dependabot=_kind(unavailable="403: disabled")))
    rows = repo_rows("repo", BASE, entry)
    assert [(row.kind, row.title) for row in rows] == [
        ("Dependabot", "not readable: 403: disabled")
    ]


def test_entry_error_keeps_alert_rows_and_adds_refresh_failed_row() -> None:
    entry = RepoAlertsEntry(_alerts(dependabot=_kind(1)), error="boom")
    rows = repo_rows("repo", BASE, entry)
    assert _titles(rows) == ["refresh failed: boom", "alert 0"]
    assert rows[0].kind == ""


def test_entry_never_read_gives_only_refresh_failed_row() -> None:
    rows = repo_rows("repo", BASE, RepoAlertsEntry(None, error="boom"))
    assert rows == [
        AlertRow(
            repo="repo",
            kind="",
            severity="",
            title="refresh failed: boom",
            url="",
            tooltip="refresh failed: boom",
        )
    ]


def test_item_without_severity_or_url() -> None:
    kind = _kind(1)
    kind["items"] = [{"severity": None, "title": "leak", "url": ""}]
    rows = repo_rows("repo", BASE, RepoAlertsEntry(_alerts(secret_scanning=kind)))
    assert rows[0].severity == ""
    assert rows[0].url == ""
    assert rows[0].tooltip == "leak"


def _ctx(facts: dict[PartKey[Any], Fact[Any]], shown: tuple[str, ...]) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo", "hidden"),
        snapshot=make_snapshot(
            global_facts=facts,
            repos={RepoName(name): RepoState() for name in shown},
        ),
        repo=None,
    )


def test_payload_lists_shown_repos_with_their_checked_time() -> None:
    entries = {
        RepoName("repo"): RepoAlertsEntry(_alerts(dependabot=_kind(1))),
        RepoName("hidden"): RepoAlertsEntry(_alerts(dependabot=_kind(2))),
    }
    ctx = _ctx({REPO_ALERTS: Fact(entries, NOW, error="rate limited")}, ("repo",))
    payload = security_alerts_payload(ctx.snapshot, ctx.registry)
    assert [row.repo for row in payload.rows] == [_checked()]
    assert payload.rows[0].url == f"{BASE}/a/0"
    assert payload.refresh_error == "rate limited"
    assert payload.not_read is False


def test_no_fact_gives_ok_result_marked_not_read() -> None:
    result = SECURITY_ALERTS_DIALOG.run(_ctx({}, ("repo",)), None)
    assert result == ActionResult(
        ok=True,
        payload=SecurityAlertsPayload(rows=(), refresh_error=None, not_read=True),
    )


def test_read_without_alerts_is_not_marked_not_read() -> None:
    entries = {RepoName("repo"): RepoAlertsEntry(_alerts())}
    ctx = _ctx({REPO_ALERTS: Fact(entries, NOW)}, ("repo",))
    payload = security_alerts_payload(ctx.snapshot, ctx.registry)
    assert payload == SecurityAlertsPayload(rows=(), refresh_error=None)
    assert payload.not_read is False


def test_security_alerts_dialog_is_registered_after_extra_labels() -> None:
    assert ACTIONS.index(SECURITY_ALERTS_DIALOG) == (
        ACTIONS.index(EXTRA_LABELS_DIALOG) + 1
    )
    assert ACTIONS[-2] is HISTORY
    assert SECURITY_ALERTS_DIALOG.id == ACTION_ID == "security_alerts_dialog"
    assert SECURITY_ALERTS_DIALOG.label == "Security alerts…"
    assert SECURITY_ALERTS_DIALOG.scope == "global"
    assert SECURITY_ALERTS_DIALOG.order == 66
    assert SECURITY_ALERTS_DIALOG.applies(None, None, make_snapshot()) is True
