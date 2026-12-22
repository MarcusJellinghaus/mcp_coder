# Step 13 — Hard-coded label names match the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_13.md`.
> Write the test first; it should pass against the shipped `labels.json`. One commit, checks green.

## Goal

Label names hard-coded for command mapping stay (they don't read the file), and a test
proves they name real workflow labels of the right category.

## WHERE

- New `tests/config/test_label_names_match.py`.
- Sources checked (unchanged): `config/workflow_mapping.py` (`WORKFLOW_MAPPING`, `STEP_OF_LABEL`),
  `workflows/coordinator/command_templates.py` (`PRIORITY_ORDER`), `workflows/pr_health/checks.py`
  (`PR_CREATED_LABEL`).

## WHAT

```python
def test_workflow_mapping_names_match() -> None: ...
def test_priority_order_names_match() -> None: ...
def test_pr_created_label_matches() -> None: ...
```

## HOW

- `labels = load_label_catalogue()` (shipped file; no patching).
- Each test asserts with a message listing the unknown names.

## ALGORITHM

```
for label, cfg in WORKFLOW_MAPPING.items():
    assert labels.statuses[label].category == "bot_pickup"
    assert labels.statuses[cfg["next_label"]].category == "bot_busy"
assert set(PRIORITY_ORDER) <= set(labels.statuses)
assert labels.by_id("pr_created").name == PR_CREATED_LABEL
```

## DATA

none.

## TESTS

- The new file. If an assertion fails against the shipped file, the constant or the file is wrong:
  write one line naming the mismatch to `pr_info/.blocked.txt` and stop (no behaviour change is allowed here).
- `tests/config/test_workflow_mapping.py`: drop any check this file now covers, if it duplicates one.
- Slow / integration tests: none.
