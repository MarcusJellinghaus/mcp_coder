"""Tests of the marker group check in ``tests/conftest.py``."""

from types import SimpleNamespace
from typing import Any, cast

import pytest

import tests.conftest as group_check
from tests.conftest import _integration_markers, _marker_terms, _unrun_groups


class TestMarkerTerms:
    """``_marker_terms`` splits a ``-m`` expression into positive and negated names."""

    def test_or_expression_is_positive(self) -> None:
        assert _marker_terms("a_integration or b_integration") == (
            {"a_integration", "b_integration"},
            set(),
        )

    def test_not_expression_is_negated(self) -> None:
        assert _marker_terms("not a_integration and not b_integration") == (
            set(),
            {"a_integration", "b_integration"},
        )

    def test_mixed_expression_with_parentheses(self) -> None:
        positive, negated = _marker_terms(
            "(a_integration or b_integration) and not c_integration"
        )
        assert positive == {"a_integration", "b_integration"}
        assert negated == {"c_integration"}

    def test_empty_expression(self) -> None:
        assert _marker_terms("") == (set(), set())


class TestIntegrationMarkers:
    """``_integration_markers`` keeps registered names ending in ``integration``."""

    def test_keeps_only_integration_markers(self) -> None:
        assert _integration_markers(
            ["git_integration: text", "real_formatters: text"]
        ) == {"git_integration"}


class TestUnrunGroups:
    """``_unrun_groups`` lists positively selected groups that ran no test."""

    REGISTERED = {"a_integration", "b_integration"}

    def test_selected_group_not_run(self) -> None:
        assert _unrun_groups("a_integration", self.REGISTERED, set()) == [
            "a_integration"
        ]

    def test_selected_group_ran(self) -> None:
        assert _unrun_groups("a_integration", self.REGISTERED, {"a_integration"}) == []

    def test_negated_group_is_ignored(self) -> None:
        assert _unrun_groups("not a_integration", self.REGISTERED, set()) == []

    def test_unregistered_tokens_are_ignored(self) -> None:
        assert _unrun_groups("integration or foo", self.REGISTERED, set()) == []

    def test_result_is_sorted(self) -> None:
        assert _unrun_groups(
            "b_integration or a_integration", self.REGISTERED, set()
        ) == ["a_integration", "b_integration"]


def _report(when: str, outcome: str) -> pytest.TestReport:
    """Stub test report in phase ``when`` with the given outcome."""
    return cast(
        pytest.TestReport,
        SimpleNamespace(
            when=when,
            passed=outcome == "passed",
            failed=outcome == "failed",
            skipped=outcome == "skipped",
            keywords={"test_x": 1, "a_integration": 1},
        ),
    )


def _session(worker: bool = False, exitstatus: int = pytest.ExitCode.OK) -> Any:
    """Stub session whose ``-m`` selects ``a_integration``."""
    config = SimpleNamespace(
        option=SimpleNamespace(markexpr="a_integration"),
        getini=lambda _name: ["a_integration: text"],
        pluginmanager=SimpleNamespace(get_plugin=lambda _name: None),
    )
    if worker:
        config.workerinput = {}
    return SimpleNamespace(exitstatus=exitstatus, config=config)


@pytest.fixture(name="ran")
def fixture_ran(monkeypatch: pytest.MonkeyPatch) -> set[str]:
    """Replace the module's set of run markers with an empty one."""
    ran: set[str] = set()
    monkeypatch.setattr(group_check, "_ran_markers", ran)
    return ran


class TestRuntestLogreport:
    """``pytest_runtest_logreport`` records keywords of tests that ran."""

    @pytest.mark.parametrize(
        ("when", "outcome", "added"),
        [
            ("call", "passed", True),
            ("setup", "failed", True),
            ("call", "failed", True),
            ("setup", "skipped", False),
            ("call", "skipped", False),
            ("setup", "passed", False),
            ("teardown", "passed", False),
        ],
    )
    def test_records_keywords(
        self, ran: set[str], when: str, outcome: str, added: bool
    ) -> None:
        group_check.pytest_runtest_logreport(_report(when, outcome))
        assert ("a_integration" in ran) is added


class TestSessionfinish:
    """``pytest_sessionfinish`` fails a run whose selected group ran no test."""

    @pytest.mark.usefixtures("ran")
    def test_env_var_unset_keeps_ok(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv(group_check.GROUP_SKIP_CHECK_ENV, raising=False)
        session = _session()
        group_check.pytest_sessionfinish(cast(pytest.Session, session))
        assert session.exitstatus == pytest.ExitCode.OK

    @pytest.mark.usefixtures("ran")
    def test_env_var_zero_keeps_ok(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(group_check.GROUP_SKIP_CHECK_ENV, "0")
        session = _session()
        group_check.pytest_sessionfinish(cast(pytest.Session, session))
        assert session.exitstatus == pytest.ExitCode.OK

    @pytest.mark.usefixtures("ran")
    def test_worker_keeps_ok(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(group_check.GROUP_SKIP_CHECK_ENV, "1")
        session = _session(worker=True)
        group_check.pytest_sessionfinish(cast(pytest.Session, session))
        assert session.exitstatus == pytest.ExitCode.OK

    @pytest.mark.usefixtures("ran")
    def test_controller_fails_run(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(group_check.GROUP_SKIP_CHECK_ENV, "1")
        session = _session()
        group_check.pytest_sessionfinish(cast(pytest.Session, session))
        assert session.exitstatus == pytest.ExitCode.TESTS_FAILED

    def test_controller_group_ran_keeps_ok(
        self, ran: set[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(group_check.GROUP_SKIP_CHECK_ENV, "1")
        ran.add("a_integration")
        session = _session()
        group_check.pytest_sessionfinish(cast(pytest.Session, session))
        assert session.exitstatus == pytest.ExitCode.OK

    @pytest.mark.usefixtures("ran")
    def test_controller_keeps_non_ok_status(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(group_check.GROUP_SKIP_CHECK_ENV, "1")
        session = _session(exitstatus=pytest.ExitCode.INTERRUPTED)
        group_check.pytest_sessionfinish(cast(pytest.Session, session))
        assert session.exitstatus == pytest.ExitCode.INTERRUPTED
