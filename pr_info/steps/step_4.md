# Step 4 — Ignore-label matching through the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The ignore-label rules (case-insensitive match, issue order, epic flag) exist once, in
`LabelCatalogue`. `ignore_reasons` stays in `workflow_utils` (it also covers blockers) but
its label matching comes from the model. Every caller passes the catalogue instead of a list of names.

## WHERE

- `config/label_config.py` — `LabelCatalogue` changes (below); `catalogue_from_config` builds the
  `IgnoreLabel` tuple itself; delete `get_ignore_label_names`, `ignore_labels_by_name`,
  `get_epic_label_names` once unused (`get_ignore_label_specs` and `get_ignore_status_label_names`
  stay for `define-labels` until step 10).
- `workflow_utils/issue_helpers.py` — `ignore_reason`, `ignore_reasons` signatures.
- Callers of `ignore_reason(s)`:
  - hub: `hub/core/dependency_chart.py:200`, `links.py:205`, `assess/awaiting_blocker.py:62`,
    `assess/hold.py:107` (and its `ignore_specs.get(name.lower())` → `ignore_label(name)`),
    `assess/priority.py:34`, `assess/pr_cell.py:111`, `assess/whose_turn.py:108`,
    `cycles/launch_bot.py:326-339` (raw `get_ignore_label_names(load_labels_config(...))` → `load_label_catalogue()`,
    keep the `except ValueError` that skips the waiting rule).
  - `hub/core/watch/epic_run.py` — `_is_epic` deleted, use `labels.has_epic_label(issue["labels"])`.
  - `hub/ui/legend.py:171` — iterate `catalogue.ignore_labels` (now the specs, file order).
  - `workflows/coordinator/core.py` (two `ignore = {...lower()...}` blocks), `park.py`, `issue_stats.py`
    (log line lists `[spec.name for spec in catalogue.ignore_labels]`).
  - `workflows/pr_health/checks.py:130` (inside the existing `try`).
  - `workflows/vscodeclaude/issues.py` — delete `get_ignore_labels` and `get_matching_ignore_label`.
    Only `_is_issue_eligible` takes the catalogue (replacing its `ignore_labels_set` parameter).
    `_filter_eligible_vscodeclaude_issues(all_issues, github_username)` and
    `get_cached_eligible_vscodeclaude_issues` keep their signatures, so their callers
    (`eligible_launch.py:129`, `issues.py:268,386`, tests) don't change: `_filter_eligible_vscodeclaude_issues`
    calls `load_label_catalogue()` itself and passes it to `_is_issue_eligible`. In
    `get_cached_eligible_vscodeclaude_issues` that call runs inside its existing `try` (line ~305), so a
    broken file's `ValueError` is handled as a cache error, as step 8 expects.
    `assessment.py` and `session_restart.py` replace their `ignore_labels` set with
    `load_label_catalogue()` and `get_matching_ignore_label(...)` with
    `next(iter(catalogue.ignore_labels_on(issue["labels"])), None)`.
    In `assessment.py`, the caller (line ~100) binds `labels = load_label_catalogue()` once and passes it on;
    `_issue_facts` (line ~425) takes `labels: LabelCatalogue` in place of `ignore_labels: set[str]`
    (keyword-only, same position) and does not load the catalogue itself.
  - `workflows/analyse_issue/approval.py:261,271` — epic part only:
    `is_epic=load_label_catalogue().has_epic_label(written["labels"])` (the rest of the module changes in step 5).
- Modules that still read raw config for other things (coordinator, vscodeclaude) call
  `load_label_catalogue()` in addition, until their own step.

## WHAT

```python
@dataclass(frozen=True)
class LabelCatalogue:
    statuses: Mapping[str, StatusInfo]
    default_status: str
    ignore_labels: tuple[IgnoreLabel, ...]          # was tuple[str, ...]; now the specs, file order
    favourite_labels: frozenset[str]
    # ignore_specs is deleted; ignore_label() replaces it

    def ignore_label(self, name: str) -> IgnoreLabel | None: ...      # matched with lower()
    def ignore_labels_on(self, labels: Iterable[str]) -> tuple[str, ...]: ...  # issue order, as written
    def has_epic_label(self, labels: Iterable[str]) -> bool: ...
    def ignore_status_label(self, labels: Iterable[str]) -> IgnoreLabel | None: ...  # file order, unchanged behaviour

# workflow_utils/issue_helpers.py
def ignore_reason(issue: IssueData, labels: LabelCatalogue) -> str | None: ...
def ignore_reasons(label_names: Iterable[str], blocked: bool, labels: LabelCatalogue) -> list[str]: ...
```

