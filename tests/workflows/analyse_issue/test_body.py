"""Tests for the issue-layout helpers of the analyse-issue workflow."""

import pytest

from mcp_coder.workflows.analyse_issue.body import (
    NOTES_HEADING,
    ORIGINAL_END,
    ORIGINAL_START,
    RunKind,
    base_branch_matches,
    compose_body,
    issue_refs,
    limit_problems,
    open_question_count,
    open_questions_none,
    original_idea,
    run_kind,
    split_first_run,
)

VALID_DRAFT = """## Summary

Adds a command. It analyses an issue.

## Open questions

1. Should it run daily? Default: no.
   **Answer:**
2. Should it post a comment? Default: yes.
   **Answer:** yes

## Decided

- Runs by hand.

## Decisions

| Topic | Decision |
|---|---|
| Sessions | Two |

## Implementation approach

New package.
"""


def _later_body(original: str = "My idea\n") -> str:
    return compose_body(VALID_DRAFT, original, None)


# --- run_kind -----------------------------------------------------------------


def test_run_kind_first_run() -> None:
    assert run_kind("Just an idea.\n", has_summary_comment=False) is RunKind.FIRST


@pytest.mark.parametrize("has_summary_comment", [True, False])
def test_run_kind_later_run(has_summary_comment: bool) -> None:
    assert run_kind(_later_body(), has_summary_comment) is RunKind.LATER


@pytest.mark.parametrize(
    "body",
    [
        f"{ORIGINAL_END}\nidea\n{ORIGINAL_START}\n",
        f"{ORIGINAL_START}\n{ORIGINAL_START}\nidea\n{ORIGINAL_END}\n",
        f"{ORIGINAL_START}\nidea\n{ORIGINAL_END}\n{ORIGINAL_END}\n",
        f"{ORIGINAL_START}\nidea\n",
        f"idea\n{ORIGINAL_END}\n",
    ],
    ids=["reversed", "start-twice", "end-twice", "only-start", "only-end"],
)
def test_run_kind_invalid_markers(body: str) -> None:
    assert run_kind(body, has_summary_comment=False) is RunKind.INVALID


def test_run_kind_markers_missing_but_summary_comment_is_invalid() -> None:
    assert run_kind("Just an idea.\n", has_summary_comment=True) is RunKind.INVALID


def test_run_kind_inline_marker_mentions_are_not_markers() -> None:
    body = (
        f"Use `{ORIGINAL_START}` and `{ORIGINAL_END}` around the text.\n"
        f"The end marker is {ORIGINAL_END} too.\n"
    )
    assert run_kind(body, has_summary_comment=False) is RunKind.FIRST


def test_run_kind_marker_lines_with_surrounding_whitespace_count() -> None:
    body = f"  {ORIGINAL_START}  \r\nidea\r\n{ORIGINAL_END}\r\n"
    assert run_kind(body, has_summary_comment=False) is RunKind.LATER


# --- original_idea ------------------------------------------------------------


def test_original_idea_keeps_headings_and_crlf() -> None:
    original = "## Core idea\r\nDo it.\r\n\r\n### Details\r\nMore."
    body = f"## Summary\n\nx\n\n{ORIGINAL_START}\n{original}\n{ORIGINAL_END}\n"
    assert original_idea(body) == original


def test_original_idea_body_with_crlf_marker_lines() -> None:
    body = f"{ORIGINAL_START}\r\n## Idea\r\ntext\r\n{ORIGINAL_END}\r\nrest"
    assert original_idea(body) == "## Idea\r\ntext"


def test_original_idea_empty() -> None:
    assert original_idea(f"{ORIGINAL_START}\n\n{ORIGINAL_END}\n") == ""


def test_original_idea_without_markers_raises() -> None:
    with pytest.raises(ValueError):
        original_idea("no markers here")


# --- split_first_run ----------------------------------------------------------


