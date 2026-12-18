"""Tests for the shared repo-alerts summary."""

from datetime import UTC, datetime

from mcp_coder.mcp_workspace_github import RepoAlertItem, RepoAlertKind, RepoAlerts
from mcp_coder.workflows.pr_health.repo_alerts import (
    SEVERITY_ORDER,
    alerts_line,
    parse_fetched_at,
    severity_rank,
    summarize,
    unreadable_line,
)


def _kind(
    count: int = 0,
    severity_counts: dict[str, int] | None = None,
    *,
    truncated: bool = False,
    unavailable: str | None = None,
    items: list[RepoAlertItem] | None = None,
) -> RepoAlertKind:
    return {
        "count": count,
        "truncated": truncated,
        "items": items or [],
        "unavailable": unavailable,
        "severity_counts": severity_counts or {},
    }


def _alerts(
    dependabot: RepoAlertKind | None = None,
    secret_scanning: RepoAlertKind | None = None,
    code_scanning: RepoAlertKind | None = None,
    fetched_at: str = "2026-12-18T10:00:00+00:00",
) -> RepoAlerts:
    return {
        "dependabot": dependabot or _kind(),
        "secret_scanning": secret_scanning or _kind(),
        "code_scanning": code_scanning or _kind(),
        "fetched_at": fetched_at,
    }


def _item(severity: str | None) -> RepoAlertItem:
    return {"severity": severity, "title": "t", "url": "https://example.invalid/a"}


def test_high_severity_beyond_items_is_red() -> None:
    """A high alert counted only in severity_counts still makes the summary red."""
    dependabot = _kind(
        6,
        {"low": 5, "high": 1},
        items=[_item("low") for _ in range(5)],
    )
    summary = summarize(_alerts(dependabot=dependabot))
    assert summary.red
    assert summary.worst_rank == SEVERITY_ORDER.index("high")
    assert "(1 high, 5 low)" in alerts_line(summary)
    assert alerts_line(summary) == "6 Dependabot (1 high, 5 low)"


def test_critical_is_red() -> None:
    """A critical alert makes the summary red."""
    summary = summarize(_alerts(dependabot=_kind(1, {"critical": 1})))
    assert summary.red
    assert summary.worst_rank == 0


def test_medium_only_is_not_red() -> None:
    """Medium alerts alone are yellow, not red."""
    summary = summarize(_alerts(dependabot=_kind(2, {"medium": 2})))
    assert not summary.red
    assert summary.total == 2
    assert alerts_line(summary) == "2 Dependabot (2 medium)"


def test_code_scanning_note_warning_error_not_red() -> None:
    """Code-scanning error / warning / note severities are not red."""
    code = _kind(6, {"note": 1, "warning": 2, "error": 3})
    summary = summarize(_alerts(code_scanning=code))
    assert not summary.red
    assert summary.worst_rank == SEVERITY_ORDER.index("error")
    assert alerts_line(summary) == "6 code scanning (3 error, 2 warning, 1 note)"


def test_secret_alert_is_red_with_rank_zero() -> None:
    """One secret alert is red, ranks worst and has no severity part."""
    summary = summarize(_alerts(secret_scanning=_kind(1)))
    assert summary.red
    assert summary.worst_rank == 0
    assert alerts_line(summary) == "1 secret"


def test_line_lists_kinds_with_alerts_only() -> None:
    """Kinds with count 0 are left out of the line."""
    summary = summarize(
        _alerts(dependabot=_kind(2, {"high": 1, "low": 1}), secret_scanning=_kind(1))
    )
    assert alerts_line(summary) == "2 Dependabot (1 high, 1 low), 1 secret"
    assert summary.total == 3


def test_no_alerts() -> None:
    """No alerts → empty line, not red, worst rank past the end."""
    summary = summarize(_alerts())
    assert alerts_line(summary) == ""
    assert not summary.red
    assert summary.total == 0
    assert summary.worst_rank == len(SEVERITY_ORDER)
    assert summary.total_text == "0"
    assert unreadable_line(summary) == ""


