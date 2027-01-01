"""Tests for the pure build functions in jenkins_operations.builds (no mocks)."""

import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.jenkins_operations.builds import (
    BUILD_QUERY,
    BUILDS_CAP,
    MAX_DEPTH,
    VALID_STATUSES,
    build_end,
    build_tree_query,
    changed_builds,
    describe,
    flatten_builds,
    log_filename,
    map_status,
    parameter_value,
    parse_build,
    parse_executors,
    parse_offline_nodes,
    parse_queue,
    select_builds,
    select_overview,
    split_job_path,
    validate_statuses,
)
from mcp_coder.jenkins_operations.models import BuildInfo, OfflineNode
from tests.jenkins_operations.build_helpers import NOW, watch_build

BASE = "https://jenkins.example.com"
# Jenkins builds its own ``url`` from its "Jenkins URL" setting, often localhost.
REPORTED = "http://localhost:8080"


def _build(
    number: int,
    timestamp_ms: int,
    result: str | None = "SUCCESS",
    building: bool = False,
    duration: int = 1000,
    url: str = "",
) -> dict[str, Any]:
    """Create a raw Jenkins build dict."""
    return {
        "number": number,
        "building": building,
        "result": result,
        "timestamp": timestamp_ms,
        "duration": duration,
        "url": url or f"{REPORTED}/build/{number}/",
    }


def _info(
    job_path: str, number: int, status: str, ts_seconds: int, display_name: str = ""
) -> BuildInfo:
    """Create a BuildInfo for select_builds tests."""
    folder, job_name = split_job_path(job_path)
    return BuildInfo(
        job_path=job_path,
        folder=folder,
        job_name=job_name,
        number=number,
        status=status,
        timestamp=datetime.fromtimestamp(ts_seconds, tz=UTC),
        duration_ms=1000,
        url=f"{BASE}/{job_path}/{number}/",
        display_name=display_name,
    )


def _parameters_action(**values: Any) -> dict[str, Any]:
    """Create a Jenkins ParametersAction dict."""
    return {
        "_class": "hudson.model.ParametersAction",
        "parameters": [{"name": k, "value": v} for k, v in values.items()],
    }


class TestMapStatus:
    """Tests for map_status."""

    def test_building_is_running(self) -> None:
        assert map_status({"building": True, "result": None}) == "running"

    def test_building_with_result_is_running(self) -> None:
        assert map_status({"building": True, "result": "SUCCESS"}) == "running"

    def test_no_result_is_unknown(self) -> None:
        assert map_status({"building": False, "result": None}) == "unknown"

    @pytest.mark.parametrize(
        "result", ["SUCCESS", "UNSTABLE", "FAILURE", "ABORTED", "NOT_BUILT"]
    )
    def test_result_lowercased(self, result: str) -> None:
        assert map_status({"building": False, "result": result}) == result.lower()


class TestSplitJobPath:
    """Tests for split_job_path."""

    def test_top_level(self) -> None:
        assert split_job_path("job") == ("", "job")

    def test_nested(self) -> None:
        assert split_job_path("A/B/job") == ("A/B", "job")

    def test_multibranch_keeps_encoding(self) -> None:
        assert split_job_path("A/mb/feature%2Fx") == ("A/mb", "feature%2Fx")


class TestBuildTreeQuery:
    """Tests for build_tree_query."""

    def test_uses_builds_at_cap(self) -> None:
        query = build_tree_query(BUILDS_CAP)
        assert "builds[" in query
        assert "allBuilds" not in query
        assert "{0,100}" in query

    def test_uses_all_builds_above_cap(self) -> None:
        query = build_tree_query(BUILDS_CAP + 1)
        assert "allBuilds[" in query
        assert "{0,101}" in query

    def test_range_follows_field_list(self) -> None:
        query = build_tree_query(5)
        assert (
            "builds[number,building,result,timestamp,duration,url,displayName]{0,5}"
            in query
        )

    def test_starts_with_tree(self) -> None:
        assert build_tree_query(5).startswith("?tree=fullName,url,builds[")

    def test_jobs_depth(self) -> None:
        assert build_tree_query(5).count("jobs[") == MAX_DEPTH

    def test_default_query_is_pinned(self) -> None:
        level = (
            "fullName,url,builds[number,building,result,timestamp,duration,url,"
            "displayName]{0,30}"
        )
        expected = (
            f"?tree={level},jobs[{level},jobs[{level},jobs[{level},jobs[{level}]]]]"
        )
        assert build_tree_query(30) == expected
        assert build_tree_query(30, parameters=False) == expected

    def test_parameters_on_every_level(self) -> None:
        parameters = ",actions[parameters[name,value]]"
        query = build_tree_query(100, parameters=True)
        assert query.count(parameters) == MAX_DEPTH + 1
        assert f"displayName{parameters}]{{0,100}}" in query
        assert query.replace(parameters, "") == build_tree_query(100)