@pytest.mark.parametrize(
    "heading",
    [
        "## Decisions",
        "## Constraints & Rationale",
        "## Implementation approach",
        "## Dependencies / references",
    ],
)
def test_split_first_run_moves_lower_section(heading: str) -> None:
    body = f"My idea.\n\n{heading}\n\nSome content.\n\n## Other\n\nKept.\n"
    original, recognised = split_first_run(body)
    assert original == "My idea.\n\n## Other\n\nKept."
    assert recognised == f"{heading}\n\nSome content."


def test_split_first_run_drops_base_branch() -> None:
    body = "My idea.\n\n### Base Branch\n\nfeature/x\n\n## Other\n\nKept.\n"
    original, recognised = split_first_run(body)
    assert original == "My idea.\n\n## Other\n\nKept."
    assert recognised == ""


def test_split_first_run_base_branch_ends_at_any_heading() -> None:
    body = "### Base Branch\n\nfeature/x\n\n#### Note\n\nKept.\n"
    original, recognised = split_first_run(body)
    assert original == "#### Note\n\nKept."
    assert recognised == ""


def test_split_first_run_lower_section_keeps_level_three_headings() -> None:
    body = "Idea.\n\n## Decisions\n\n### Sub\n\nA.\n\n# Top\n\nB.\n"
    original, recognised = split_first_run(body)
    assert recognised == "## Decisions\n\n### Sub\n\nA."
    assert original == "Idea.\n\n# Top\n\nB."


def test_split_first_run_heading_in_code_fence_stays() -> None:
    body = "Idea.\n\n```\n## Decisions\n```\n\nMore.\n"
    original, recognised = split_first_run(body)
    assert original == "Idea.\n\n```\n## Decisions\n```\n\nMore."
    assert recognised == ""


def test_split_first_run_heading_in_fence_inside_section_does_not_end_it() -> None:
    body = "Idea.\n\n## Decisions\n\n```\n## Other\n```\n\nX.\n"
    original, recognised = split_first_run(body)
    assert original == "Idea."
    assert recognised == "## Decisions\n\n```\n## Other\n```\n\nX."


def test_split_first_run_unknown_sections_stay() -> None:
    body = "## Core idea\n\nA.\n\n## Details\n\nB.\n"
    original, recognised = split_first_run(body)
    assert original == "## Core idea\n\nA.\n\n## Details\n\nB."
    assert recognised == ""


def test_split_first_run_several_sections_joined() -> None:
    body = (
        "Idea.\n\n## Decisions\n\nD.\n\n## Core\n\nC.\n\n"
        "## Implementation approach\n\nI.\n"
    )
    original, recognised = split_first_run(body)
    assert original == "Idea.\n\n## Core\n\nC."
    assert recognised == "## Decisions\n\nD.\n\n## Implementation approach\n\nI."


# --- compose_body -------------------------------------------------------------


def test_compose_body_layout() -> None:
    body = compose_body(VALID_DRAFT, "My idea", "feature/x")
    assert body.startswith("## Summary\n")
    assert (
        f"## Decided\n\n- Runs by hand.\n\n## Original idea\n\n{ORIGINAL_START}\n"
        in body
    )
    assert (
        f"{ORIGINAL_START}\nMy idea\n{ORIGINAL_END}\n\n---\n{NOTES_HEADING}\n" in body
    )
    assert f"{NOTES_HEADING}\n\n### Base Branch\n\nfeature/x\n\n## Decisions\n" in body
    assert body.endswith("New package.\n")
    assert body.index("## Decided") < body.index("## Original idea")
    assert body.index("---\n") < body.index("## Decisions")


def test_compose_body_inserts_original_byte_for_byte() -> None:
    original = "## Core\r\nline one\r\n\r\n  indented\r\n"
    body = compose_body(VALID_DRAFT, original, None)
    assert f"{ORIGINAL_START}\n{original}\n{ORIGINAL_END}" in body


