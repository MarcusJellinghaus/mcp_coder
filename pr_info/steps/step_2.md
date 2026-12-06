# Step 2 — Park selection: `issues_to_park` and the `parked` sink

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_2.md`). TDD: write the tests first, then the code. Run
> `run_format_code`, pylint, mypy and the fast pytest run; all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/park.py` — create (selection part only)
- `src/mcp_coder/workflows/coordinator/core.py` — modify `get_eligible_issues`
- `tests/workflows/coordinator/test_park.py` — create
- `tests/workflows/coordinator/test_core_eligibility.py` — add sink tests

## WHAT

```python
class ParkCandidate(NamedTuple):
    issue: IssueData
    from_label: str  # the issue's bot_pickup label, e.g. "status-02:awaiting-planning"
    to_label: str    # its promotes_to_when_blocked, e.g. "status-01b:analysed-awaiting-blocker"

def issues_to_park(
    issues: list[IssueData], labels_config: dict[str, Any]
) -> list[ParkCandidate]: ...
```

`core.py`:

```python
def get_eligible_issues(
    issue_manager: IssueManager,
    log_level: str = "INFO",
    parked: list[ParkCandidate] | None = None,
) -> list[IssueData]: ...
```

## HOW

- `park.py` imports: `get_promotions`, `get_ignore_label_names` from
  `...config.label_config`; `BLOCKED_BY_DEPENDENCY`, `ignore_reason` from
  `...workflow_utils.issue_helpers`; `IssueData` from `...mcp_workspace_github`.
  `park.py` must **not** import `core` or `cycle`.
- `core.py` imports `ParkCandidate, issues_to_park` from `.park`.
- In `get_eligible_issues`, right after `list_issues`:
  `if parked is not None: parked.extend(issues_to_park(all_issues, labels_config))`.
  Return value and filtering unchanged. Docstring: document `parked`.

## ALGORITHM

```
targets = {to: blocked for _, to, blocked in get_promotions(labels_config) if blocked}
bot_pickup = names of workflow labels with category "bot_pickup"
ignore = get_ignore_label_names(labels_config)
for issue in issues (input order):
  skip unless state == "open" and exactly one label in bot_pickup and that label in targets
  if ignore_reason(issue, ignore) == BLOCKED_BY_DEPENDENCY: append ParkCandidate(issue, label, targets[label])
```

`ignore_reason` returns an ignore label before `BLOCKED_BY_DEPENDENCY`, so an ignore
label always wins (never parked).

## DATA

`list[ParkCandidate]` in input order; empty when nothing qualifies.

## Tests

`test_park.py` (real config: `load_labels_config(get_labels_config_path())`,
issues via `tests.github_factories.make_issue_data`):

- `status-02` + `blocked_by_open=2` → one candidate, `from_label="status-02:awaiting-planning"`,
  `to_label="status-01b:analysed-awaiting-blocker"`.
- Not parked (parametrize): `blocked_by_open` 0 / None / missing; ignore label
  (`blocked`, `Wait` case-insensitive) with `blocked_by_open=1`; closed issue; other
  bot_pickup label (`status-05:plan-ready`) with a blocker; two bot_pickup labels;
  `status-01:created` (human_action) with a blocker.
- Target comes from config: a minimal custom `labels_config` with its own
  `promotes_to` / `promotes_to_when_blocked` names is honoured; an entry without
  `promotes_to_when_blocked` yields nothing.

`test_core_eligibility.py`:

- `get_eligible_issues(mgr, parked=sink)` with a blocked `status-02` issue and an
  eligible one: return value unchanged (only the eligible issue), sink holds one
  `ParkCandidate`.
- Without `parked`: behaviour unchanged (existing tests cover it).
