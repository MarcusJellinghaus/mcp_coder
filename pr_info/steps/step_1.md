# Step 1 — `AwaitingBlockerContributor`, registration, table tests

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
> exactly. TDD: write the tests first, then the contributor and its registration.
> Run `run_format_code`, pylint, mypy and pytest (`-n auto`, fast unit marker set
> from CLAUDE.md); all must pass. One commit for the whole step.

## Precondition

`CONTRIBUTORS` in `src/mcp_coder/hub/core/assess/__init__.py` ends with
`InteractiveSessionContributor` (order 310) and no contributor has order 320.
If not: write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/hub/core/assess/awaiting_blocker.py`
- Modify: `src/mcp_coder/hub/core/assess/__init__.py`
- New: `tests/hub/core/assess/test_awaiting_blocker.py`
- Modify: `tests/hub/core/assess/test_next_action.py` (`test_contributor_spec`)

## WHAT

```python
# awaiting_blocker.py
AWAITING_BLOCKER_ID = "analysed_awaiting_blocker"

def _ref_text(key: IssueKey, own_repo: str) -> str: ...
    # "#N" when key[0] == own_repo, else "owner/repo#N"

def _waiting(keys: Sequence[IssueKey], count: int, own_repo: str) -> str: ...
    # held Next Action text

def _released(issue: IssueData, ctx: AssessContext, own_repo: str) -> str: ...
    # why-line for a released row assigned to me

class AwaitingBlockerContributor:
    name = "awaiting_blocker"
    order = 320
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

Module docstring: what the contributor does for `status-01b` rows and why it must
run after `next_action` (300).

## HOW

Imports:
- `from mcp_coder.workflow_utils.issue_helpers import has_open_blocker, ignore_reasons`
- `from ..links import resolve_ref`
- `from ..model import AssessContext, IssueKey, RowFacts`
- `from ..sources.sessions import SESSIONS`
- `from .base import RowDraft`
- `IssueData` from `mcp_coder.mcp_workspace_github` (as `links.py` does)

`__init__.py`: import `AwaitingBlockerContributor` and append
`AwaitingBlockerContributor()` after `InteractiveSessionContributor()`.

## ALGORITHM

```
contribute:
  issue = facts.issue.value
  if draft.context or issue is None or draft.status is None
     or draft.status.internal_id != AWAITING_BLOCKER_ID: return
  fact = facts.get(SESSIONS)
  if fact and (fact.error or any(not p.to_be_deleted for p in fact.value or ())): return
  own = facts.key[0]
  if has_open_blocker(issue):
      draft.next_action = _waiting(ctx.links.open_blockers.get(facts.key, ()),
                                   issue.get("blocked_by_open") or 0, own); return
  if issue.get("blocked_by_open") != 0 or ignore_reasons(issue["labels"], False,
                                                         ctx.labels.ignore_labels): return
  if draft.assignment == "me": draft.why.append(_released(issue, ctx, own))
  elif draft.assignment == "none": draft.why.append("assign to re-analyse")
```

```
_waiting(keys, count, own):
  if not keys: return f"waiting on {count} blocker(s)"
  shown = keys[:3]
  extra = max(count, len(keys)) - len(shown)
  text = "waiting on " + ", ".join(_ref_text(k, own) for k in shown)
  return text + (f" +{extra}" if extra > 0 else "")

_released(issue, ctx, own):
  refs = [resolve_ref(r, {}, ctx.repos) for r in issue.get("blocked_by") or []]
  closed = [r.key for r in refs if r.state != "open"]
  if not closed: return "blocker released — re-analysis"
  return "blocker " + ", ".join(_ref_text(k, own) for k in closed) + " closed — re-analysis"
```

## DATA

- Writes only `draft.next_action` (held case) or appends one string to `draft.why`
  (released case). Never touches `held`, `hold_reasons`, `attention`, `rank`, cells.
- Example texts: `"waiting on #2, owner/other#5, #7 +2"`, `"waiting on 2 blocker(s)"`,
  `"blocker #2 closed — re-analysis"`, `"blocker released — re-analysis"`,
  `"assign to re-analyse"`.

