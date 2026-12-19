"""Issue-layout rules of the analyse-issue workflow.

Pure text helpers: no GitHub, git or LLM calls.

Layout written by :func:`compose_body`::

    ## Summary / ## Open questions / ## Decided      (upper part, from the draft)
    ## Original idea
    <!-- original idea: start -->
    <the user's text, byte for byte>
    <!-- original idea: end -->

    ---
    # Implementation notes (written by the LLM)
    ### Base Branch                                   (written by Python)
    ## Decisions / ## Constraints & Rationale / ...   (lower part, from the draft)
"""

import re
from collections.abc import Iterator
from enum import Enum

from ...mcp_workspace_github import parse_base_branch

ORIGINAL_START = "<!-- original idea: start -->"
ORIGINAL_END = "<!-- original idea: end -->"
BASE_BRANCH_HEADING = "### Base Branch"
LOWER_HEADINGS = (
    BASE_BRANCH_HEADING,
    "## Decisions",
    "## Constraints & Rationale",
    "## Implementation approach",
    "## Dependencies / references",
)
UPPER_HEADINGS = ("## Summary", "## Open questions", "## Decided")
ORIGINAL_HEADING = "## Original idea"
NOTES_HEADING = "# Implementation notes (written by the LLM)"
MAX_SUMMARY_SENTENCES = 3
MAX_OPEN_QUESTIONS = 5

HEADING_ORDER_PROBLEM = "upper sections must come before the first lower heading"

_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})(?:\s|$)")
_SENTENCE_END_RE = re.compile(r"[.!?](?:\s|$)")
# Abbreviations whose final period does not end a sentence.
_ABBREVIATION_RE = re.compile(r"\b(?:e\.g|i\.e|cf|vs)\.", re.IGNORECASE)
_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_ANSWER_PREFIX = "**Answer:**"
_ISSUE_REF_RE = re.compile(r"(?<![\w/])#(\d+)\b")


class RunKind(Enum):
    """What kind of run a body calls for."""

    FIRST = "first"
    LATER = "later"
    INVALID = "invalid"


def _lines_with_offsets(body: str) -> Iterator[tuple[int, str]]:
    r"""Yield ``(offset, line)`` for each ``\n``-separated line (``\r`` kept)."""
    offset = 0
    for line in body.split("\n"):
        yield offset, line
        offset += len(line) + 1


def _marker_lines(body: str, marker: str) -> list[tuple[int, str]]:
    """Return ``(offset, line)`` of the lines that consist of ``marker`` only."""
    return [
        (offset, line)
        for offset, line in _lines_with_offsets(body)
        if line.strip() == marker
    ]


def _heading_level(line: str) -> int | None:
    """Return the ATX heading level of ``line``, or None if it is no heading."""
    match = _HEADING_RE.match(line)
    return len(match.group(1)) if match else None


def run_kind(body: str, has_summary_comment: bool) -> RunKind:
    """Classify a body by its original-idea marker lines.

    Only whole lines count as markers; a marker mentioned inline does not.
    Exactly one start line before exactly one end line is a later run. No
    marker lines and no earlier summary comment is a first run. Anything else
    (markers broken, or markers gone after a run) is invalid.

    Returns:
        The run kind.
    """
    starts = _marker_lines(body, ORIGINAL_START)
    ends = _marker_lines(body, ORIGINAL_END)
    if len(starts) == 1 and len(ends) == 1 and starts[0][0] < ends[0][0]:
        return RunKind.LATER
    if not starts and not ends and not has_summary_comment:
        return RunKind.FIRST
    return RunKind.INVALID


def original_idea(body: str) -> str:
    r"""Return the text between the marker lines, unchanged.

    The exact inverse of how :func:`compose_body` inserts the original: the
    slice starts after the line break ending the start-marker line and ends
    before the line break (``\n`` or ``\r\n``) preceding the end-marker line.

    Returns:
        The original idea text, byte for byte.

    Raises:
        ValueError: If the body does not have exactly one start marker line
            before exactly one end marker line.
    """
    starts = _marker_lines(body, ORIGINAL_START)
    ends = _marker_lines(body, ORIGINAL_END)
    if len(starts) != 1 or len(ends) != 1 or starts[0][0] >= ends[0][0]:
        raise ValueError("body has no valid original-idea markers")
    start_offset, start_line = starts[0]
    content_start = start_offset + len(start_line) + 1
    end_offset = ends[0][0]
    content_end = end_offset - 1
    if content_end - 1 >= content_start and body[content_end - 1] == "\r":
        content_end -= 1
    if content_end <= content_start:
        return ""
    return body[content_start:content_end]


