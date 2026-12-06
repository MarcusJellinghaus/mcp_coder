# Step 3 — Park write: `park_issues`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_3.md`). TDD: write the tests first, then the code. Run
> `run_format_code`, pylint, mypy and the fast pytest run; all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/park.py` — add `park_issues`
- `tests/workflows/coordinator/test_park.py` — add write tests

## WHAT

```python
def park_issues(
    repo_name: str,
    repo_identifier: RepoIdentifier,
    issue_manager: IssueManager,
    candidates: list[ParkCandidate],
    labels_config: dict[str, Any],
) -> list[int]:
    """Move each candidate to its blocked target label; return the parked issue numbers."""
```

## HOW

- Imports: `build_label_lookups` from `...config.label_config`;
  `update_workflow_label` from `...workflow_utils.label_transitions`;
  `raise_if_rate_limited` from `...workflow_utils.rate_limit`;
  `GithubException`, `IssueManager`, `RepoIdentifier`, `update_issue_labels_in_cache`
  from `...mcp_workspace_github`.
- Rate limits propagate from every call (`get_available_labels`, `update_workflow_label`,
  cache update).
- `update_workflow_label(..., validated_issue_number=n, log_level=logging.DEBUG)`: its own
  success line drops to DEBUG so there is one INFO line per park; on failure it logs ERROR
  itself and returns False.

## ALGORITHM

```
if not candidates: return []
try: available = {l["name"] for l in issue_manager.get_available_labels()}
except (ValueError, GithubException) as exc: raise_if_rate_limited(exc); WARNING "label lookup failed, nothing parked"; return []
if missing := {c.to_label for c in candidates} - available: WARNING "label(s) missing (run gh-tool define-labels), nothing parked"; return []
name_to_id = build_label_lookups(labels_config)["name_to_id"]
for c in candidates:
  if not update_workflow_label(mgr, name_to_id[c.from_label], name_to_id[c.to_label], validated_issue_number=n, log_level=DEBUG): WARNING; continue
  INFO "coordinator: %s #%d has %d open %s → %s" (repo_name, n, count, blocker/blockers, to_label.split(":")[0])
  try update_issue_labels_in_cache(repo_identifier, issue_number=n, old_label=c.from_label, new_label=c.to_label)
  except Exception (broad, same pattern as cycle.py): raise_if_rate_limited; WARNING
  parked.append(n)
```

`count = c.issue.get("blocked_by_open") or 0` (a count only, no blocker numbers; a direct
fetch never sets `blocked_by`).

## DATA

- Returns parked issue numbers in candidate order; `[]` when nothing was parked.
- Log lines (all on `park` module logger):
  - INFO `coordinator: mcp_coder #518 has 2 open blockers → status-01b` (singular `1 open blocker`)
  - WARNING `coordinator: <repo>: label lookup failed, nothing parked: <exc>`
  - WARNING `coordinator: <repo>: label(s) missing, nothing parked (run gh-tool define-labels): <names>`
  - WARNING `coordinator: <repo> #<n> not parked at <to_label>` (after the helper's ERROR)

## Tests (`test_park.py`, `issue_manager = MagicMock()`, patch `park.update_workflow_label` and `park.update_issue_labels_in_cache`)

- Happy path: `get_available_labels` returns dicts incl. `status-01b:…`;
  `update_workflow_label` called with ids `"awaiting_planning"` → `"analysed_awaiting_blocker"`,
  `validated_issue_number=518`, `log_level=logging.DEBUG`; one INFO record equal to
  `coordinator: mcp_coder #518 has 2 open blockers → status-01b`; cache updated with the
  label names; returns `[518]`. Singular wording for `blocked_by_open=1`.
- Empty candidates → `[]`, `get_available_labels` not called.
- Missing `status-01b` label → one WARNING, no write, `[]`.
- `get_available_labels` raises `ValueError` / `GithubException(500)` → WARNING, `[]`.
- `get_available_labels` raises `GitHubRateLimitError` → propagates.
- `update_workflow_label` returns False for the first of two → WARNING for it, second
  parked, returns `[second]`, no cache update for the first.
- Cache update raises `RuntimeError` → WARNING, issue still in the result.
