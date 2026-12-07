# Step 1 — `attention` label data, validator and accessor

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> TDD: write the tests listed below first, then the implementation. Keep the
> change minimal. Run pylint, mypy, ruff, vulture and the fast pytest run
> (CLAUDE.md marker list, `-n auto`); all must pass. Format with
> `run_format_code`. One commit: "feat(labels): add attention field to workflow labels".

## WHERE

- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/config/labels_schema.md`
- `tests/config/test_label_config.py`

## WHAT

```python
# label_config.py
ATTENTION_LEVELS: tuple[str, ...] = ("yellow", "red", "dark_red")

def _validate_attention(labels: list[dict[str, Any]]) -> None:
    """Check that ``attention``, when present, is one of ATTENTION_LEVELS.

    Raises:
        ValueError: naming the label's internal_id and the bad value.
    """

def get_label_attention(labels_config: dict[str, Any]) -> dict[str, str]:
    """Return internal_id -> attention level for labels that set ``attention``."""
```

## HOW

- `validate_labels_config()` calls `_validate_attention(labels)` (after
  `_validate_promotions`); add to its docstring list:
  `11. "attention", when present, is "yellow", "red" or "dark_red"`.
- `labels.json` — add `"attention"` to these `workflow_labels` entries (by
  `internal_id`):
  - `"yellow"`: `merge_conflict`, `fixing_merge_conflict`, `failing_ci`, `fixing_ci`
  - `"red"`: `pr_review_comments` and every `"failure": true` label except
    `merge_failed` (`merge_conflict_failed`, `pr_merge_conflict`,
    `ci_fix_failed`, `pr_ci_failed`, all `03f*`, `06f*`, `09f*`, `14f*`, `17f*`)
  - `"dark_red"`: `merge_failed`
  - no other label gets the field.
- `labels_schema.md`, "Per-label Fields" table, new row after `failure`:
  `| \`attention\` | string | no | Hub row attention: \`yellow\` (automation handles it), \`red\` (needs a human, a process covers it), \`dark_red\` (no process, look). Absent = no attention from the label. Not sent to GitHub. |`
- `define_labels.py` is unchanged (sends only name, colour, description).

## ALGORITHM

```
for label in labels:
    value = label.get("attention")
    if value is not None and value not in ATTENTION_LEVELS:
        raise ValueError(f"Label '{label['internal_id']}': attention '{value}' must be one of yellow, red, dark_red")
```

## DATA

- `get_label_attention(bundled)["merge_failed"] == "dark_red"`;
  labels without the field are absent from the dict.

## Tests (`tests/config/test_label_config.py`)

- `TestValidateLabelsConfig`: a config with `"attention": "orange"` raises
  `ValueError` mentioning the label id; each of the three valid values passes;
  a label without the field passes.
- Bundled config: every `"failure": true` label has an `attention`; the four
  yellow ids are `"yellow"`, `pr_review_comments` is `"red"`, `merge_failed`
  is `"dark_red"`; `pr_created` / `created` have none; the bundled config
  validates.
- `get_label_attention` on a small config returns only the labels that set it.