def test_compose_body_blank_line_before_rule() -> None:
    body = compose_body(VALID_DRAFT, "idea", None)
    assert f"{ORIGINAL_END}\n\n---\n" in body


def test_compose_body_without_base_branch() -> None:
    body = compose_body(VALID_DRAFT, "idea", None)
    assert "### Base Branch" not in body
    assert f"{NOTES_HEADING}\n\n## Decisions\n" in body


def test_compose_body_without_lower_part() -> None:
    draft = "## Summary\n\nA.\n\n## Open questions\n\nNone.\n\n## Decided\n\n- x\n"
    body = compose_body(draft, "idea", None)
    assert body.endswith(f"---\n{NOTES_HEADING}\n")


def test_compose_body_base_branch_matches() -> None:
    body = compose_body(VALID_DRAFT, "idea", "feature/x")
    assert base_branch_matches(body, "feature/x")
    assert not base_branch_matches(body, "main")


def test_compose_body_without_base_branch_matches_none() -> None:
    assert base_branch_matches(compose_body(VALID_DRAFT, "idea", None), None)


@pytest.mark.parametrize(
    "original",
    [
        "## Core idea\nline one\n\nline two",
        "## Core idea\r\nline one\r\n\r\nline two\r\n",
        "\n\nleading and trailing newlines\n\n",
        "\r\n\r\nleading and trailing CRLF\r\n\r\n",
        "",
    ],
    ids=["lf", "crlf", "outer-lf", "outer-crlf", "empty"],
)
@pytest.mark.parametrize("base", [None, "feature/x"])
def test_round_trip(original: str, base: str | None) -> None:
    first = original_idea(compose_body(VALID_DRAFT, original, base))
    assert first == original
    second = original_idea(compose_body(VALID_DRAFT, first, base))
    assert second == original


# --- base_branch_matches ------------------------------------------------------


def test_base_branch_matches_base_branch_in_original_idea_differs() -> None:
    original = "### Base Branch\n\nother/branch\n"
    body = compose_body(VALID_DRAFT, original, "feature/x")
    assert not base_branch_matches(body, "feature/x")


def test_base_branch_matches_malformed_section() -> None:
    body = "### Base Branch\n\nline one\nline two\n"
    assert not base_branch_matches(body, "line one")
    assert not base_branch_matches(body, None)


# --- limit_problems -----------------------------------------------------------


def test_limit_problems_valid_draft() -> None:
    assert not limit_problems(VALID_DRAFT)


def test_limit_problems_missing_draft() -> None:
    assert len(limit_problems("")) == 1
    assert len(limit_problems("  \n")) == 1


def test_limit_problems_four_sentences() -> None:
    draft = VALID_DRAFT.replace(
        "Adds a command. It analyses an issue.",
        "One. Two! Three? Four.",
    )
    assert len(limit_problems(draft)) == 1


def test_limit_problems_empty_summary() -> None:
    draft = VALID_DRAFT.replace("Adds a command. It analyses an issue.\n", "")
    assert len(limit_problems(draft)) == 1


def test_limit_problems_six_questions() -> None:
    questions = "".join(f"{i}. Question {i}?\n   **Answer:**\n" for i in range(1, 7))
    draft = f"## Summary\n\nA.\n\n## Open questions\n\n{questions}\n## Decided\n\n- x\n"
    assert open_question_count(draft) == 6
    assert len(limit_problems(draft)) == 1


def test_limit_problems_six_bullet_questions() -> None:
    questions = "".join(f"- Question {i}?\n  **Answer:**\n" for i in range(1, 7))
    draft = f"## Summary\n\nA.\n\n## Open questions\n\n{questions}\n## Decided\n\n- x\n"
    assert open_question_count(draft) == 6
    assert limit_problems(draft) == [
        "the Open questions section has more than 5 questions"
    ]