def split_first_run(body: str) -> tuple[str, str]:
    """Split a first-run body into ``(original, recognised)``.

    Sections opened by one of :data:`LOWER_HEADINGS` (outside code fences)
    are taken out of the original. ``### Base Branch`` ends at the next
    heading of any level and is dropped (Python writes it itself); the other
    sections end at the next heading of level 1 or 2 and are returned joined
    by blank lines. Everything else stays in the original, in order and
    unchanged except for outer blank lines.

    Returns:
        ``(original, recognised)``.
    """
    original_lines: list[str] = []
    recognised: list[str] = []
    section: list[str] | None = None
    section_is_base = False
    in_fence = False

    def close_section() -> None:
        if section is not None and not section_is_base:
            recognised.append("\n".join(section).strip())

    for line in body.split("\n"):
        if not in_fence:
            level = _heading_level(line)
            if (
                section is not None
                and level is not None
                and (section_is_base or level <= 2)
            ):
                close_section()
                section = None
            if line.rstrip() in LOWER_HEADINGS:
                close_section()
                section = [line]
                section_is_base = line.rstrip() == BASE_BRANCH_HEADING
                continue
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if section is not None:
            section.append(line)
        else:
            original_lines.append(line)
    close_section()

    while original_lines and not original_lines[0].strip():
        original_lines.pop(0)
    original = "\n".join(original_lines).rstrip()
    return original, "\n\n".join(recognised)


def compose_body(draft: str, original: str, base_branch: str | None) -> str:
    """Build the issue body from the LLM draft and the original text.

    The draft is split at its first lower heading (other than Base Branch).
    ``original`` is inserted byte for byte between the marker lines;
    ``### Base Branch`` is written when ``base_branch`` is given.

    Returns:
        The complete issue body.
    """
    lines = draft.split("\n")
    split_at = len(lines)
    for index, line in enumerate(lines):
        if line.rstrip() in LOWER_HEADINGS[1:]:
            split_at = index
            break
    upper = "\n".join(lines[:split_at])
    lower = "\n".join(lines[split_at:])

    base_section = (
        f"{BASE_BRANCH_HEADING}\n\n{base_branch}\n\n" if base_branch is not None else ""
    )
    notes = (base_section + lower.strip()).strip()
    return (
        f"{upper.rstrip()}\n\n{ORIGINAL_HEADING}\n\n"
        f"{ORIGINAL_START}\n{original}\n{ORIGINAL_END}\n\n"
        f"---\n{NOTES_HEADING}\n" + (f"\n{notes}\n" if notes else "")
    )


def _section_lines(lines: list[str], heading: str) -> list[str] | None:
    """Return the lines below ``heading`` up to the next level 1-2 heading."""
    for index, line in enumerate(lines):
        if line.rstrip() == heading:
            section: list[str] = []
            for following in lines[index + 1 :]:
                level = _heading_level(following)
                if level is not None and level <= 2:
                    break
                section.append(following)
            return section
    return None


def _is_answer_line(line: str) -> bool:
    """Return True for an ``**Answer:**`` line, with or without a list marker."""
    item = _LIST_ITEM_RE.match(line)
    text = item.group(1) if item else line
    return text.strip().startswith(_ANSWER_PREFIX)


def _question_lines(lines: list[str]) -> list[int]:
    """Return indices (into ``lines``) of question lines in Open questions.

    Every list item counts (``-``, ``*``, ``+``, ``N.`` or ``N)``, indented or
    not), except ``**Answer:**`` lines.
    """
    for index, line in enumerate(lines):
        if line.rstrip() == "## Open questions":
            found: list[int] = []
            for offset, following in enumerate(lines[index + 1 :], start=index + 1):
                level = _heading_level(following)
                if level is not None and level <= 2:
                    break
                if _LIST_ITEM_RE.match(following) and not _is_answer_line(following):
                    found.append(offset)
            return found
    return []


