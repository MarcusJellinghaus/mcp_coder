"""Tests of the marker group check and of the ``ci.yml`` marker wiring."""

import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
import yaml

import tests.conftest as group_check
from tests.conftest import _integration_markers, _marker_terms, _unrun_groups

REPO_DIR: Path = Path(__file__).resolve().parents[1]
# Every -m value in ci.yml is single-quoted, so one regex finds them all.
_M_OPTION = re.compile(r"-m '([^']*)'")

# marker -> reason no ci.yml job selects it
ALLOW_LIST: dict[str, str] = {
    "hub_probe_integration": "manual: needs real user data and MCP_CODER_HUB_PROBE=1",
    "claude_cli_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "copilot_cli_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "langchain_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "llm_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "jenkins_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
}


def find_marker_wiring_problems(
    registered: set[str], workflow_text: str, allow_list: Mapping[str, str]
) -> list[str]:
    """Return one message per marker whose ``ci.yml`` wiring is wrong.

    Every registered ``*integration`` marker must be selected positively by a
    job's ``-m`` or be allow-listed, never both, and must be excluded by the
    ``unit-tests`` filter. Allow-listed markers must be registered.

    Args:
        registered: Registered ``*integration`` marker names.
        workflow_text: Content of the workflow file.
        allow_list: Marker name -> reason no job selects it.

    Returns:
        Human-readable problems, each naming its marker; empty when wiring is OK.
    """
    jobs = yaml.safe_load(workflow_text)["jobs"]
    selected: set[str] = set()
    unit_negated: set[str] = set()
    for job_name, job in jobs.items():
        for step in job.get("steps", []):
            for expr in _M_OPTION.findall(step.get("run", "")):
                positive, negated = _marker_terms(expr)
                selected |= positive
                if job_name == "unit-tests":
                    unit_negated |= negated
    allowed = set(allow_list)
    problems = [
        f"{m}: selected by no ci.yml job and not allow-listed"
        for m in sorted(registered - selected - allowed)
    ]
    problems += [
        f"{m}: allow-listed but not registered" for m in sorted(allowed - registered)
    ]
    problems += [
        f"{m}: allow-listed but selected by a ci.yml job"
        for m in sorted(allowed & selected)
    ]
    problems += [
        f"{m}: not excluded by the unit-tests -m filter"
        for m in sorted(registered - unit_negated)
    ]
    return problems


def _registered_integration_markers() -> set[str]:
    """Return the ``*integration`` markers registered in ``pyproject.toml``."""
    with (REPO_DIR / "pyproject.toml").open("rb") as file:
        pyproject = tomllib.load(file)
    return _integration_markers(pyproject["tool"]["pytest"]["ini_options"]["markers"])


def _ci_workflow_text() -> str:
    """Return the content of ``.github/workflows/ci.yml``."""
    return (REPO_DIR / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


_SMALL_WORKFLOW = """
jobs:
  unit-tests:
    steps:
      - run: pytest -m '{unit_filter}'
  integration-tests:
    steps:
      - uses: actions/checkout@v1
      - run: pytest -m 'a_integration'
"""
_FULL_UNIT_FILTER = "not a_integration and not b_integration"
_SMALL_REGISTERED = {"a_integration", "b_integration"}


def _small_workflow(unit_filter: str = _FULL_UNIT_FILTER) -> str:
    """Return a two-job workflow whose integration job selects ``a_integration``."""
    return _SMALL_WORKFLOW.format(unit_filter=unit_filter)


class TestMarkerWiring:
    """``find_marker_wiring_problems`` guards the ``ci.yml`` marker wiring."""

    def test_real_files_have_no_problems(self) -> None:
        assert (
            find_marker_wiring_problems(
                _registered_integration_markers(), _ci_workflow_text(), ALLOW_LIST
            )
            == []
        )

    def test_new_marker_in_real_workflow_is_reported(self) -> None:
        problems = find_marker_wiring_problems(
            _registered_integration_markers() | {"zzz_integration"},
            _ci_workflow_text(),
            ALLOW_LIST,
        )
        assert problems == [
            "zzz_integration: selected by no ci.yml job and not allow-listed",
            "zzz_integration: not excluded by the unit-tests -m filter",
        ]

    def test_negated_marker_is_not_selected(self) -> None:
        assert find_marker_wiring_problems(
            _SMALL_REGISTERED, _small_workflow(), {}
        ) == ["b_integration: selected by no ci.yml job and not allow-listed"]

    def test_allow_listed_marker_is_accepted(self) -> None:
        assert (
            find_marker_wiring_problems(
                _SMALL_REGISTERED, _small_workflow(), {"b_integration": "x"}
            )
            == []
        )

    def test_allow_listed_and_selected_marker_is_reported(self) -> None:
        problems = find_marker_wiring_problems(
            _SMALL_REGISTERED,
            _small_workflow(),
            {"a_integration": "x", "b_integration": "x"},
        )
        assert problems == ["a_integration: allow-listed but selected by a ci.yml job"]

    def test_unregistered_allow_listed_marker_is_reported(self) -> None:
        problems = find_marker_wiring_problems(
            _SMALL_REGISTERED,
            _small_workflow(),
            {"b_integration": "x", "c_integration": "x"},
        )
        assert problems == ["c_integration: allow-listed but not registered"]

    def test_marker_missing_from_unit_filter_is_reported(self) -> None:
        problems = find_marker_wiring_problems(
            _SMALL_REGISTERED,
            _small_workflow(unit_filter="not a_integration"),
            {"b_integration": "x"},
        )
        assert problems == ["b_integration: not excluded by the unit-tests -m filter"]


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
