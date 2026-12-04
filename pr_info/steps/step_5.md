# Step 5 — `workflow_utils`: `ignore_reasons` for the watcher's ignore rule

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`)
only. TDD: tests first, then code. Run the summary's checks, then commit.

## WHERE

- Modified: `src/mcp_coder/workflow_utils/issue_helpers.py`, `tools/jenkins_watch_labels.py`
- Tests: `tests/workflow_utils/test_issue_helpers.py`, `tests/tools/test_jenkins_watch_labels.py`

## WHAT

```python
def ignore_reasons(
    label_names: Iterable[str], blocked: bool, ignore_labels: Iterable[str]
) -> list[str]: ...
```

Add to `__all__`. Update the module docstring topic line if needed.

## HOW

- `ignore_reason(issue, ignore_labels)` delegates:
  `reasons = ignore_reasons(issue["labels"], has_open_blocker(issue), ignore_labels)`;
  `return reasons[0] if reasons else None` (same result as today: first matching label
  as written, else `BLOCKED_BY_DEPENDENCY`).
- `tools/jenkins_watch_labels.py`:
  - `ignored_names(labels, read)` → `[]` for `read is None`, else
    `ignore_reasons(read.names, read.dependency_blocked, labels.ignore)`
    (`labels.ignore` keys are lower-cased names; matching is case-insensitive).
  - delete the `DEPENDENCY_BLOCKED` constant (the shared `BLOCKED_BY_DEPENDENCY` has the
    same text, so output doesn't change) and the `ignore_labels` helper if nothing else
    uses it;
  - replace the wrong docstring note ("inlined … tool env's mcp-coder") with: the rule
    is `workflow_utils.issue_helpers.ignore_reasons`, shared with the coordinator.

## ALGORITHM

```
ignore = {name.lower() for name in ignore_labels}
reasons = [name for name in label_names if name.lower() in ignore]
if blocked: reasons.append(BLOCKED_BY_DEPENDENCY)
return reasons
```

## DATA

`ignore_reasons(["bug", "Overview"], True, ["overview"]) == ["Overview", "blocked by dependency"]`;
`ignore_reasons(["bug"], False, ["overview"]) == []`.

## Tests (first)

- `test_issue_helpers.py`: `ignore_reasons` — several ignore labels kept in issue order
  and spelling, blocker appended last, case-insensitive match, empty; existing
  `ignore_reason` tests stay green.
- `test_jenkins_watch_labels.py`: the `ignore_labels` assertion (around line 383) moves into
  an `ignored_names` test; the `ignored_names` tests stay green with the expected
  `"blocked by dependency"` text.

## Commit

`refactor(workflow_utils): share the ignore rule with the Jenkins watcher`
