# Step 1 — Label model and the `WHOSE_TURN` cell

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Typed values in `hub/core`") and this file, `pr_info/steps/step_1.md`. Implement only this step, test first: write the tests listed below, then the code that makes them pass. Follow the old watcher's label rule `decide()` in `src/mcp_coder/jenkins_tools/watch_labels.py` and the rows WX-01 … WX-08, WX-20, WX-22, WX-30 of `docs/hub/watch-contract.md`. One commit.

## WHERE

- `src/mcp_coder/hub/core/labels.py` (modify)
- `src/mcp_coder/hub/core/assess/whose_turn.py` (new)
- `src/mcp_coder/hub/core/assess/__init__.py` (register)
- `tests/hub/core/test_labels.py` (extend; create if it does not exist)
- `tests/hub/core/assess/test_whose_turn.py` (new)

## WHAT

`labels.py`:

```python
@dataclass(frozen=True)
class StatusInfo:
    ...                                   # existing fields unchanged
    bots_follow_up: bool = False          # labels.json "bots_follow_up"
    commands: tuple[str, ...] = ()        # labels.json vscodeclaude.commands
```

`_status_info` fills both from the same `entry` it already reads (`commands` is the list it already computes).

`assess/whose_turn.py`:

```python
WhoseTurnKind = Literal["your_turn", "keep_watching", "done"]
PrReason = Literal["no_open_pr", "lookup_ambiguous"]

@dataclass(frozen=True)
class WhoseTurn:
    kind: WhoseTurnKind
    labels: tuple[str, ...]            # status-* labels of the cached issue, issue order
    ignore: tuple[str, ...] = ()       # ignore labels as written, then "blocked by dependency"
    pr_reason: PrReason | None = None  # only for a bots_follow_up label (status-10)

WHOSE_TURN: CellKey[WhoseTurn] = CellKey("whose_turn")

def whose_turn(labels: Sequence[str], ignore: Sequence[str],
               catalogue: LabelCatalogue, pr: PrHealth | None) -> WhoseTurn: ...

class WhoseTurnContributor:
    name = "whose_turn"
    order = 160          # after pr_cell (110) and hold (150); runs on context rows too
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

## HOW

- `contribute` reads the **cached** issue (`facts.issue.value`), never `memory.pending_label` or `draft.status` (an `ignore_status` label empties `draft.status`; WX-05 needs the labels).
- Status labels: `status_labels(issue["labels"])` (`jenkins_operations.console_log`).
- Ignore labels: `ignore_reasons(issue["labels"], has_open_blocker(issue), ctx.labels.ignore_labels)` (`workflow_utils.issue_helpers`), the same call the hold contributor makes; no epic-parent exception (label rule as the old watcher).
- PR: `facts.get(PR)` (`sources.pr_health`); its `value` is the `PrHealth` or `None`.
- No early return on `draft.context`; no reading of sessions, assignment, `status_rows` or `LAUNCH_PREVIEW`.
- Register `WhoseTurnContributor()` in `CONTRIBUTORS` (`assess/__init__.py`).

## ALGORITHM (`whose_turn`)

```
if ignore: return your_turn(labels, ignore)
if any label with internal_id "merged": return done(that label)
if len(labels) != 1: return your_turn(labels)
info = catalogue.status(labels[0]); if info is None: return your_turn(labels)
if info.bots_follow_up and pr is not None:
    if pr.branch_status == "ambiguous": return your_turn(labels, pr_reason="lookup_ambiguous")
    if pr.pr_number is None: return your_turn(labels, pr_reason="no_open_pr")
return keep_watching if info.category in ("bot_pickup", "bot_busy") or info.bots_follow_up else your_turn
```

## DATA

- `WhoseTurn` as above; `done` carries the merged label in `labels`.
- A closed issue is not decided here (closed issues are not rows; the watch reads `snapshot.issues`).

## Tests (write first)

- `StatusInfo` of `status-10:pr-created` has `bots_follow_up=True`, `commands=()`; `status-07:code-review` has `commands` equal to its `vscodeclaude.commands` in `labels.json`.
- `whose_turn` table: bot_busy label → keep_watching; human label → your_turn; two labels (WX-02); no label (WX-03); unknown `status-42:unknown` (WX-04); ignore label `Blocked` (WX-01); open blocker → `ignore == ("blocked by dependency",)`; `status-99:merged` → done; `status-10` without PR fact → keep_watching (WX-08); `status-10` with `pr_number=None` → `no_open_pr`, also when CI flags are set (WX-22); `branch_status="ambiguous"` → `lookup_ambiguous` (WX-30).
- Contributor on a context row (`selected_by` without `active`) with `Overview` (`ignore_status`) sets the cell (WX-05); assigned to someone else / a live session does not change the cell (WX-06, WX-07); a pending log label in memory does not change `labels`.
