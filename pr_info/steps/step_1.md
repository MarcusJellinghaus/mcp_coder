# Step 1 — `commit_changes` label and copied-label stripping

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the implementation. Run pylint, mypy and the fast
> unit tests (see CLAUDE.md); all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflow_steps/commit.py`
- New test file: `tests/workflow_steps/test_commit_label.py`

## WHAT

```python
_COPIED_STAGE_LABEL = re.compile(
    r"^(?:implement(?: step \d+(?:/\d+)?)?|(?:plan|code) review(?: \d+)? round \d+): ",
    re.IGNORECASE,
)

def _apply_label(message: str, label: str) -> str: ...

def commit_changes(
    project_dir: Path,
    provider: str = "claude",
    *,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    label: str | None = None,
) -> bool: ...
```

- `label` is passed without separator (e.g. `"Implement step 3/15"`).
- Comment on `_COPIED_STAGE_LABEL`: the lane names mirror
  `ReviewConfig.stage_label`; `workflow_steps` cannot import `workflows`.

## HOW

- In `commit_changes`, after the message is final (prepared file, LLM, or
  `FALLBACK_COMMIT_MESSAGE` fallback) and before `commit_all_changes`:
  `if label: commit_message = _apply_label(commit_message, label)`.
- `FALLBACK_COMMIT_MESSAGE` text stays unchanged. No label → no change.
- Update the `commit_changes` docstring (`label` arg).

## ALGORITHM

```
first, sep, rest = message.partition("\n")
first = _COPIED_STAGE_LABEL.sub("", first, count=1)
return f"{label}: {first}{sep}{rest}"
```

## DATA

`_apply_label` returns the full message string; body lines are untouched.

## Tests (`tests/workflow_steps/test_commit_label.py`)

Patch `commit_all_changes`, `_tree_is_clean` (→ False) and
`generate_commit_message_with_llm` in `mcp_coder.workflow_steps.commit`
(same targets as `tests/workflow_steps/test_commit.py`).

- Prepared message file `feat(x): add y\n\nbody` + `label="Implement step 3/15"`
  → committed `Implement step 3/15: feat(x): add y\n\nbody`.
- LLM message + label → prefixed first line.
- LLM failure + label → `f"<label>: {FALLBACK_COMMIT_MESSAGE}"`.
- No label → message committed unchanged (prepared file and LLM).
- Stripping (parametrized, label `"Implement step 3/15"`): `Implement: feat: a`,
  `implement step 2: feat: a`, `Implement step 2/15: feat: a`,
  `Plan review round 2: docs: a`, `Code review 2 round 1: fix: a` → all
  committed as `Implement step 3/15: <type>: a`.
- `feat(implement): a` and `Implementation: a` are not stripped.
