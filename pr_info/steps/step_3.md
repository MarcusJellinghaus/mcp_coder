# Step 3 — Facts from the analysis: verdict `dismiss` and "no open questions"

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`. Write or update the tests first, then
make them pass. Change nothing outside this step. Finish with one commit.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/llm.py`
- `src/mcp_coder/workflows/analyse_issue/body.py`
- Tests: `tests/workflows/analyse_issue/test_llm.py`, `tests/workflows/analyse_issue/test_body.py`

## WHAT

```python
# llm.py
@dataclass(frozen=True)
class AnalysisResult:
    draft: str
    questions_left_out: int
    dismissed: bool = False   # True only when the supervisor's verdict was "dismiss"

# in analyse(): on dismiss
return AnalysisResult(draft, 0, dismissed=True)
# escalate and the round cap keep dismissed=False

# body.py
def open_questions_none(draft: str) -> bool:
    """Return True when ``## Open questions`` holds exactly ``None.`` (stripped)."""
```

## ALGORITHM (`open_questions_none`)

```
lines = draft.split("\n")
section = _section_lines(lines, "## Open questions")
if section is None: return False
return "\n".join(section).strip() == "None."
```

A question written as plain text (not a list item) makes this False, unlike `open_question_count`.

## Tests first

- `test_llm.py`: dismiss in round 1 → `dismissed is True`; escalate → False; the round cap → False.
- `test_body.py`:
  - `None.` → True, also with blank lines around it.
  - A plain-text question → False.
  - A list item → False.
  - `None` without the period → False.
  - `None. More.` → False.
  - No section → False.
  - The section followed by `## Decided` → only its own text counts.

## DATA

`AnalysisResult.dismissed: bool`; `open_questions_none(draft) -> bool`.