def test_truncated_kind_shows_plus() -> None:
    """A truncated kind shows 100+ and makes the total end with +."""
    summary = summarize(
        _alerts(
            dependabot=_kind(100, {"low": 100}, truncated=True),
            secret_scanning=_kind(1),
        )
    )
    assert summary.truncated
    assert summary.kinds[0].count_text == "100+"
    assert summary.kinds[1].count_text == "1"
    assert summary.total_text == "101+"
    assert alerts_line(summary).startswith("100+ Dependabot")


def test_unavailable_kind_is_unreadable_not_zero() -> None:
    """An unavailable kind is reported unreadable and never shown as 0."""
    summary = summarize(
        _alerts(
            dependabot=_kind(1, {"medium": 1}),
            secret_scanning=_kind(unavailable="403: Resource not accessible"),
        )
    )
    assert summary.unreadable == {"secret_scanning": "403: Resource not accessible"}
    assert summary.total == 1
    assert "secret" not in alerts_line(summary)
    assert not summary.red
    assert unreadable_line(summary) == (
        "not readable: secret (403: Resource not accessible)"
    )


def test_unreadable_line_lists_several_kinds() -> None:
    """Several unreadable kinds are joined in kind order."""
    summary = summarize(
        _alerts(
            dependabot=_kind(unavailable="404: Not Found"),
            code_scanning=_kind(unavailable="403: Forbidden"),
        )
    )
    assert unreadable_line(summary) == (
        "not readable: Dependabot (404: Not Found), code scanning (403: Forbidden)"
    )


def test_missing_severity_counts_tolerated() -> None:
    """A kind without severity_counts is read as an empty mapping."""
    kind = _kind(1)
    del kind["severity_counts"]  # type: ignore[misc]
    summary = summarize(_alerts(dependabot=kind))
    assert summary.kinds[0].severity_counts == {}
    assert alerts_line(summary) == "1 Dependabot"


def test_signature_ignores_fetched_at_and_items() -> None:
    """fetched_at and items do not change the signature."""
    base = summarize(_alerts(dependabot=_kind(1, {"high": 1})))
    other = summarize(
        _alerts(
            dependabot=_kind(1, {"high": 1}, items=[_item("high")]),
            fetched_at="2027-01-01T00:00:00+00:00",
        )
    )
    assert base.signature == other.signature


def test_signature_changes_with_content() -> None:
    """Count, severity counts, truncation and readability change the signature."""
    base = summarize(_alerts(dependabot=_kind(1, {"high": 1}))).signature
    variants = [
        _alerts(dependabot=_kind(2, {"high": 1})),
        _alerts(dependabot=_kind(1, {"low": 1})),
        _alerts(dependabot=_kind(1, {"high": 1}, truncated=True)),
        _alerts(
            dependabot=_kind(1, {"high": 1}),
            code_scanning=_kind(unavailable="403: Forbidden"),
        ),
    ]
    signatures = {summarize(v).signature for v in variants}
    assert base not in signatures
    assert len(signatures) == len(variants)


def test_signature_independent_of_severity_key_order() -> None:
    """The same severity counts in another order give the same signature."""
    first = summarize(_alerts(dependabot=_kind(2, {"high": 1, "low": 1})))
    second = summarize(_alerts(dependabot=_kind(2, {"low": 1, "high": 1})))
    assert first.signature == second.signature


def test_severity_rank_unknown_and_none_sort_last() -> None:
    """Known severities rank by SEVERITY_ORDER; unknown and None sort last."""
    assert severity_rank("critical") == 0
    assert severity_rank("high") < severity_rank("medium") < severity_rank("note")
    assert severity_rank("bogus") == len(SEVERITY_ORDER)
    assert severity_rank(None) == len(SEVERITY_ORDER)


def test_parse_fetched_at() -> None:
    """ISO text parses; garbage gives None."""
    parsed = parse_fetched_at("2026-12-18T10:00:00+00:00")
    assert parsed == datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    assert parse_fetched_at("not a date") is None