class TestParseBuild:
    """Tests for parse_build."""

    def test_finished_build_in_nested_job(self) -> None:
        build = {
            **_build(5, 1_700_000_000_000, result="FAILURE", duration=750),
            "displayName": "proj - #3 - plan - #5",
        }
        info = parse_build(build, "A/B/job", BASE)
        assert info.job_path == "A/B/job"
        assert info.folder == "A/B"
        assert info.job_name == "job"
        assert info.number == 5
        assert info.status == "failure"
        assert info.duration_ms == 750
        assert info.timestamp == datetime.fromtimestamp(1_700_000_000, tz=UTC)
        assert info.timestamp.utcoffset() == timedelta(0)
        assert info.url == f"{BASE}/job/A/job/B/job/job/5/"
        assert info.display_name == "proj - #3 - plan - #5"

    def test_url_ignores_the_url_jenkins_reports(self) -> None:
        build = _build(8, 8000, url=f"{REPORTED}/job/A/job/Executor/8/")
        info = parse_build(build, "A/Executor", BASE)
        assert info.url == f"{BASE}/job/A/job/Executor/8/"

    def test_url_encodes_branch_segment(self) -> None:
        info = parse_build(_build(3, 3000), "proj/feature%2Fx", BASE)
        assert info.url == f"{BASE}/job/proj/job/feature%252Fx/3/"

    def test_running_build_has_no_duration(self) -> None:
        build = _build(6, 6000, result=None, building=True, duration=123)
        info = parse_build(build, "job", BASE)
        assert info.status == "running"
        assert info.duration_ms is None

    def test_no_display_name_and_no_actions(self) -> None:
        info = parse_build(_build(1, 1000), "job", BASE)
        assert info.display_name == ""
        assert info.label is None

    def test_label_from_actions(self) -> None:
        build = {
            **_build(2, 2000),
            "actions": [{}, _parameters_action(LABEL="proj - #4 - implement")],
        }
        assert parse_build(build, "job", BASE).label == "proj - #4 - implement"


def test_build_query() -> None:
    assert BUILD_QUERY.startswith("?tree=")
    assert "displayName" in BUILD_QUERY
    assert BUILD_QUERY == (
        "?tree=number,building,result,timestamp,duration,url,displayName"
    )


