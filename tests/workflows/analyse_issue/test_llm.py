"""Tests for the drafter / supervisor sessions of the analyse-issue workflow."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from mcp_workspace.toolset import tool_specs

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.workflows.analyse_issue import llm
from mcp_coder.workflows.analyse_issue.llm import (
    LIMIT_REPAIRS,
    MAX_REVIEW_ROUNDS,
    VERDICT_REPAIRS,
    AnalysisError,
    AnalysisFailure,
    AnalysisInput,
    analyse,
    extract_draft,
)

DRAFT = """## Summary

Add a thing.

## Open questions

None.

## Decided

- Use X.

## Decisions

- X is used."""

DRAFT_2 = DRAFT.replace("Add a thing.", "Add a better thing.")

DRAFT_3Q = """## Summary

Add a thing.

## Open questions

1. First? (default: a)
   **Answer:**
2. Second? (default: b)
   **Answer:**
3. Third? (default: c)
   **Answer:**

## Decided

- Use X."""

DRAFT_5Q = DRAFT_3Q.replace(
    "3. Third? (default: c)\n   **Answer:**",
    "3. Third? (default: c)\n   **Answer:**\n"
    "4. Fourth? (default: d)\n   **Answer:**\n"
    "5. Fifth? (default: e)\n   **Answer:**",
)

DATA = AnalysisInput(
    issue_number=42,
    first_run=True,
    issue_text="Title of 42\n\nBody of 42",
    recognised_sections="## Decisions\n\n- keep me",
    answers=["Answer one", "Answer two"],
    linked=["#7 Linked title\nLinked body"],
)


def _resp(text: str, session_id: str | None) -> dict[str, Any]:
    return {"text": text, "session_id": session_id}


def _draft(draft: str, session_id: str | None = "d1") -> dict[str, Any]:
    return _resp(f"Some narration\n<<<DRAFT\n{draft}\nDRAFT>>>\n", session_id)


def _verdict(obj: dict[str, Any], session_id: str | None = "s1") -> dict[str, Any]:
    return _resp(f"```json\n{json.dumps(obj)}\n```", session_id)


DISMISS = {"decision": "dismiss"}


@pytest.fixture
def mock_llm(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Patch prompt_llm where llm.py imports it; return the mock."""
    mock = MagicMock(name="prompt_llm")
    monkeypatch.setattr(llm, "prompt_llm", mock)
    monkeypatch.setattr(llm, "prepare_llm_environment", MagicMock(return_value={}))
    monkeypatch.setattr(
        llm, "get_branch_name_for_logging", MagicMock(return_value="branch")
    )
    return mock


def _run(data: AnalysisInput = DATA) -> llm.AnalysisResult:
    return analyse(Path("/p"), "claude", None, None, data)


def _prompt(mock: MagicMock, index: int) -> str:
    prompt: str = mock.call_args_list[index].args[0]
    return prompt


def _sid(mock: MagicMock, index: int) -> str | None:
    sid: str | None = mock.call_args_list[index].kwargs["session_id"]
    return sid


