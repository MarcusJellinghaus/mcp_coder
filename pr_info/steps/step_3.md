# Step 3 — Links builder, part 2: blocking, open blockers, next in epic, next to pick

## LLM prompt

> Read `pr_info/steps/summary.md` (especially "Decisions from plan review") and this file (`pr_info/steps/step_3.md`), then issue #1576 (Scope → Link index: "Not started", "No open blocker", `next_to_pick`; Acceptance criteria on `next_to_pick`).
> Extend `build_work_groups` from step 2 test-first: add table-driven tests to `tests/hub/core/test_links.py`, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): blocking inversion, open blockers and next-to-pick in the link index`.

## WHERE

- `src/mcp_coder/hub/core/links.py`, inside `build_work_groups`, plus small private helpers.
- `tests/hub/core/test_links.py`

## WHAT

```python
def _not_started(issue: IssueData, catalogue: LabelCatalogue) -> bool
def _label_held(issue: IssueData, catalogue: LabelCatalogue) -> bool
```

`build_work_groups` now also fills `blocking`, `open_blockers`, `next_in_epic` and `next_to_pick`.

## HOW

- `status_labels` from `mcp_coder.jenkins_operations.console_log`, as `rows/basic.py` uses it.
- `has_open_blocker` and `ignore_reasons` from `mcp_coder.workflow_utils.issue_helpers`.

## ALGORITHM

```
for k in nodes: for r in issues[k].get("blocked_by") or []:
    ref = resolve_ref(r); if ref.state == "open": open_blockers[k] += ref.key; blocking[ref.key] += k
not_started(i): labels = status_labels(i["labels"]); not labels or labels == [catalogue.default_status]
label_held(i): bool(ignore_reasons(i["labels"], False, catalogue.ignore_labels))
ready(k) = k in nodes and not_started(i) and not has_open_blocker(i)
next_in_epic = {c for p in is_parent for c in epics[p] if ready(c) and not label_held(issues[c])}
next_to_pick = {k for k in nodes if ready(k) and not label_held(issues[k]) and k not in is_parent}
```

Notes:
- `blocking` keys may be uncached blockers. Only open cached issues are inversion sources.
- `blocking` and `open_blockers` keep ref order, as tuples.
- "No open blocker" is judged by the count (`has_open_blocker`), never by the refs. A count > 0 without refs is still blocked.
- 2+ status labels and `status-01b` count as started. The fixture default status is `status-01:created`.
- "Next in its epic or chain" adds nothing beyond "ready": an issue with no open blocker is next in its chain, and a standalone issue is a chain of one. So no chain walk.
- `next_in_epic` is a subset of `next_to_pick`, except for children that are themselves parents. That case is fine; do not special-case it.

## DATA

- `blocking`: `Mapping[IssueKey, tuple[IssueKey, ...]]`, blocker → open blocked issues.
- `open_blockers`: `Mapping[IssueKey, tuple[IssueKey, ...]]`.
- `next_in_epic` / `next_to_pick`: `frozenset[IssueKey]`.

## Tests (`tests/hub/core/test_links.py`, parametrised)

- `blocking` / `open_blockers`:
  - A cached closed blocker whose ref says open → not listed (cache wins).
  - An uncached open ref → listed with its raw key.
  - A closed cached blocked issue whose `blocked_by` is still set → no `blocking` entry ("a closed issue never shows as blocks #M").
- `next_to_pick` table:

  | Issue | In `next_to_pick`? |
  |---|---|
  | no status label | in |
  | `status-01` | in |
  | `status-01b` | out |
  | 2+ status labels | out |
  | `status-04` | out |
  | `blocked_by_open` 1 with refs `None` | out |
  | `blocked_by_open` None | in (unknown = not blocked, as the bots) |
  | `wait` label | out |
  | `Overview` label, no sub-issues | out (label-held) |
  | `is_parent` epic with `status-01` | out |
  | closed issue | out |

- `next_in_epic`: an open, not-started, unblocked sub-issue → in. Two such siblings → both in. A sub-issue with `wait` → out. A sub-issue with count > 0 and no refs → out. A standalone issue → not in `next_in_epic`, but in `next_to_pick`.