class TestFlattenBuilds:
    """Tests for flatten_builds."""

    def test_top_level_job(self) -> None:
        tree = {
            "jobs": [
                {
                    "fullName": "job",
                    "url": f"{BASE}/job/job/",
                    "builds": [_build(2, 2000), _build(1, 1000)],
                }
            ]
        }
        result = flatten_builds(tree, BASE)
        assert [b.number for b in result] == [2, 1]
        assert result[0].job_path == "job"
        assert result[0].folder == ""
        assert result[0].job_name == "job"
        assert result[0].status == "success"
        assert result[0].duration_ms == 1000
        assert result[0].url == f"{BASE}/job/job/2/"
        assert result[0].display_name == ""

    def test_display_name(self) -> None:
        build = {**_build(9, 9000), "displayName": "proj - #12 - implement - #9"}
        tree = {
            "jobs": [{"fullName": "job", "url": f"{BASE}/job/job/", "builds": [build]}]
        }
        result = flatten_builds(tree, BASE)
        assert result[0].display_name == "proj - #12 - implement - #9"
        assert result[0].label is None

    def test_label_from_actions(self) -> None:
        named = {
            **_build(9, 9000),
            "displayName": "proj - #12 - implement - #9",
            "actions": [{}, _parameters_action(LABEL="proj - #12 - implement")],
        }
        unnamed_running = {
            **_build(7, 7000, result=None, building=True),
            "displayName": "#7",
            "actions": [_parameters_action(LABEL="proj - #13 - plan")],
        }
        tree = {
            "fullName": "A/Executor",
            "url": f"{BASE}/job/A/job/Executor/",
            "builds": [named, unnamed_running],
        }
        result = flatten_builds(tree, BASE)
        assert [b.label for b in result] == [
            "proj - #12 - implement",
            "proj - #13 - plan",
        ]
        assert result[1].status == "running"
        assert result[1].display_name == "#7"

    def test_folder_containing_job(self) -> None:
        tree = {
            "jobs": [
                {
                    "fullName": "A",
                    "url": f"{BASE}/job/A/",
                    "jobs": [
                        {
                            "fullName": "A/inner",
                            "url": f"{BASE}/job/A/job/inner/",
                            "builds": [_build(7, 7000, result="FAILURE")],
                        }
                    ],
                }
            ]
        }
        result = flatten_builds(tree, BASE)
        assert len(result) == 1
        assert result[0].job_path == "A/inner"
        assert result[0].folder == "A"
        assert result[0].job_name == "inner"
        assert result[0].status == "failure"
        assert result[0].url == f"{BASE}/job/A/job/inner/7/"

    def test_multibranch_keeps_encoded_name(self) -> None:
        tree = {
            "jobs": [
                {
                    "fullName": "A/mb",
                    "url": f"{BASE}/job/A/job/mb/",
                    "jobs": [
                        {
                            "fullName": "A/mb/feature%2Fx",
                            "url": f"{BASE}/job/A/job/mb/job/feature%252Fx/",
                            "builds": [_build(3, 3000)],
                        },
                        {
                            "fullName": "A/mb/main",
                            "url": f"{BASE}/job/A/job/mb/job/main/",
                            "builds": [_build(4, 4000)],
                        },
                    ],
                }
            ]
        }
        result = flatten_builds(tree, BASE)
        assert [b.job_path for b in result] == ["A/mb/feature%2Fx", "A/mb/main"]
        assert result[0].folder == "A/mb"
        assert result[0].job_name == "feature%2Fx"
        assert result[0].url == f"{BASE}/job/A/job/mb/job/feature%252Fx/3/"

    def test_tree_is_job(self) -> None:
        tree = {
            "fullName": "A/exec",
            "url": f"{BASE}/job/A/job/exec/",
            "allBuilds": [_build(2, 2000), _build(1, 1000)],
        }
        result = flatten_builds(tree, BASE)
        assert [(b.job_path, b.number) for b in result] == [
            ("A/exec", 2),
            ("A/exec", 1),
        ]
        assert result[0].folder == "A"
        assert result[0].job_name == "exec"

    def test_job_without_builds(self) -> None:
        tree = {
            "jobs": [{"fullName": "empty", "url": f"{BASE}/job/empty/", "builds": []}]
        }
        assert flatten_builds(tree, BASE) == []

    def test_empty_tree(self) -> None:
        assert flatten_builds({}, BASE) == []
        assert flatten_builds({"jobs": []}, BASE) == []

    def test_all_builds(self) -> None:
        tree = {
            "jobs": [
                {
                    "fullName": "job",
                    "url": f"{BASE}/job/job/",
                    "allBuilds": [_build(1, 1000)],
                }
            ]
        }
        result = flatten_builds(tree, BASE)
        assert [b.number for b in result] == [1]

    def test_timestamp_is_utc_aware(self) -> None:
        tree = {
            "jobs": [
                {
                    "fullName": "job",
                    "url": f"{BASE}/job/job/",
                    "builds": [_build(1, 1_700_000_000_000)],
                }
            ]
        }
        ts = flatten_builds(tree, BASE)[0].timestamp
        assert ts.tzinfo is not None
        assert ts.utcoffset() is not None
        assert ts == datetime.fromtimestamp(1_700_000_000, tz=UTC)

    def test_duration_none_for_running_and_unknown(self) -> None:
        tree = {
            "jobs": [
                {
                    "fullName": "job",
                    "url": f"{BASE}/job/job/",
                    "builds": [
                        _build(3, 3000, result=None, building=True, duration=0),
                        _build(2, 2000, result=None, duration=0),
                        _build(1, 1000, result="SUCCESS", duration=500),
                    ],
                }
            ]
        }
        result = flatten_builds(tree, BASE)
        assert [b.status for b in result] == ["running", "unknown", "success"]
        assert [b.duration_ms for b in result] == [None, None, 500]


