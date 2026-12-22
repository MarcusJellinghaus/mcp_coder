# Step 5 — Lookups by id and promotion targets: `label_transitions`, `analyse_issue`, `pr_health/checks`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

id ↔ name and a label's `/approve` targets are answered by the model. The workflow-side
readers (`label_transitions`, through which all workflows change labels, plus
`analyse_issue` and `pr_health/checks`) stop reading raw config.

## WHERE

- `config/label_config.py` — `StatusInfo.promotes_to`, `StatusInfo.promotes_to_when_blocked`;
  `LabelCatalogue.by_id`. (`promotions()` lands in step 6 with its first user.)
- `workflow_utils/label_transitions.py` — Step 4/5 of `update_workflow_label`.
- `workflows/analyse_issue/approval.py` — `approval_targets` (line ~124) and the run check (line ~257, 286).
- `workflows/analyse_issue/definition.py` — `busy_label_name`.
- `workflows/analyse_issue/steps.py` — status ids of the issue (line ~180).
- `workflows/pr_health/checks.py` — `label_names[...]` (line ~144), inside the existing `try`.
- `get_promotions` stays in `label_config.py` until its last raw users (steps 6, 7, 10) switch.

## WHAT

```python
@dataclass(frozen=True)
class StatusInfo:
    ...
    promotes_to: str | None = None
    promotes_to_when_blocked: str | None = None

class LabelCatalogue:
    def by_id(self, internal_id: str) -> StatusInfo:
        """Return the workflow label with this internal id; KeyError when unknown."""
```

## HOW

- `_status_info` reads `promotes_to` / `promotes_to_when_blocked` as `str | None`: `_validate_shape`
  (step 3) already rejects a non-str value with `ValueError`, so a list never reaches `_validate_promotions`.
- No extra lookup field: `by_id` scans `statuses.values()`; raise `KeyError(internal_id)` when absent
  (same as today's `id_to_name[...]`).
- Must-exist lookups by name use `catalogue.statuses[name]`; optional ones `catalogue.status(name)`.
- `label_transitions.update_workflow_label`:
  `labels = load_label_catalogue()` inside the existing `try`; look up both ids with
  `by_id` in a `try/except KeyError` that logs the same "Label ID '…' not found in configuration.
  Available IDs: […]" error and returns `False`; `labels_to_clear = set(labels.statuses) - {to_name}`.
  A broken file now raises `ValueError` inside the outer `try` → logged, returns `False` (accepted).
- `approval.approval_targets`: `current = labels.by_id(SUCCESS_LABEL_ID)`; raise `ValueError` when
  `current.promotes_to_when_blocked is None`; return
  `labels.statuses[current.promotes_to].internal_id, labels.statuses[current.promotes_to_when_blocked].internal_id`.
- `approval` run check: `busy_name = labels.by_id(...).name`; `status_labels = [n for n in written["labels"] if n in labels.statuses]`;
  `label_name = labels.by_id(decision.label_id).name if decision.label_id else ""`.
- `definition.busy_label_name(label_id)`: `return load_label_catalogue().by_id(label_id).name`.
- `steps.py`: `status_ids = [info.internal_id for name in issue["labels"] if (info := labels.status(name))]`.
- `pr_health/checks.py`: `labels = load_label_catalogue()` (it already loads it for ignore matching since step 4);
  `labels.by_id("pr_review_comments").name`, `labels.by_id("pr_created").name`.

## ALGORITHM

```
by_id(internal_id):
    for info in self.statuses.values():
        if info.internal_id == internal_id: return info
    raise KeyError(internal_id)
```

## DATA

`StatusInfo` (must exist) from `by_id`; `promotes_to` / `promotes_to_when_blocked` are label names or `None`.

## TESTS

- `tests/config/test_label_catalogue.py`: `by_id` hit and `KeyError`; `promotes_to*` read, `None`
  when absent; shipped file: `status-01:created` promotes to `status-02:awaiting-planning`
  / `status-01b:analysed-awaiting-blocker`.
- `tests/config/test_label_validation_strict.py`: a list-valued `promotes_to` still raises `ValueError`
  (the case added in step 3) now that the field is read into `StatusInfo`.
- `tests/workflow_utils/test_label_transitions.py`, `test_label_transitions_levels.py`: patch
  `label_transitions.load_label_catalogue` (or use the shipped labels) instead of the raw loader;
  unknown id → `False` with the same log message; a builder `ValueError` → `False`.
- `tests/workflows/analyse_issue/test_approval_check.py`, `test_definition.py`, `test_finish.py`,
  `test_steps.py`; `tests/workflows/pr_health/test_checks*.py`.
- `tests/workflows/{create_plan,create_pr,fix_ci,fix_conflict,implement}/test_output_lines.py` patch the
  label loaders used by `label_transitions`: switch them to `load_label_catalogue`.
- Slow / integration tests: none.
