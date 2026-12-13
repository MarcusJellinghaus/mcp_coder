"""Tests of the diagnostics export helpers: conversion, redaction, row details."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, NamedTuple

from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell, PrFlag
from mcp_coder.hub.core.diagnostics import (
    MAX_ITEMS,
    MAX_TEXT,
    clean,
    key_text,
    row_details_text,
    scrub_text,
    to_jsonable,
)
from mcp_coder.hub.core.model import Attention, CellMap, GroupNode, HoldReason, PartKey
from tests.hub.builders import make_row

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
    assert sorted(map(str, result)) == sorted(["1", "a", str(["x", 2])])
    assert len(result) == 3


def test_datetime_and_date_iso() -> None:
    stamp = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
    assert to_jsonable(stamp) == stamp.isoformat()
    assert to_jsonable(date(2026, 1, 2)) == "2026-01-02"


def test_nested_row_becomes_key_text() -> None:
    row = make_row(key=("o/r", 7))
    node = GroupNode(key=row.key, label="x", row=row, children=[row], summary=None)
    result = to_jsonable(node)
    assert result["row"] == "o/r#7"
    assert result["children"] == ["o/r#7"]
    assert result["key"] == ["o/r", 7]


def test_dataclass_fields_and_scalars() -> None:
    cell = PrCell(number=3, head_sha=SHA, flags=(PrFlag("CI failing", "ci"),))
    result = to_jsonable(cell)
    assert result["number"] == 3
    assert result["head_sha"] == SHA
    assert result["flags"] == [{"text": "CI failing", "source": "ci"}]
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
        GroupNode(key=row.key, label="x", row=row, children=[row], summary=None),
        _Opaque(),
        _Holder(Attention.NONE, {}),
    ]
    for value in values:
        json.dumps(to_jsonable(value))
    # A row reached through a non-row container field stays a key text only.
    assert _roundtrip(to_jsonable({"rows": [row]})) == {"rows": ["o/r#7"]}


def test_scrub_github_tokens() -> None:
    classic = "ghp_" + "a1B2" * 9
    fine = "github_pat_" + "x1_Y" * 10
    text = scrub_text(f"use {classic} or {fine} now")
    assert classic not in text
    assert fine not in text
    assert "***" in text
    assert text.startswith("use ")


def test_scrub_bearer() -> None:
    text = scrub_text("Authorization: Bearer abc.def")
    assert "abc.def" not in text
    assert "***" in text
    assert "Authorization" in text


def test_scrub_pairs_keep_key() -> None:
    text = scrub_text("call api_token=abc123 done")
    assert "abc123" not in text
    assert "api_token=***" in text
    text = scrub_text('{"password": "hunter2"}')
    assert "hunter2" not in text
    assert "password" in text
    assert "***" in text


def test_scrub_pair_with_bearer_value() -> None:
    for raw in ("token: Bearer abc.def", "auth_token=Bearer abc.def"):
        text = scrub_text(raw)
        assert "abc" not in text
        assert "def" not in text
        assert "***" in text


def test_scrub_keeps_sha() -> None:
    assert scrub_text(SHA) == SHA
    assert scrub_text(f"head_sha={SHA}") == f"head_sha={SHA}"


def test_clean_redacts_sensitive_keys() -> None:
    assert clean({"api_token": "x"}) == {"api_token": "***"}
    assert clean({"Password": {"a": 1}}) == {"Password": "***"}
    assert clean([{"secret_value": 3, "ok": 4}]) == [{"secret_value": "***", "ok": 4}]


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
