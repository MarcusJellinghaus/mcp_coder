# Step 1 — The `status-` prefix rule lives once, in `config`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

One definition of "is this a workflow (`status-*`) label". Every site that checks the
prefix itself uses it. This stays a different question from "is the label defined in
`labels.json`" (the hub deliberately flags unknown `status-*` labels).

## WHERE

- `src/mcp_coder/config/label_config.py` — add the three functions (near the top, after `ATTENTION_LEVELS`).
- Sites switched (each replaces its own `startswith("status-")` / `status_labels` import):
  - `jenkins_operations/console_log.py` — delete `status_labels`; its two internal calls import it from config.
  - `hub/core/labels.py` — `non_status_labels` and the `status_labels` import are removed; `short_name` stays here until step 2.
  - Hub importers of `console_log.status_labels` or `hub.core.labels.non_status_labels`:
    `hub/core/dependency_chart.py`, `links.py`, `assess/next_action.py`, `assess/status.py`,
    `assess/whose_turn.py`, `rows/basic.py`, `rows/extra_labels.py`, `actions/extra_labels.py`,
    `watch/labels.py`.
  - Own prefix checks: `hub/core/cycles/launch_bot.py:122`, `hub/core/sources/build_refresh.py:94`,
    `services/branch_info.py:60`, `services/issue_timeline/timeline.py` (`STATUS_PREFIX` constant and its use),
    `workflows/coordinator/cycle.py:127`, `workflows/vscodeclaude/assessment.py:476`,
    `workflows/vscodeclaude/status.py:81,102`, `workflow_utils/issue_helpers.py:58`,
    `cli/commands/define_labels_sync.py:102`.
- `removeprefix("status-")` in `hub/core/dependency_chart.py:133` and `hub/core/columns/basic.py:133`
  is display formatting, not the check; leave it.

## WHAT

```python
def is_status_label(name: str) -> bool:
    """Return whether ``name`` is a workflow label by its ``status-`` prefix."""

def status_labels(names: Iterable[str]) -> list[str]:
    """Return the ``status-*`` labels of ``names``, in order."""

def non_status_labels(names: Iterable[str]) -> tuple[str, ...]:
    """Return the labels that are not ``status-*`` labels, in order."""
```

## HOW

- `from collections.abc import Iterable` in `label_config.py`; no other new imports (config stays a leaf).
- Callers: `from mcp_coder.config.label_config import is_status_label, status_labels, non_status_labels`
  (relative `...config.label_config` where the module already imports relatively).
- `status_labels` accepts any iterable, so callers passing `issue["labels"]` need no `list(...)`.
- `cycle.py`: the change replaces a `startswith` call in place; the file must not grow.

## ALGORITHM

```
STATUS_PREFIX = "status-"   # private: _STATUS_PREFIX
is_status_label(name):     return name.startswith(_STATUS_PREFIX)
status_labels(names):      return [n for n in names if is_status_label(n)]
non_status_labels(names):  return tuple(n for n in names if not is_status_label(n))
```

## DATA

`bool`, `list[str]`, `tuple[str, ...]` as above; order preserved.

## TESTS

- New `tests/config/test_status_labels.py`: prefix true/false (`"status-01:created"`,
  `"my-status-label"`, `"Status-01"` is not one — case matters as today), order kept,
  `non_status_labels` cases moved from `tests/hub/core/test_labels.py`
  (`test_non_status_labels_drops_status_labels_keeping_order`).
- `tests/jenkins_operations/test_console_log.py`: drop the direct `status_labels` tests (moved);
  keep the `current_status` tests.
- `tests/hub/core/test_labels.py`: remove the moved `non_status_labels` test and its import.
- Any test importing `status_labels` from `console_log` or `non_status_labels` from `hub.core.labels`
  imports it from `mcp_coder.config.label_config` (search both names under `tests/`).
- Slow / integration tests: none.