## Tests

### `test_next_action.py::test_contributor_spec`

Append `("awaiting_blocker", 320)` to the expected list and
`assert isinstance(CONTRIBUTORS[8], AwaitingBlockerContributor)`.

### `tests/hub/core/assess/test_awaiting_blocker.py` (new)

Run rows through `assess_row(facts, ctx, CONTRIBUTORS, selected_by=("active",),
stale=frozenset())` so ordering against `next_action` / `hold` is exercised.
Use `make_issue`, `make_row_facts`, `make_context`, `make_session`,
`make_assessment`, `NOW`, `DEFAULT_REPO` from `tests.hub.conftest`; local helpers
only in this file (no conftest edits):

- `S01B = "status-01b:analysed-awaiting-blocker"`, `KEY = (DEFAULT_REPO, 1)`
- `SUMMARY_OK = {SESSIONS_SUMMARY: Fact(1, NOW)}` in `global_facts` (otherwise a
  "create" status row reads "sessions unknown").
- `_ref(repo, number, state)` → `{"repo_full_name", "number", "state"}`.
- `_issue(labels=(S01B,), assignees=("me",), open_count=1, refs=None)` →
  `make_issue(1, ...)` with `blocked_by_open` / `blocked_by` set (cast via `dict`
  like `tests/hub/core/test_links.py`).
- `_create_row()` → `StatusRow(kind="create", folder=None, action="-> Create and start", ...)`.
- `_part(tbd=False)` → `SessionPart(make_session(1), make_assessment(...), tbd)`.

Parametrized table (assert `row.next_action` and the contributor's why-line
present / absent):

| id | setup | expected |
|---|---|---|
| native_blocker | count 1, `open_blockers={KEY: ((DEFAULT_REPO, 2),)}` | next "waiting on #2" |
| ignore_label_only | labels `S01B, "wait"`, count 0 | next starts "held: wait"; no contributor why-line |
| both | `wait` + count 1 + open blocker #2 | next "waiting on #2"; why-line "held: wait — Waiting" still present |
| cross_repo | open blocker `("owner/other", 5)` | next "waiting on owner/other#5" |
| no_hold | count 0, no refs, no ignore label, me, `_create_row()` | next "-> Create and start" (no "waiting on") |
| not_01b | status `status-04:plan-review`, count 1 | next starts "held: " (contributor inert) |
| closed_not_planned | count 0, ref #2 `closed`, me, `_create_row()` | next "-> Create and start"; why has "blocker #2 closed — re-analysis" |
| session_present | count 1, `SESSIONS` fact with one live part + session status row | next = status row action |
| tbd_session_only | count 1, only a `to_be_deleted` part | next "waiting on #2" |
| sessions_error | count 1, `SESSIONS` fact with `error="locked"` | next "sessions error: locked" |
| context_row | `selected_by=("groups",)` | next "" |
| more_than_3 | 5 open blockers, count 5 | "waiting on #2, #3, #4 +2" |
| refs_closed_count_positive | count 2, refs closed, no `open_blockers` | "waiting on 2 blocker(s)" |
| released_me_closed | count 0, refs #2 / #3 closed, me, `_create_row()` | why "blocker #2, #3 closed — re-analysis" |
| released_me_cross_repo | count 0, ref `("owner/other", 5)` closed, me, `_create_row()` | why "blocker owner/other#5 closed — re-analysis" |
| released_me_cleared | count 0, `blocked_by=[]`, me | why "blocker released — re-analysis" |
| released_unassigned | count 0, no assignees | next "unassigned"; why "assign to re-analyse" |
| released_other | count 0, assignees `("other",)` | next "assigned to @other"; no contributor why-line |
| count_none | `blocked_by_open=None` | no contributor why-line, next unchanged by it |

Plus `test_contributor_spec`: `(name, order) == ("awaiting_blocker", 320)`.

## Commit

`feat(hub): show analysed-awaiting-blocker rows as waiting on their blockers`
