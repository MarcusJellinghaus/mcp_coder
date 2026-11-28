# Step 3 — `ReviewConfig.stage_label` and the round-label builder

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write the tests first, then the implementation. Run pylint, mypy and the fast
> unit tests (see CLAUDE.md); all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/review/config.py`
- `tests/workflows/review/test_config.py`

## WHAT

```python
@dataclass(frozen=True)
class ReviewConfig:
    name: str
    display_name: str
    stage_label: str          # new, required; placed after display_name
    ...

    def round_label(self, run_number: int, round_number: int) -> str:
        """Return the commit stage label of one review round."""
```

- `REVIEW_IMPLEMENTATION.stage_label = "Code review"`
- `REVIEW_PLAN.stage_label = "Plan review"`
- Docstring `Attributes:` entry: stage label in front of the lane's commit
  headers; `display_name` stays for issue comments and the handoff Stage field.

## HOW

Required field (no default) must come before the defaulted fields; no test
constructs `ReviewConfig` directly, so nothing else breaks. This is the only
place the `<lane>[ <run>] round <r>` format is built.

## ALGORITHM

```
run = f" {run_number}" if run_number > 1 else ""
return f"{self.stage_label}{run} round {round_number}"
```

## DATA

`round_label` → `str`, e.g. `"Plan review round 2"`, `"Code review 2 round 1"`.

## Tests (`tests/workflows/review/test_config.py`)

- `REVIEW_PLAN.stage_label == "Plan review"`,
  `REVIEW_IMPLEMENTATION.stage_label == "Code review"`.
- `REVIEW_PLAN.round_label(1, 3) == "Plan review round 3"`.
- `REVIEW_IMPLEMENTATION.round_label(2, 1) == "Code review 2 round 1"`.
- `display_name` values unchanged (`"Plan Review"`, `"Implementation Review"`).
