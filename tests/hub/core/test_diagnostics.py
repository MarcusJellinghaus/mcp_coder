"""Tests of the diagnostics export: conversion, redaction, row details, builder."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple

from mcp_coder.config.label_config import Category, StatusInfo
from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell, PrFlag
from mcp_coder.hub.core.assess.work_order import WORK_ORDER, WorkOrderCell
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.diagnostics import (
    MAX_ITEMS,
    MAX_TEXT,
    NO_LOG_MATCHES_TEXT,
    NO_LOG_TEXT,
    build_diagnostics,
    clean,
    key_text,
    row_details_text,
    to_jsonable,
)
from mcp_coder.hub.core.groups import leaf
from mcp_coder.hub.core.log_buffer import LogLine
from mcp_coder.hub.core.model import (
    Attention,
    CellMap,
    Fact,
    GroupNode,
    HoldReason,
    HubSnapshot,
    LinkIndex,
    PartKey,
    RepoState,
    RowView,
    SourceState,
    WorkOrder,
)
from mcp_coder.hub.core.publish import STATUS_ROWS
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.cpu import CPU
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.hub.core.sources.log_growth import LogTail
from mcp_coder.hub.core.sources.open_prs import OPEN_PRS, OpenPrs, PrRowData
from mcp_coder.hub.core.stall_text import STALL_LOGGER
from mcp_coder.jenkins_operations.console_log import LogExcerpt, LogMatch
from mcp_coder.workflows.vscodeclaude.types import StatusRow
from tests.hub.builders import (
    NOW,
    make_issue,
    make_linked_issue,
    make_ref,
    make_row,
    make_snapshot,
)

SHA = "0123456789abcdef0123456789abcdef01234567"


class _Pair(NamedTuple):
    left: int
    right: str


@dataclass(frozen=True)
class _Holder:
    level: Attention
    levels: dict[str, Attention]


class _Opaque:
    def __str__(self) -> str:
        return "opaque!"


def _roundtrip(value: Any) -> Any:
    """Return ``value`` after ``json.dumps`` / ``json.loads``."""
    return json.loads(json.dumps(value))


def test_key_text() -> None:
    assert key_text(("o/r", 5)) == "o/r#5"


def test_enum_becomes_name() -> None:
    assert to_jsonable(Attention.RED) == "RED"
    holder = _Holder(Attention.YELLOW, {"a": Attention.RED})
    assert to_jsonable(holder) == {"level": "YELLOW", "levels": {"a": "RED"}}


def test_namedtuple_becomes_dict() -> None:
    assert to_jsonable(_Pair(1, "x")) == {"left": 1, "right": "x"}


def test_mapping_keys() -> None:
    assert to_jsonable({("o/r", 5): 1}) == {"o/r#5": 1}
    assert to_jsonable({PartKey[int]("cpu"): 1}) == {"cpu": 1}
    assert to_jsonable({3: "a"}) == {"3": "a"}


def test_frozenset_sorts_mixed_items() -> None:
    result = to_jsonable(frozenset({1, "a", ("x", 2)}))
    assert isinstance(result, list)
    assert sorted(map(str, result)) == sorted(["1", "a", "x#2"])
    assert len(result) == 3


class _Named(NamedTuple):
    repo: str
    number: int


def test_issue_key_tuple_becomes_text() -> None:
    assert to_jsonable([("o/r", 5)]) == ["o/r#5"]
    assert to_jsonable(("o/r", True)) == ["o/r", True]
    assert to_jsonable(_Named("o/r", 5)) == {"repo": "o/r", "number": 5}


def test_datetime_and_date_iso() -> None:
    stamp = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
    assert to_jsonable(stamp) == stamp.isoformat()
    assert to_jsonable(date(2026, 1, 2)) == "2026-01-02"


def test_nested_row_becomes_key_text() -> None:
    row = make_row(key=("o/r", 7))
    node = GroupNode(
        key=row.key, label="x", row=row, children=[leaf(row)], summary=None
    )
    result = to_jsonable(node)
    assert result["row"] == "o/r#7"
    assert [child["row"] for child in result["children"]] == ["o/r#7"]
    assert result["key"] == "o/r#7"


def test_dataclass_fields_and_scalars() -> None:
    cell = PrCell(number=3, head_sha=SHA, flags=(PrFlag("CI failing", "ci"),))
    result = to_jsonable(cell)
    assert result["number"] == 3
    assert result["head_sha"] == SHA
    assert result["flags"] == [{"text": "CI failing", "source": "ci", "label": ""}]
    assert to_jsonable(None) is None
    assert to_jsonable(True) is True
    assert to_jsonable(1.5) == 1.5


def test_arbitrary_object_becomes_str() -> None:
    assert to_jsonable(_Opaque()) == "opaque!"


def test_every_result_dumps() -> None:
    row = make_row(key=("o/r", 7), attention=Attention.RED)
    values: list[Any] = [
        Attention.RED,
        _Pair(1, "x"),
        {("o/r", 5): 1},
        {PartKey[int]("cpu"): 1},
        frozenset({1, "a", ("x", 2)}),
        datetime(2026, 1, 2, tzinfo=UTC),
        row,
        GroupNode(key=row.key, label="x", row=row, children=[leaf(row)], summary=None),
        _Opaque(),
        _Holder(Attention.NONE, {}),
    ]
    for value in values:
        json.dumps(to_jsonable(value))
    # A row reached through a non-row container field stays a key text only.
    assert _roundtrip(to_jsonable({"rows": [row]})) == {"rows": ["o/r#7"]}


@dataclass(frozen=True)
class _Config:
    api_token: str
    Password: dict[str, int]
    ok: int


class _Login(NamedTuple):
    user: str
    secret_value: int


def test_sensitive_field_names_are_redacted() -> None:
    config = _Config(api_token="x", Password={"a": 1}, ok=4)
    assert to_jsonable(config) == {"api_token": "***", "Password": "***", "ok": 4}
    assert to_jsonable(_Login("me", 3)) == {"user": "me", "secret_value": "***"}


def test_data_mapping_keys_are_not_redacted() -> None:
    state = RepoState(error="boom")
    repos = {"credential_helper": state, "owner/token-tool": state}
    result = clean(to_jsonable(repos))
    assert result["credential_helper"]["error"] == "boom"
    assert result["owner/token-tool"]["error"] == "boom"


def test_clean_scrubs_strings() -> None:
    assert clean({"note": "api_token=abc123"}) == {"note": "api_token=***"}


def test_clean_caps_text() -> None:
    result = clean("x" * (MAX_TEXT + 5))
    assert result == "x" * MAX_TEXT + "…(+5 chars)"
    assert clean("short") == "short"


def test_clean_caps_lists() -> None:
    result = clean(list(range(MAX_ITEMS + 3)))
    assert len(result) == MAX_ITEMS + 1
    assert result[-1] == "…and 3 more"
    assert result[:3] == [0, 1, 2]
    assert clean([1, 2]) == [1, 2]


def test_row_details_text_full() -> None:
    cell = PrCell(
        number=3,
        flags=(PrFlag("CI failing", "latest CI run: failure"), PrFlag("approved", "r")),
    )
    row = make_row(
        attention=Attention.RED,
        attention_reasons=("CI failing", "stale"),
        why=("no PR: branch not_found",),
        selected_by=("active", "favourites"),
        cells=CellMap({PR_CELL.name: cell}),
        held=True,
        hold_reasons=(HoldReason("label wait"),),
    )
    assert row_details_text(row).split("\n") == [
        "Attention: RED",
        "  CI failing",
        "  stale",
        "Why:",
        "  no PR: branch not_found",
        "Listed because: active, favourites",
        "PR flags:",
        "  CI failing: latest CI run: failure",
        "  approved: r",
        "Held:",
        "  label wait",
    ]


def test_row_details_text_plain() -> None:
    text = row_details_text(make_row())
    assert text.split("\n") == ["Attention: NONE", "Listed because: active"]
    assert "Why:" not in text
    assert "PR flags:" not in text
    assert "Held:" not in text


_ERROR = LogMatch("error", 123, "[10:00:00] ERROR: Unexpected exception in workflow")
_TOML = LogMatch("error", 126, "[10:00:00] TOML parse error: Cannot overwrite a value")


def _jenkins_row(
    excerpt: LogExcerpt | None, url: str = "https://jenkins/job/x/412/"
) -> RowView:
    cell = JenkinsCell(
        number=412,
        status="failure",
        url=url,
        waiting=False,
        running_minutes=None,
        step="implement",
        start=NOW,
        duration_ms=300_000,
        label="repo - #5 - implement",
        excerpt=excerpt,
    )
    return make_row(attention=Attention.RED, cells=CellMap({JENKINS_CELL.name: cell}))


def test_row_details_text_jenkins_log() -> None:
    row = _jenkins_row(LogExcerpt((_ERROR, _TOML), 2))
    assert row_details_text(row).split("\n") == [
        "Attention: RED",
        "Listed because: active",
        "Jenkins log (#412, failure):",
        "   123: [10:00:00] ERROR: Unexpected exception in workflow",
        "   126: [10:00:00] TOML parse error: Cannot overwrite a value",
        "  https://jenkins/job/x/412/console",
    ]


def test_row_details_text_jenkins_log_capped() -> None:
    row = _jenkins_row(LogExcerpt((_ERROR,), 30))
    assert row_details_text(row).split("\n")[-3:] == [
        "   123: [10:00:00] ERROR: Unexpected exception in workflow",
        "  … 29 more",
        "  https://jenkins/job/x/412/console",
    ]


def test_row_details_text_jenkins_log_no_matches() -> None:
    row = _jenkins_row(LogExcerpt((), 0))
    assert row_details_text(row).split("\n")[-3:] == [
        "Jenkins log (#412, failure):",
        f"  {NO_LOG_MATCHES_TEXT}",
        "  https://jenkins/job/x/412/console",
    ]
    assert NO_LOG_MATCHES_TEXT == "no error, warning or decision lines"


def test_row_details_text_jenkins_log_without_url() -> None:
    row = _jenkins_row(LogExcerpt((_ERROR,), 1), url="")
    assert row_details_text(row).split("\n")[-2:] == [
        "Jenkins log (#412, failure):",
        "   123: [10:00:00] ERROR: Unexpected exception in workflow",
    ]


def test_row_details_text_jenkins_cell_without_excerpt() -> None:
    text = row_details_text(_jenkins_row(None))
    assert text.split("\n") == ["Attention: RED", "Listed because: active"]


def _running_jenkins_row(tail: LogTail | None) -> RowView:
    cell = JenkinsCell(
        number=412,
        status="running",
        url="https://jenkins/job/x/412/",
        waiting=False,
        running_minutes=90,
        step="implement",
        start=NOW - timedelta(minutes=90),
        duration_ms=None,
        label="repo - #1 - implement",
        log_tail=tail,
    )
    return make_row(cells=CellMap({JENKINS_CELL.name: cell}))


def test_row_details_text_quiet_log_tail() -> None:
    since = NOW - timedelta(minutes=70)
    tail = LogTail(412, ("step 3 started", "call token=abc123 now"), since)
    lines = row_details_text(_running_jenkins_row(tail)).split("\n")
    assert lines == [
        "Attention: NONE",
        "Listed because: active",
        f"Jenkins log tail (#412, no log output since {since.astimezone():%H:%M}):",
        "  step 3 started",
        "  call token=*** now",
    ]
    assert all("abc123" not in line for line in lines)


def test_row_details_text_no_tail_section_unless_quiet() -> None:
    plain = ["Attention: NONE", "Listed because: active"]
    not_quiet = LogTail(412, ("step 3 started",), None)
    assert row_details_text(_running_jenkins_row(not_quiet)).split("\n") == plain
    assert row_details_text(_running_jenkins_row(None)).split("\n") == plain


SECTIONS = [
    "about",
    "overview",
    "sources",
    "cycles",
    "repos",
    "global_facts",
    "hidden_rows",
    "rows",
    "links",
    "footer",
    "stalls",
    "log_tail",
]
MARKER = "DO-NOT-EXPORT-7f3a"


def _status(name: str, category: Category = "bot_busy") -> StatusInfo:
    return StatusInfo(
        name=name,
        internal_id=name,
        short=name,
        color="#ffffff",
        description="",
        category=category,
        default=False,
    )


def _build(
    snapshot: HubSnapshot,
    *,
    log_tail: list[LogLine] | None = None,
    settings: Settings | None = None,
    about: str = "mcp-coder 1.0\nPython 3.11",
) -> str:
    return build_diagnostics(
        snapshot, about, log_tail, settings or Settings({}), COLUMNS
    )


def _json_block(text: str) -> dict[str, Any]:
    body = text.split("```json\n", 1)[1].rsplit("\n```", 1)[0]
    result: dict[str, Any] = json.loads(body)
    return result


def _log(logger: str, message: str, seq: int = 1) -> LogLine:
    return LogLine(
        seq=seq,
        time=NOW.timestamp(),
        level=logging.WARNING,
        logger=logger,
        message=message,
        exc_text=None,
    )


def test_build_section_order_and_json() -> None:
    text = _build(make_snapshot(rows=[make_row()]))
    assert text.startswith("# mcp-coder hub diagnostics\n\n```json\n")
    assert "\n## " not in text
    data = _json_block(text)
    assert list(data) == SECTIONS
    assert data["about"] == "mcp-coder 1.0\nPython 3.11"
    assert data["overview"]["view_mode"] == "active"
    assert data["overview"]["taken_at"] == NOW.isoformat()
    assert data["overview"]["show"]["show_bot"] is True


def test_build_redacts_secrets_keeps_sha() -> None:
    token = "ghp_" + "Ab1x" * 9
    cell = PrCell(number=3, head_sha=SHA)
    row = make_row(cells=CellMap({PR_CELL.name: cell}))
    snapshot = make_snapshot(
        rows=[row],
        sources={"issue_cache": SourceState(last_error=f"bad token={token} here")},
        repos={"credential_helper": RepoState(stale=True)},
    )
    log = [
        LogLine(
            seq=1,
            time=NOW.timestamp(),
            level=logging.ERROR,
            logger="hub",
            message="sent Authorization: Bearer abc.def",
            exc_text="Traceback\nconnect(password=hunter2)",
        )
    ]
    text = _build(snapshot, log_tail=log)
    assert token not in text
    assert "abc.def" not in text
    assert "hunter2" not in text
    assert SHA in text
    data = _json_block(text)
    assert data["rows"][0]["pr"]["head_sha"] == SHA
    assert data["repos"]["credential_helper"]["stale"] is True
    assert "ERROR hub: sent Authorization" in data["log_tail"][0]
    assert "\nTraceback\n" in data["log_tail"][0]


def test_build_caps_rows() -> None:
    rows = [make_row(key=("owner/repo", n)) for n in range(10_000)]
    text = _build(make_snapshot(rows=rows))
    assert "…and 9500 more rows" in text
    assert len(text) < 3_000_000
    data = _json_block(text)
    assert len(data["rows"]) == 501


def test_build_lists_yellow_rows_first() -> None:
    plain = [make_row(key=("owner/repo", n)) for n in (1, 2)]
    yellow = make_row(key=("owner/repo", 3), attention=Attention.YELLOW)
    data = _json_block(_build(make_snapshot(rows=[*plain, yellow])))
    keys = [entry["key"] for entry in data["rows"]]
    assert keys == ["owner/repo#3", "owner/repo#1", "owner/repo#2"]
    entry = data["rows"][0]
    assert entry["kind"] == "issue"
    assert entry["attention"] == "YELLOW"
    assert entry["cells"]["title"] == "Issue 1"


def test_row_entry_fields() -> None:
    pr = PrCell(number=3, flags=(PrFlag("CI failing", "latest CI run: failure"),))
    order = WorkOrderCell(WorkOrder(1, 2, True, False), (), ())
    row = make_row(
        status=_status("status-03:review", "human_action"),
        category="human_action",
        attention=Attention.RED,
        attention_reasons=("CI failing",),
        why=("no PR: branch not_found",),
        selected_by=("active", "favourites"),
        cells=CellMap({PR_CELL.name: pr, WORK_ORDER.name: order}),
        held=True,
        hold_reasons=(HoldReason("label wait"),),
    )
    entry = _json_block(_build(make_snapshot(rows=[row])))["rows"][0]
    assert "details" not in entry
    assert entry["status"] == "status-03:review"
    assert entry["category"] == "human_action"
    assert entry["attention"] == "RED"
    assert entry["attention_reasons"] == ["CI failing"]
    assert entry["why"] == ["no PR: branch not_found"]
    assert entry["selected_by"] == ["active", "favourites"]
    assert entry["hold_reasons"] == ["label wait"]
    assert entry["work_order"] == {
        "position": 1,
        "blocks_count": 2,
        "on_critical_path": True,
        "in_cycle": False,
    }
    assert entry["pr"]["flags"] == [
        {"text": "CI failing", "source": "latest CI run: failure", "label": ""}
    ]
    assert not {"status", "repo", "issue", "work_order"} & set(entry["cells"])
    assert entry["cells"]["title"] == "Issue 1"


def test_row_entry_omits_empty_values() -> None:
    entry = _json_block(_build(make_snapshot(rows=[make_row()])))["rows"][0]
    for name in (
        "why",
        "hold_reasons",
        "attention_reasons",
        "stale",
        "pr",
        "status",
        "category",
        "work_order",
    ):
        assert name not in entry
    assert "" not in entry["cells"].values()
    assert entry["kind"] == "issue"
    assert entry["assignment"] == "none"
    assert entry["attention"] == "NONE"


def test_build_stall_summary() -> None:
    log = [
        _log(STALL_LOGGER, "UI stalled 700 ms\n--- UI --- (innermost first)", 1),
        _log("hub", "UI stalled 9999 ms", 2),
        _log(STALL_LOGGER, "UI stalled 1234 ms\nUI at app.exec()", 3),
    ]
    data = _json_block(_build(make_snapshot(), log_tail=log))
    assert data["stalls"] == {"count": 2, "max_ms": 1234}
    data = _json_block(_build(make_snapshot(), log_tail=[]))
    assert data["stalls"] == {"count": 0, "max_ms": None}
    data = _json_block(_build(make_snapshot(), log_tail=None))
    assert data["stalls"] == NO_LOG_TEXT


def test_build_hidden_rows() -> None:
    human = _status("status-03:review", "human_action")
    plain = _status("status-02:plan")
    rows = [
        make_row(key=("owner/repo", 1), status=human, category="human_action"),
        make_row(key=("owner/repo", 2)),
        make_row(key=("owner/repo", 3), category="human_action"),
        make_row(key=("owner/repo", 4), status=plain),
    ]
    snapshot = make_snapshot(
        rows=rows[3:], scope_rows=tuple(rows), column_filters={"status": ("",)}
    )
    settings = Settings({"filters": {"show_human": False}})
    data = _json_block(_build(snapshot, settings=settings))
    assert data["hidden_rows"] == {
        "scope_rows": 4,
        "rows": 1,
        "show": 2,
        "column_filters": 1,
    }
    assert data["overview"]["show"]["show_human"] is False


def test_build_global_facts() -> None:
    pr = PrRowData(
        key=("owner/repo", 9),
        title="PR",
        url="u",
        author=None,
        assignees=(),
        draft=False,
        head_branch="b",
        selected_by=(),
        for_issues=(),
        health=None,
        error=None,
    )
    issue = dict(make_issue(5))
    issue["body"] = MARKER
    status_row = StatusRow("owner/repo", 5, None, "create", MARKER, "-", "-", "go")
    snapshot = make_snapshot(
        global_facts={
            CPU: Fact(12.5, NOW),
            OPEN_PRS: Fact(OpenPrs(rows=(pr, pr), open_numbers={}), NOW),
            STATUS_ROWS: Fact((status_row,), NOW, error="partial"),
            LAUNCH_PREVIEW: Fact(LaunchPreview(eligible=(("o/r", issue),)), NOW),  # type: ignore[arg-type]
        }
    )
    text = _build(snapshot)
    assert MARKER not in text
    facts = _json_block(text)["global_facts"]
    assert list(facts) == sorted(facts)
    assert facts["cpu"] == {"fetched_at": NOW.isoformat(), "error": None, "value": 12.5}
    assert facts["open_prs"]["count"] == 2
    assert "value" not in facts["open_prs"]
    assert facts["status_rows"] == {
        "fetched_at": NOW.isoformat(),
        "error": "partial",
        "count": 1,
    }
    assert facts["launch_preview"]["count"] == 1


def _linked_snapshot(body: str = "") -> HubSnapshot:
    """Return a snapshot with group ``#3`` (members 1, 2, 3; row #1) and group ``#9``.

    Epic #3 lists #1 as sub-issue; #2 names #3 as parent only. #1 has no
    ``blocked_by`` field, #2 an empty one.
    """
    a, b, c, d = (("owner/repo", n) for n in (1, 2, 3, 9))
    issues = dict(
        [
            make_linked_issue("owner/repo", 1),
            make_linked_issue("owner/repo", 2, parent=c, blocked_by=[]),
            make_linked_issue("owner/repo", 3, sub_issues=[make_ref("owner/repo", 1)]),
            make_linked_issue("owner/repo", 9),
        ]
    )
    for issue in issues.values():
        issue["body"] = body
    links = LinkIndex(
        blocking={a: (b,)},
        epics={c: (a, b)},
        is_parent=frozenset({c}),
        components={a: c, b: c, c: c, d: d},
        headers={c: c, d: None},
        open_blockers={b: (a, c)},
        progress={c: (1, 2)},
    )
    return make_snapshot(rows=[make_row()], issues=issues, links=links)


def test_build_links() -> None:
    data = _json_block(_build(_linked_snapshot()))
    result = data["links"]
    assert result["counts"] == {"blocking": 1, "epics": 1, "open_blockers": 1}
    assert result["open_blockers"] == ["owner/repo#2 ← owner/repo#1, owner/repo#3"]
    assert result["epic_progress"] == ["owner/repo#3: 1/2"]
    assert result["groups"][0]["row"] == "owner/repo#1"
    assert result["components"] == {
        "owner/repo#3": ["owner/repo#1", "owner/repo#2", "owner/repo#3"],
        "owner/repo#9": ["owner/repo#9"],
    }
    assert result["headers"] == {"owner/repo#3": "owner/repo#3", "owner/repo#9": None}
    members = result["members"]
    assert set(members) == {"owner/repo#1", "owner/repo#2", "owner/repo#3"}
    assert members["owner/repo#3"]["is_parent"] is True
    assert members["owner/repo#1"]["is_parent"] is False
    assert members["owner/repo#3"]["sub_issues"] == [
        {"repo_full_name": "owner/repo", "number": 1, "state": "open"}
    ]
    assert members["owner/repo#2"]["parent"] == {"repo": "owner/repo", "number": 3}
    assert members["owner/repo#2"]["sub_issues"] is None
    assert members["owner/repo#1"]["blocked_by"] is None
    assert members["owner/repo#2"]["blocked_by"] == []
    assert result["groups"][0]["key"] == "owner/repo#1"


def test_build_links_never_exports_issue_bodies() -> None:
    text = _build(_linked_snapshot(body=MARKER))
    assert MARKER not in text


def test_build_log_tail_missing() -> None:
    data = _json_block(_build(make_snapshot(), log_tail=None))
    assert data["log_tail"] == NO_LOG_TEXT == "log buffer unavailable"
