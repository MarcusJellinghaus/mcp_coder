# Step 6: vscodeclaude assessment carries the blocker label and the native flag

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`). Implement step 6 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy, lint-imports and `check_file_size` (`assessment.py` must stay below 750
> lines). Fix until all pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/assessment.py` (`IssueFacts`, `assess_issue_state`,
  `_ineligibility_reasons`, `_issue_facts`)
- `src/mcp_coder/workflows/vscodeclaude/types.py` (`IssueState`, `SessionAssessment._flatten`)
- `tests/workflows/vscodeclaude/conftest.py` (`make_issue_facts`)
- `tests/workflows/vscodeclaude/test_assessment_issue_facts.py`
- `tests/workflows/vscodeclaude/test_assessment_layers.py`

## WHAT

New trailing fields with defaults, so existing constructors keep working:

```python
# IssueFacts (assessment.py) and IssueState (types.py), after stale_target
blocked_label: str | None = None   # matching ignore label, as written on the issue
dependency_blocked: bool = False   # open native "blocked by" issue
```

- `assess_issue_state(issue_facts) -> IssueState`: passes both fields through. `is_eligible`
  is unchanged: it does **not** read `dependency_blocked`.
- `_ineligibility_reasons(issue_state) -> str`: the label case reads
  `blocked (label: <blocked_label>)`; plain `blocked` when `blocked_label` is None. Update the
  docstring example to `"stale, blocked (label: wait)"`.
- `_issue_facts(...) -> IssueFacts`: fills both fields.
- `SessionAssessment._flatten`: add `"blocked_label"` and `"dependency_blocked"` to the
  hand-written `issue_state` dict, so the audit and `--explain` show them.

## HOW

- `assessment.py`: add `from ...workflow_utils.issue_helpers import has_open_blocker`.
- In `_issue_facts`, inside `if issue is not None:`:

```python
blocked_label = get_matching_ignore_label(issue["labels"], ignore_labels)
is_blocked = blocked_label is not None
dependency_blocked = has_open_blocker(issue)
```

  Initialise `blocked_label = None` and `dependency_blocked = False` next to the other flags.
  `dependency_blocked` must **not** enter the `is_unassigned` condition or the `is_stale`
  `and`-chain: otherwise a natively blocked session would never be marked stale or unassigned and
  never deleted. `has_open_blocker` is called separately from the label check because both flags
  can be true.
- The all-clear `IssueFacts(...)` in `build_assessments` needs no change (defaults).
- Keep additions small: `assessment.py` is 664 lines.

## ALGORITHM

```
_issue_facts:
    blocked_label = get_matching_ignore_label(labels, ignore_labels); is_blocked = blocked_label is not None
    dependency_blocked = has_open_blocker(issue)
    is_unassigned / is_stale computed exactly as before (no dependency_blocked)
    return IssueFacts(..., blocked_label=blocked_label, dependency_blocked=dependency_blocked)
```

## DATA

`_flatten()["issue_state"]` gains `"blocked_label": str | None` and
`"dependency_blocked": bool`.

## TESTS (written first)

`conftest.py`: `make_issue_facts` gains keyword args `blocked_label: str | None = None` and
`dependency_blocked: bool = False`, passed through.

`test_assessment_issue_facts.py`:
1. Parametrized over `BLOCKER_CASES`, issue `_make_issue`-style via
   `make_issue_data(number=42, labels=["status-07:code-review", *extra_labels],
   assignees=["testuser"], url="", **fields)`, `ignore_labels={"blocked"}`, `is_session_stale`
   patched to False: assert `facts.is_blocked is bool(extra_labels)`,
   `facts.blocked_label == ("blocked" if extra_labels else None)`,
   `facts.dependency_blocked is ((fields.get("blocked_by_open") or 0) > 0)`.
2. Natively blocked only, `is_session_stale` patched to True: `facts.is_stale is True` and the
   patch was called (the native flag does not short-circuit staleness).
3. Natively blocked only, assignees `[]`: `facts.is_unassigned is True`.

`test_assessment_layers.py`:
4. `assess_issue_state(make_issue_facts(dependency_blocked=True))`: `is_eligible is True`,
   `dependency_blocked is True`.
5. `assess_issue_state(make_issue_facts(is_blocked=True, blocked_label="wait"))`: `blocked_label
   == "wait"`; `_ineligibility_reasons` of it is `"blocked (label: wait)"`.
6. `make_sample_assessment()`-style assessment with `dependency_blocked=True` and
   `blocked_label="wait"`: `_flatten()["issue_state"]` contains both keys; `to_explain()` contains
   `dependency_blocked: True`.

## Commit message

`feat(vscodeclaude): record label and native blockers in the assessment`