class TestSelectBuilds:
    """Tests for select_builds."""

    def test_merges_newest_first(self) -> None:
        builds = [
            _info("a", 1, "success", 100),
            _info("b", 1, "success", 300),
            _info("a", 2, "success", 200),
        ]
        result = select_builds(builds, 10, None)
        assert [(b.job_path, b.number) for b in result] == [
            ("b", 1),
            ("a", 2),
            ("a", 1),
        ]

    def test_truncates_to_limit(self) -> None:
        builds = [_info("a", n, "success", n) for n in range(1, 6)]
        result = select_builds(builds, 2, None)
        assert [b.number for b in result] == [5, 4]

    def test_filters_after_truncation(self) -> None:
        builds = [
            _info("a", 1, "failure", 100),
            _info("a", 2, "success", 200),
            _info("a", 3, "failure", 300),
        ]
        result = select_builds(builds, 2, ["failure"])
        assert [b.number for b in result] == [3]

    def test_statuses_none_keeps_all(self) -> None:
        builds = [
            _info("a", 1, "failure", 100),
            _info("a", 2, "success", 200),
        ]
        assert len(select_builds(builds, 10, None)) == 2

    def test_returns_new_list(self) -> None:
        builds = [_info("a", 1, "success", 100)]
        result = select_builds(builds, 10, None)
        assert result is not builds

    def test_name_pattern_applied_before_limit(self) -> None:
        builds = [
            _info("exec", 1, "failure", 100, "proj - #5 - implement - #1"),
            _info("coord", 1, "success", 200, "#1"),
            _info("coord", 2, "success", 300, "#2"),
        ]
        result = select_builds(builds, 1, None, re.compile(r" - #\d+$"))
        assert [(b.job_path, b.number) for b in result] == [("exec", 1)]

    def test_name_pattern_combined_with_statuses(self) -> None:
        builds = [
            _info("exec", 1, "failure", 100, "proj - #5 - plan - #1"),
            _info("exec", 2, "success", 200, "proj - #5 - plan - #2"),
        ]
        result = select_builds(builds, 10, ["failure"], re.compile("plan"))
        assert [b.number for b in result] == [1]


class TestParameterValue:
    """Tests for parameter_value."""

    def test_finds_label_among_actions(self) -> None:
        actions = [
            {},
            {"_class": "hudson.model.CauseAction"},
            _parameters_action(BRANCH="main", LABEL="proj - #5 - plan"),
        ]
        assert parameter_value(actions, "LABEL") == "proj - #5 - plan"

    @pytest.mark.parametrize("actions", [[], None])
    def test_no_actions(self, actions: Any) -> None:
        assert parameter_value(actions, "LABEL") is None

    def test_missing_name(self) -> None:
        assert parameter_value([_parameters_action(BRANCH="main")], "LABEL") is None

    def test_non_string_value(self) -> None:
        assert parameter_value([_parameters_action(LABEL=True)], "LABEL") is None


class TestParseExecutors:
    """Tests for parse_executors."""

    def test_busy_and_total(self) -> None:
        assert parse_executors({"busyExecutors": 2, "totalExecutors": 4}) == (2, 4)

    def test_missing_fields(self) -> None:
        assert parse_executors({}) == (0, 0)


class TestParseOfflineNodes:
    """Tests for parse_offline_nodes."""

    def test_offline_agents_in_jenkins_order(self) -> None:
        computer = {
            "computer": [
                {
                    "_class": "hudson.slaves.SlaveComputer",
                    "displayName": "agent-1",
                    "offline": True,
                    "temporarilyOffline": False,
                    "offlineCauseReason": "Connection lost",
                },
                {
                    "_class": "hudson.slaves.SlaveComputer",
                    "displayName": "agent-2",
                    "offline": False,
                    "temporarilyOffline": False,
                    "offlineCauseReason": "",
                },
                {
                    "_class": "hudson.slaves.SlaveComputer",
                    "displayName": "agent-3",
                    "offline": True,
                    "temporarilyOffline": True,
                    "offlineCauseReason": "maintenance",
                },
            ]
        }
        assert parse_offline_nodes(computer) == (
            OfflineNode("agent-1", temporarily=False, reason="Connection lost"),
            OfflineNode("agent-3", temporarily=True, reason="maintenance"),
        )

    def test_built_in_node_skipped_even_when_offline(self) -> None:
        computer = {
            "computer": [
                {
                    "_class": "hudson.model.Hudson$MasterComputer",
                    "displayName": "Built-In Node",
                    "offline": True,
                    "temporarilyOffline": True,
                }
            ]
        }
        assert parse_offline_nodes(computer) == ()

    def test_missing_fields_default(self) -> None:
        computer = {"computer": [{"offline": True, "offlineCauseReason": None}]}
        assert parse_offline_nodes(computer) == (
            OfflineNode("", temporarily=False, reason=""),
        )

    def test_empty(self) -> None:
        assert parse_offline_nodes({}) == ()

    @pytest.mark.parametrize(
        ("fields", "reason"),
        [
            (
                {
                    "offlineCauseReason": "",
                    "offlineCause": {"description": "Disconnected by admin"},
                },
                "Disconnected by admin",
            ),
            (
                {
                    "offlineCauseReason": "maintenance",
                    "offlineCause": {"description": "Disconnected by admin"},
                },
                "maintenance",
            ),
            ({"offlineCauseReason": "", "offlineCause": None}, ""),
            ({"offlineCause": {"description": None}}, ""),
        ],
    )
    def test_reason_sources(self, fields: dict[str, object], reason: str) -> None:
        computer = {"computer": [{"offline": True, **fields}]}
        assert parse_offline_nodes(computer)[0].reason == reason