def test_dismiss_on_round_one(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [_draft(DRAFT), _verdict(DISMISS)]

    result = _run()

    assert result.draft == DRAFT
    assert result.questions_left_out == 0
    assert result.dismissed is True
    assert mock_llm.call_count == 2
    assert _sid(mock_llm, 0) is None
    assert _sid(mock_llm, 1) is None


def test_tasks_then_dismiss_resumes_drafter(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [
        _draft(DRAFT),
        _verdict({"decision": "tasks", "tasks": ["Fix the summary"]}),
        _draft(DRAFT_2),
        _verdict(DISMISS),
    ]

    result = _run()

    assert result.draft == DRAFT_2
    assert "Fix the summary" in _prompt(mock_llm, 2)
    assert _sid(mock_llm, 2) == "d1"
    assert _sid(mock_llm, 3) == "s1"
    resumed = _prompt(mock_llm, 3)
    assert DRAFT_2 in resumed
    assert "Body of 42" not in resumed


def test_rounds_cap_turns_first_five_points_into_questions(
    mock_llm: MagicMock,
) -> None:
    points = [f"Point {n}" for n in range(1, 8)]
    tasks = {"decision": "tasks", "tasks": points}
    mock_llm.side_effect = [
        _draft(DRAFT),
        _verdict(tasks),
        _draft(DRAFT),
        _verdict(tasks),
        _draft(DRAFT),
        _verdict(tasks),
        _draft(DRAFT_3Q),
    ]

    result = _run()

    assert mock_llm.call_count == 2 * MAX_REVIEW_ROUNDS + 1
    final = _prompt(mock_llm, 6)
    assert all(f"Point {n}" in final for n in range(1, 6))
    assert "Point 6" not in final and "Point 7" not in final
    assert _sid(mock_llm, 6) == "d1"
    assert result.draft == DRAFT_3Q
    assert result.questions_left_out == 2
    assert result.dismissed is False


def _rounds_cap(points: list[str], draft: str, final: str) -> list[dict[str, Any]]:
    tasks = {"decision": "tasks", "tasks": points}
    return [
        _draft(draft),
        _verdict(tasks),
        _draft(draft),
        _verdict(tasks),
        _draft(draft),
        _verdict(tasks),
        _draft(final),
    ]


def test_rounds_cap_full_draft_counts_points_without_slot(
    mock_llm: MagicMock,
) -> None:
    mock_llm.side_effect = _rounds_cap(["A", "B", "C", "D"], DRAFT_3Q, DRAFT_5Q)

    result = _run()

    assert result.questions_left_out == 2


def test_rounds_cap_duplicate_points_are_not_left_out(mock_llm: MagicMock) -> None:
    # The drafter merged every point into the 3 existing questions; slots are free.
    mock_llm.side_effect = _rounds_cap(["A", "B", "C", "D"], DRAFT_3Q, DRAFT_3Q)

    result = _run()

    assert result.questions_left_out == 0


def test_supervisor_first_prompt_carries_data_rules_and_draft(
    mock_llm: MagicMock,
) -> None:
    mock_llm.side_effect = [
        _draft(DRAFT),
        _verdict({"decision": "tasks", "tasks": ["Fix"]}),
        _draft(DRAFT_2),
        _verdict(DISMISS),
    ]

    _run()

    first = _prompt(mock_llm, 1)
    fence = "`````"
    for text in ("Title of 42\n\nBody of 42", "Answer one", "Answer two", DRAFT):
        assert f"{fence}\n{text}\n{fence}" in first
    assert f"{fence}\n#7 Linked title\nLinked body\n{fence}" in first
    assert "Layout rules:" in first
    assert "`owner/repo#N`" in first
    assert "round 1 of 3" in first
    assert _sid(mock_llm, 3) == "s1"


def test_escalate_goes_to_final_turn(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [
        _draft(DRAFT),
        _verdict({"decision": "escalate", "escalate_reason": "Needs a human call"}),
        _draft(DRAFT_3Q),
    ]

    result = _run()

    assert mock_llm.call_count == 3
    assert "Needs a human call" in _prompt(mock_llm, 2)
    assert result.draft == DRAFT_3Q
    assert result.questions_left_out == 0
    assert result.dismissed is False


def test_limit_problem_fixed_on_second_repair(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [
        _resp("no delimiters", "d1"),
        _draft("## Summary\n\nOnly a summary."),
        _draft(DRAFT),
        _verdict(DISMISS),
    ]

    result = _run()

    assert result.draft == DRAFT
    assert "the draft is missing" in _prompt(mock_llm, 1)
    assert "## Open questions" in _prompt(mock_llm, 2)
    assert _sid(mock_llm, 1) == "d1"
    assert _sid(mock_llm, 2) == "d1"


def test_limit_problem_after_all_repairs_raises(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [_resp("no delimiters", "d1")] * (LIMIT_REPAIRS + 1)

    with pytest.raises(AnalysisError) as info:
        _run()

    assert info.value.cause is AnalysisFailure.LAYOUT
    assert mock_llm.call_count == LIMIT_REPAIRS + 1


def test_unparseable_verdict_after_repairs_raises(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [_draft(DRAFT)] + [_resp("no verdict", "s1")] * (
        VERDICT_REPAIRS + 1
    )

    with pytest.raises(AnalysisError) as info:
        _run()

    assert info.value.cause is AnalysisFailure.VERDICT
    assert mock_llm.call_count == VERDICT_REPAIRS + 2
    assert _sid(mock_llm, 2) == "s1"


def test_turn_without_any_session_id_raises(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [_draft(DRAFT, session_id=None)]

    with pytest.raises(AnalysisError) as info:
        _run()

    assert info.value.cause is AnalysisFailure.SESSION


def test_llm_exception_propagates_unchanged(mock_llm: MagicMock) -> None:
    error = RuntimeError("boom")
    mock_llm.side_effect = error

    with pytest.raises(RuntimeError) as caught:
        _run()

    assert caught.value is error


def test_drafter_prompt_has_data_fences_and_no_issue_view_call(
    mock_llm: MagicMock,
) -> None:
    mock_llm.side_effect = [_draft(DRAFT), _verdict(DISMISS)]

    _run()

    prompt = _prompt(mock_llm, 0)
    fence = "`````"
    assert f"{fence}\nTitle of 42\n\nBody of 42\n{fence}" in prompt
    assert f"{fence}\n## Decisions\n\n- keep me\n{fence}" in prompt
    assert f"{fence}\nAnswer one\n{fence}" in prompt
    assert "issue #42" in prompt
    assert "first run" in prompt
    assert "`owner/repo#N`" in prompt


def test_first_prompts_forbid_github_lookups(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [_draft(DRAFT), _verdict(DISMISS)]

    _run()

    for index in (0, 1):
        prompt = _prompt(mock_llm, index)
        assert "no GitHub lookups" in prompt
        assert "github_issue_view" not in prompt


def test_every_turn_blocks_the_github_tools(mock_llm: MagicMock) -> None:
    tasks = {"decision": "tasks", "tasks": ["Fix"]}
    mock_llm.side_effect = [
        _resp("no delimiters", "d1"),
        _draft(DRAFT),
        _resp("no verdict", "s1"),
        _verdict(tasks),
        _draft(DRAFT),
        _verdict(tasks),
        _draft(DRAFT),
        _verdict(tasks),
        _draft(DRAFT_3Q),
    ]

    _run()

    assert mock_llm.call_count == 9
    for call in mock_llm.call_args_list:
        assert call.kwargs["blocked_tools"] == llm.BLOCKED_TOOLS


def test_blocked_tools_match_mcp_workspace(tmp_path: Path) -> None:
    names = {spec.name for spec in tool_specs(tmp_path)}
    expected = {n for n in names if n.startswith("github_")} - {"github_label_list"}
    expected.add("check_branch_status")

    assert set(llm.BLOCKED_TOOLS) == {f"mcp__mcp-workspace__{n}" for n in expected}


def test_later_run_leaves_out_recognised_sections(mock_llm: MagicMock) -> None:
    mock_llm.side_effect = [_draft(DRAFT), _verdict(DISMISS)]
    data = AnalysisInput(
        issue_number=42,
        first_run=False,
        issue_text="Body",
        recognised_sections="",
        answers=[],
        linked=[],
    )

    _run(data)

    prompt = _prompt(mock_llm, 0)
    assert "later run" in prompt
    assert "Recognised sections" not in prompt
    assert "New answers: none." in prompt
    assert "Linked issues: none." in prompt


@pytest.mark.parametrize(
    ("header", "placeholders"),
    [
        ("Issue Analysis Drafter", ["{issue_number}", "{run_kind}"]),
        ("Issue Analysis Supervisor", ["{round_number}", "{max_rounds}"]),
    ],
)
def test_prompt_sections_load(header: str, placeholders: list[str]) -> None:
    prompt = get_prompt(str(PROMPTS_FILE_PATH), header)
    assert prompt.strip()
    assert all(placeholder in prompt for placeholder in placeholders)
    assert not [line for line in prompt.splitlines() if line.strip().startswith("#")]


def test_supervisor_prompt_declares_verdict_contract() -> None:
    prompt = get_prompt(str(PROMPTS_FILE_PATH), "Issue Analysis Supervisor")
    for word in ("dismiss", "tasks", "escalate", "escalate_reason"):
        assert word in prompt


def test_extract_draft_last_pair_wins() -> None:
    text = "<<<DRAFT\nfirst\nDRAFT>>>\nmore\n<<<DRAFT\n\nsecond\n\nDRAFT>>>\nend"
    assert extract_draft(text) == "second"


@pytest.mark.parametrize(
    "text", ["no draft", "<<<DRAFT\nunterminated", "only end\nDRAFT>>>"]
)
def test_extract_draft_missing_delimiter_returns_none(text: str) -> None:
    assert extract_draft(text) is None