@pytest.mark.parametrize(
    "questions",
    [
        "  1. First?\n     **Answer:**\n  2. Second?\n     **Answer:**\n",
        "1) First?\n   **Answer:**\n2) Second?\n   **Answer:**\n",
        "* First?\n  - **Answer:**\n* Second?\n  - **Answer:** yes\n",
    ],
)
def test_open_question_count_list_styles(questions: str) -> None:
    draft = f"## Summary\n\nA.\n\n## Open questions\n\n{questions}\n## Decided\n\n- x\n"
    assert open_question_count(draft) == 2
    assert not limit_problems(draft)


def test_limit_problems_abbreviations_are_not_sentence_ends() -> None:
    draft = VALID_DRAFT.replace(
        "Adds a command. It analyses an issue.",
        "Adds a command, e.g. for triage. It runs by hand, i.e. not on a timer. "
        "It posts one comment.",
    )
    assert not limit_problems(draft)


def test_limit_problems_missing_answer_line() -> None:
    draft = VALID_DRAFT.replace("   **Answer:** yes\n", "")
    assert len(limit_problems(draft)) == 1


def test_limit_problems_missing_required_heading() -> None:
    draft = VALID_DRAFT.replace("## Decided\n\n- Runs by hand.\n", "")
    assert len(limit_problems(draft)) == 1


@pytest.mark.parametrize(
    "forbidden",
    [
        "## Original idea",
        ORIGINAL_START,
        ORIGINAL_END,
        "### Base Branch",
        "---",
        NOTES_HEADING,
    ],
)
def test_limit_problems_forbidden_line(forbidden: str) -> None:
    draft = VALID_DRAFT + f"\n{forbidden}\n"
    assert len(limit_problems(draft)) == 1


def test_limit_problems_old_layout_body_rejected() -> None:
    draft = (
        "## Summary\n\nA.\n\n## Open questions\n\nNone.\n\n## Decided\n\n- x\n\n"
        f"---\n{NOTES_HEADING}\n\n## Decisions\n\n- y\n"
    )
    assert len(limit_problems(draft)) == 2


def test_limit_problems_upper_heading_after_lower_heading() -> None:
    draft = (
        "## Summary\n\nA.\n\n## Open questions\n\nNone.\n\n"
        "## Decisions\n\n- y\n\n## Decided\n\n- x\n"
    )
    problems = limit_problems(draft)
    assert problems == ["upper sections must come before the first lower heading"]


def test_open_question_count() -> None:
    assert open_question_count(VALID_DRAFT) == 2
    assert open_question_count("## Open questions\n\nNone.\n") == 0
    assert open_question_count("no sections") == 0


# --- open_questions_none ------------------------------------------------------


def _with_open_questions(section: str) -> str:
    return f"## Summary\n\nA.\n\n## Open questions\n{section}## Decided\n\n- x\n"


@pytest.mark.parametrize("section", ["None.\n", "\n\nNone.\n\n\n", "\n  None.  \n\n"])
def test_open_questions_none_true(section: str) -> None:
    assert open_questions_none(_with_open_questions(section)) is True


@pytest.mark.parametrize(
    "section",
    [
        "\nShould it run nightly? (default: no)\n\n",
        "\n1. Should it run nightly? (default: no)\n   **Answer:**\n\n",
        "\nNone\n\n",
        "\nNone. More.\n\n",
        "\n",
    ],
)
def test_open_questions_none_false(section: str) -> None:
    assert open_questions_none(_with_open_questions(section)) is False


def test_open_questions_none_without_section() -> None:
    assert open_questions_none("## Summary\n\nA.\n\n## Decided\n\n- None.\n") is False


def test_open_questions_none_ignores_following_section() -> None:
    draft = "## Open questions\n\nNone.\n\n## Decided\n\n- Runs by hand.\n"
    assert open_questions_none(draft) is True


# --- issue_refs ---------------------------------------------------------------


def test_issue_refs() -> None:
    text = "See #12, owner/repo#5, abc#5, (#7) and #12 again; also #3."
    assert issue_refs(text) == [12, 7, 3]