class TestParseQueue:
    """Tests for parse_queue."""

    def test_counts_items_with_parameters(self) -> None:
        queue = {
            "items": [
                {
                    "id": 1,
                    "actions": [_parameters_action(LABEL="r - #5 - implement")],
                },
                {"id": 2, "actions": [{}]},
                {"id": 3, "actions": [_parameters_action(BRANCH="main")]},
            ]
        }
        assert parse_queue(queue) == (2, ("r - #5 - implement",))

    def test_empty(self) -> None:
        assert parse_queue({}) == (0, ())


class TestSelectOverview:
    """Tests for select_overview."""

    def test_keeps_old_running_build(self) -> None:
        builds = [
            _info("a", 1, "running", 100),
            _info("a", 2, "success", 200),
            _info("a", 3, "failure", 300),
        ]
        result = select_overview(builds, 1)
        assert [b.number for b in result] == [3, 1]

    def test_keeps_newest_finished(self) -> None:
        builds = [_info("a", n, "success", n) for n in range(1, 6)]
        result = select_overview(builds, 2)
        assert [b.number for b in result] == [5, 4]

    def test_zero_limit_keeps_running_only(self) -> None:
        builds = [
            _info("a", 1, "running", 100),
            _info("a", 2, "success", 200),
            _info("a", 3, "running", 300),
        ]
        result = select_overview(builds, 0)
        assert [b.number for b in result] == [3, 1]

    def test_newest_first(self) -> None:
        builds = [
            _info("a", 2, "success", 200),
            _info("a", 4, "running", 400),
            _info("a", 1, "aborted", 100),
            _info("a", 3, "failure", 300),
        ]
        result = select_overview(builds, 10)
        assert [b.number for b in result] == [4, 3, 2, 1]


class TestValidateStatuses:
    """Tests for validate_statuses."""

    def test_none_passes(self) -> None:
        validate_statuses(None)

    def test_valid_list_passes(self) -> None:
        validate_statuses(list(VALID_STATUSES))

    def test_unknown_raises(self) -> None:
        with pytest.raises(ValueError) as exc_info:
            validate_statuses(["failed"])
        message = str(exc_info.value)
        assert "failed" in message
        for status in VALID_STATUSES:
            assert status in message


class TestLogFilename:
    """Tests for log_filename."""

    def test_slashes_replaced(self) -> None:
        assert log_filename("A/B/job", 5) == "A_B_job_5.txt"

    def test_invalid_chars_replaced(self) -> None:
        assert log_filename('a<>:"\\|?*b', 1) == "a________b_1.txt"

    def test_encoded_slash_kept(self) -> None:
        assert log_filename("A/mb/feature%2Fx", 2) == "A_mb_feature%2Fx_2.txt"

    def test_custom_display_name_used(self) -> None:
        assert (
            log_filename("A/exec", 9, "proj - #12 - implement - #9")
            == "proj - #12 - implement - #9.txt"
        )

    def test_display_name_invalid_chars_replaced(self) -> None:
        assert log_filename("A/exec", 9, "a/b:c") == "a_b_c.txt"

    def test_default_display_name_ignored(self) -> None:
        assert log_filename("A/exec", 9, "#9") == "A_exec_9.txt"


def test_build_end() -> None:
    assert build_end(watch_build(1, duration_ms=90_000)) == NOW + timedelta(seconds=90)
    assert build_end(watch_build(1)) is None


def test_changed_builds_reports_new_builds_and_status_changes() -> None:
    before = [watch_build(1, "running"), watch_build(2, "success")]
    after = [
        watch_build(3, "running"),
        watch_build(1, "failure"),
        watch_build(2, "success"),
    ]
    changed = changed_builds(before, after)
    assert [b.number for b in changed] == [3, 1]


def test_renamed_build_is_not_a_change() -> None:
    changed = changed_builds(
        [watch_build(1, "running", "#1")], [watch_build(1, "running")]
    )
    assert changed == []


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("running", "running  #7  repo - #43 - implement - #7"),
        ("unstable", "unstable #7  repo - #43 - implement - #7"),
    ],
)
def test_describe_pads_the_status_to_the_build_line_format(
    status: str, expected: str
) -> None:
    assert describe(watch_build(7, status)) == expected