def open_question_count(draft: str) -> int:
    """Return the number of question list items in ``## Open questions``."""
    return len(_question_lines(draft.split("\n")))


def open_questions_none(draft: str) -> bool:
    """Return True when ``## Open questions`` holds exactly ``None.`` (stripped).

    Stricter than :func:`open_question_count`: a question written as plain
    text instead of a list item makes this False.
    """
    section = _section_lines(draft.split("\n"), "## Open questions")
    if section is None:
        return False
    return "\n".join(section).strip() == "None."


def _questions_without_answer(lines: list[str], questions: list[int]) -> bool:
    """Return True if a question line is not followed by an ``**Answer:**`` line."""
    for index in questions:
        following = next(
            (line for line in lines[index + 1 :] if line.strip()),
            "",
        )
        if not _is_answer_line(following):
            return True
    return False


def _sentence_count(text: str) -> int:
    """Return the number of sentence ends in ``text``.

    The periods of abbreviations such as ``e.g.`` and ``i.e.`` do not count.
    """
    return len(_SENTENCE_END_RE.findall(_ABBREVIATION_RE.sub("", text)))


def limit_problems(draft: str) -> list[str]:
    """Return the layout problems of ``draft``; ``[]`` when acceptable."""
    if not draft.strip():
        return ["the draft is missing"]

    lines = draft.split("\n")
    stripped = [line.strip() for line in lines]
    problems: list[str] = []

    for heading in UPPER_HEADINGS:
        if heading not in stripped:
            problems.append(f"the required heading '{heading}' is missing")

    forbidden = (
        (ORIGINAL_HEADING, f"the draft must not contain '{ORIGINAL_HEADING}'"),
        (ORIGINAL_START, f"the draft must not contain the marker '{ORIGINAL_START}'"),
        (ORIGINAL_END, f"the draft must not contain the marker '{ORIGINAL_END}'"),
        (
            BASE_BRANCH_HEADING,
            f"the draft must not contain '{BASE_BRANCH_HEADING}' (Python writes it)",
        ),
        ("---", "the draft must not contain a '---' separator line (Python adds it)"),
        (
            NOTES_HEADING,
            f"the draft must not contain '{NOTES_HEADING}' (Python adds it)",
        ),
    )
    for text, problem in forbidden:
        if text in stripped:
            problems.append(problem)

    summary = _section_lines(lines, "## Summary")
    if summary is not None:
        summary_text = "\n".join(summary).strip()
        if not summary_text:
            problems.append("the Summary section is empty")
        elif _sentence_count(summary_text) > MAX_SUMMARY_SENTENCES:
            problems.append(
                f"the Summary section has more than {MAX_SUMMARY_SENTENCES} sentences"
            )

    questions = _question_lines(lines)
    if len(questions) > MAX_OPEN_QUESTIONS:
        problems.append(
            f"the Open questions section has more than {MAX_OPEN_QUESTIONS} questions"
        )
    if _questions_without_answer(lines, questions):
        problems.append("every question line must be followed by an '**Answer:**' line")

    lower_positions = [i for i, text in enumerate(stripped) if text in LOWER_HEADINGS]
    upper_positions = [i for i, text in enumerate(stripped) if text in UPPER_HEADINGS]
    if lower_positions and any(i > lower_positions[0] for i in upper_positions):
        problems.append(HEADING_ORDER_PROBLEM)

    return problems


def base_branch_matches(body: str, expected: str | None) -> bool:
    """Return True if the body's Base Branch section parses to ``expected``."""
    try:
        return parse_base_branch(body) == expected
    except ValueError:
        return False


def issue_refs(body: str) -> list[int]:
    """Return the ``#N`` issue numbers in ``body``, in order, without duplicates.

    ``owner/repo#N`` and ``word#N`` are not references to this repository.
    """
    numbers: list[int] = []
    for match in _ISSUE_REF_RE.finditer(body):
        number = int(match.group(1))
        if number not in numbers:
            numbers.append(number)
    return numbers