## HOW

- No extra lookup field: `ignore_label` scans `self.ignore_labels` (a handful of entries).
  `ignore_status_label` iterates `self.ignore_labels` (file order) and checks `spec.name.lower()`
  against the issue's lower-cased labels, returning the spec with the issue's spelling as today.
- `ignore_reasons` keeps its blocker logic (`_BLOCKER_EXEMPT`) and its return order; only
  `ignore = {...}` / the comprehension is replaced by `list(labels.ignore_labels_on(names))`.
- Ignore labels compare with `lower()`; favourites keep `casefold()` — do not unify.

## ALGORITHM

```
ignore_label(name):          key = name.lower(); return next((s for s in self.ignore_labels if s.name.lower() == key), None)
ignore_labels_on(labels):    return tuple(l for l in labels if self.ignore_label(l) is not None)
has_epic_label(labels):      return any((s := self.ignore_label(l)) is not None and s.epic for l in labels)
ignore_reasons(names, blocked, labels):
    reasons = list(labels.ignore_labels_on(names))
    if blocked and not any(n in _BLOCKER_EXEMPT for n in names): reasons.append(BLOCKED_BY_DEPENDENCY)
```

## DATA

`ignore_labels_on` → `tuple[str, ...]` (names as written on the issue); `ignore_label` →
`IgnoreLabel | None` (the configured spelling).

## TESTS

- `tests/config/test_label_catalogue.py`: `ignore_label` ignores case and returns the configured
  spelling; `ignore_labels_on` keeps issue order and the issue's spelling; `has_epic_label`;
  replace the `ignore_specs` tests.
- `tests/workflow_utils/test_issue_helpers.py`: pass `catalogue_from_config(minimal_labels_config())`
  (or the shipped catalogue) instead of name lists; same expectations.
- Hub: `tests/hub/core/assess/test_hold.py`, `test_priority.py`, `test_awaiting_blocker.py`,
  `test_whose_turn.py`, `tests/hub/core/watch/test_epic_run.py`, `tests/hub/ui/test_legend.py`,
  `tests/hub/core/cycles/test_launch_bot_warning.py` (its `ignore_labels` fixture patches
  `launch_bot.load_label_catalogue` instead of the raw loader).
- Coordinator / pr_health / vscodeclaude: `tests/workflows/coordinator/test_core_eligibility.py`,
  `test_park.py`, `test_issue_stats.py`, `tests/cli/commands/coordinator/test_issue_stats_cli.py`,
  `tests/workflows/pr_health/test_checks*.py`, `tests/workflows/vscodeclaude/test_issues*.py`,
  `test_assessment_*.py`, `test_cleanup_outcomes.py`, `test_rate_limit_reraise.py`,
  `tests/workflows/analyse_issue/test_approval_check.py`. Patches of `get_ignore_label_names` /
  `get_ignore_labels` become patches of `load_label_catalogue` in the consuming module.
- Direct `_issue_facts(..., ignore_labels=...)` calls in `tests/workflows/vscodeclaude/test_assessment_issue_facts.py`,
  `test_assessment_hold.py` and `tests/workflows/vscodeclaude/test_status_unknown.py:97`: pass
  `labels=load_label_catalogue()` (the shipped file has `blocked`) or
  `labels=catalogue_from_config(minimal_labels_config())` instead of the set.
- `tests/config/test_label_config_ignore.py`: it imports `get_ignore_label_names`, `ignore_labels_by_name` and
  `get_epic_label_names`, all deleted here. Move their assertions to the model: names in file order →
  `[s.name for s in catalogue.ignore_labels]`; lower-cased lookup → `catalogue.ignore_label(name)`; epic names →
  `catalogue.has_epic_label(...)`. Its `get_ignore_label_specs` / `get_ignore_status_label_names` tests stay until step 10.
- `tests/hub/test_awaiting_blocker_loop.py`: it calls `_filter_eligible_vscodeclaude_issues([issue], "me")`
  and reads `load_labels_config(get_labels_config_path())`. Check it still passes with the eligibility filter's
  ignore matching from the shipped catalogue; its `issues_to_park` calls change in step 7.
- `tests/workflows/vscodeclaude/test_closed_issues_integration.py`: calls `_filter_eligible_vscodeclaude_issues`;
  patches of `get_ignore_label_names` / `_load_labels_config` used for its ignore labels become patches of
  `issues.load_label_catalogue`.
- Slow / integration tests: none.
