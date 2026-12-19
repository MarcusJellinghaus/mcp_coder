# Step 1 — Issue layout helpers (`body.py`) and the `parse_base_branch` export

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the code. Keep `body.py` pure: no GitHub, git or
> LLM calls. One commit for this step.

## Precondition

`from mcp_workspace.github_operations.issues.base import parse_base_branch`
must import. If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py` — import `parse_base_branch` from
  `mcp_workspace.github_operations.issues.base`, add `"parse_base_branch"` to
  `__all__` (section "Base branch detection").
- `tests/test_mcp_workspace_github_smoke.py` — count `61` → `62`; add a test
  that `parse_base_branch` is importable and in `__all__`.
- `src/mcp_coder/workflows/analyse_issue/__init__.py` — package docstring only
  (the export of the entry point comes in step 7).
- `src/mcp_coder/workflows/analyse_issue/body.py` — new.
- `tests/workflows/analyse_issue/__init__.py`, `tests/workflows/analyse_issue/test_body.py` — new.

## WHAT (`body.py`)

```python
ORIGINAL_START = "<!-- original idea: start -->"
ORIGINAL_END = "<!-- original idea: end -->"
LOWER_HEADINGS = ("### Base Branch", "## Decisions", "## Constraints & Rationale",
                  "## Implementation approach", "## Dependencies / references")
UPPER_HEADINGS = ("## Summary", "## Open questions", "## Decided")
NOTES_HEADING = "# Implementation notes (written by the LLM)"
MAX_SUMMARY_SENTENCES = 3
MAX_OPEN_QUESTIONS = 5

class RunKind(Enum): FIRST, LATER, INVALID

def run_kind(body: str, has_summary_comment: bool) -> RunKind
def original_idea(body: str) -> str
def split_first_run(body: str) -> tuple[str, str]
def compose_body(draft: str, original: str, base_branch: str | None) -> str
def limit_problems(draft: str) -> list[str]
def open_question_count(draft: str) -> int
def base_branch_matches(body: str, expected: str | None) -> bool
def issue_refs(body: str) -> list[int]
```

## ALGORITHM

- `run_kind`: a line counts as a marker only when the whole line, after
  `strip()`, equals `ORIGINAL_START` or `ORIGINAL_END`; a line that merely
  contains a marker (e.g. an inline mention in backticks) does not count.
  Exactly one start and one end, start before end → `LATER`; no markers and
  `not has_summary_comment` → `FIRST`; anything else → `INVALID`.
- `original_idea`: the slice of `body` from just after the line break that
  ends the start-marker line up to the line break (`\n` or `\r\n`, excluded)
  that precedes the end-marker line, unchanged (no strip, no line-ending
  change). Only called for `LATER`. This is the exact inverse of how
  `compose_body` inserts `original`.
- `split_first_run`: walk lines, toggling an "in code fence" flag on lines
  starting with ```` ``` ````; a line equal to one of `LOWER_HEADINGS` (after
  `rstrip`) outside a fence opens a recognised section. `### Base Branch` ends
  at the next heading line of any level; the others at the next heading of
  level ≤ 2. Recognised sections except Base Branch go to `recognised`
  (joined with blank lines); Base Branch is dropped (Python rewrites it);
  everything else, in order and unchanged, is `original` (outer blank lines
  stripped).
- `compose_body`: split `draft` at the first line equal to one of the lower
  headings (other than Base Branch) into `upper` / `lower`; return
  `upper.rstrip() + "\n\n## Original idea\n\n" + START + "\n" + original +
  "\n" + END + "\n\n---\n" + NOTES_HEADING + "\n\n" + base_branch_section +
  lower.strip() + "\n"`, where `base_branch_section` is
  `"### Base Branch\n\n<value>\n\n"` or `""`. Note the blank line before `---`.
- `limit_problems` (fixed English texts, one per problem): draft missing; a
  required upper heading missing; draft contains `## Original idea`, a marker,
  `### Base Branch`, a `---` separator line (whole line after `strip()`) or
  `NOTES_HEADING` (`compose_body` adds the last two itself); Summary has more than 3 sentences (count of
  `[.!?](\s|$)` in the section) or is empty; more than 5 question lines
  (`^\d+\. ` in the Open questions section); a question line not followed by a
  `**Answer:**` line; an upper heading (`## Summary`, `## Open questions`,
  `## Decided`) that comes after the first lower heading (e.g. `## Decisions`)
  → "upper sections must come before the first lower heading" (otherwise
  `compose_body` would put them below the rule).
- `base_branch_matches`: `parse_base_branch(body) == expected`; any
  `ValueError` → False.
- `issue_refs`: numbers of `(?<![\w/])#(\d+)\b`, in order, de-duplicated.

## DATA

- `split_first_run` → `(original, recognised)`; both `str`.
- `limit_problems` → `[]` when the draft is acceptable.

## Tests (write first)

- `run_kind`: first run; later run with and without a summary comment; markers
  reversed, duplicated, only one, markers missing but summary comment → `INVALID`;
  a body that mentions both markers inline (e.g. "use `<!-- original idea: start -->`
  and `<!-- original idea: end -->`", as #1933 does) without marker lines →
  `FIRST`, not `INVALID`.
- `original_idea` keeps `##` headings and CRLF line endings untouched.
- `split_first_run`: each of the five headings moves; a `## Decisions` line
  inside a code fence stays in the original; Base Branch is dropped; unknown
  `##` sections stay in the original.
- `compose_body`: original inserted byte for byte (CRLF kept); blank line before
  `---`; Base Branch written when given, absent when `None`;
  `base_branch_matches(compose_body(...), "feature/x")` is True.
- Round trip (parametrized): `original_idea(compose_body(draft, original, base))
  == original` for an `original` with LF, with CRLF line endings, and with
  leading and trailing newlines; applying compose → extract twice in a row
  still returns `original` unchanged (repeated runs never alter the section).
- `base_branch_matches`: a `### Base Branch` inside the original idea that
  differs from the expected value → False; malformed section → False.
- `limit_problems`: 4 sentences, 6 questions, missing Answer line, forbidden
  heading, missing draft, a `---` separator line, the `NOTES_HEADING` — each
  gives one problem; a draft copied from an old-layout body like #1933 (with
  `---` and `# Implementation notes (written by the LLM)`) is rejected; a
  draft with `## Decisions` before `## Decided` gives the heading-order
  problem; a valid draft gives `[]`.
- `issue_refs`: ignores `owner/repo#5` and `abc#5`, keeps order, de-duplicates.
- Smoke test: count 62, `parse_base_branch` in `__all__`.
