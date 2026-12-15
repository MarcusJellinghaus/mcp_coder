# Step 2: Review definition (`definition.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`. Write the tests first (`tests/workflows/review/test_definition.py`), then `src/mcp_coder/workflows/review/definition.py`. Nothing uses the new module yet. Produce one commit.

## WHERE

- New: `src/mcp_coder/workflows/review/definition.py`
- New: `tests/workflows/review/test_definition.py`

## WHAT

```python
@dataclass(frozen=True, kw_only=True)
class ReviewDefinition(WorkflowDefinition):
    """Review's workflow definition; carries the lane's ReviewConfig."""
    config: ReviewConfig


def review_definition(config: ReviewConfig) -> ReviewDefinition: ...


def review_config(run: RunContext) -> ReviewConfig: ...
```

## HOW

- Imports: `WorkflowDefinition` and `RunContext` from `mcp_coder.workflow_utils.runtime`; `ReviewConfig` from `.config`.
- `kw_only=True` is required: the base class has defaulted fields, and `config` has no default.
- `review_definition` builds the definition from the lane config. Both lanes go through it: `REVIEW_PLAN` and `REVIEW_IMPLEMENTATION`.
- `review_config` is the typed accessor that steps use. The run context itself never carries the lane config.

## ALGORITHM

```
review_definition(config):
    return ReviewDefinition(display_name=config.display_name,
        busy_label_id=config.busy_label_id, failure_labels=config.failure_labels,
        step_texts={}, config=config)
        # success_label_id, failed_parts, crashed_parts and end_line keep their None defaults
review_config(run):
    if not isinstance(run.definition, ReviewDefinition): raise TypeError(...)
    return run.definition.config
```

## DATA

- `ReviewDefinition`: frozen; `success_label_id is None` (the script sets the final label), `end_line is None`, `crashed_parts is None`, `failed_parts is None`, `step_texts == {}`.
- `review_config(run)` returns the `ReviewConfig` instance it was built from (identity).

## Tests (`test_definition.py`, write first)

- For both `REVIEW_PLAN` and `REVIEW_IMPLEMENTATION` (parametrize): `display_name`, `busy_label_id` and `failure_labels` equal the config's; `"general"` is in `failure_labels`; `success_label_id`, `end_line` and `crashed_parts` are `None`.
- `review_config(run)` returns the same config object for a `RunContext` built with `review_definition(config)`.
- `review_config` raises `TypeError` for a `RunContext` whose definition is a plain `WorkflowDefinition`.
