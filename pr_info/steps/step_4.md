# Step 4 — Pure approval decision and the approval line

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`. Write the tests first, then make them
pass. Change nothing outside this step. Finish with one commit.

## WHERE

- New: `src/mcp_coder/workflows/analyse_issue/approval.py`
- New: `tests/workflows/analyse_issue/test_approval.py`

## WHAT

```python
@dataclass(frozen=True)
class ApprovalFacts:
    """Facts read after the body was written; drives decide_approval."""
    status_unchanged: bool          # open, and the run's busy label is the only status label
    dismissed: bool                 # review verdict was dismiss
    no_open_questions: bool         # "## Open questions" is exactly "None."
    answers_unchanged: bool | None  # None: the second comment read failed
    title_unchanged: bool
    is_epic: bool
    blocked_by_open: int | None     # None: unknown
    author_trusted: bool
    checkout_changed: bool          # changed during the run, or could not be checked
    other_base_branch: bool         # the issue sets a base branch other than the checkout

@dataclass(frozen=True)
class ApprovalDecision:
    label_id: str | None   # final label ID; None: set no label (status changed)
    approved: bool
    reason: str | None     # fixed text when not approved, else None

def decide_approval(facts: ApprovalFacts, to_id: str, blocked_id: str) -> ApprovalDecision: ...
def approval_targets() -> tuple[str, str]: ...
def approval_line(decision: ApprovalDecision, label_name: str, blockers: str | None) -> str | None: ...
```

Fixed reason texts (module constants), checked in this order:

| Condition | Reason |
|---|---|
| not dismissed | `the review did not end with dismiss` |
| not no_open_questions | `open questions remain` |
| answers_unchanged is None | `the comments could not be read again` |
| answers_unchanged is False | `new or edited answers arrived during the run` |
| not title_unchanged | `the title changed during the run` |
| is_epic | `the issue is an Epic` |
| blocked_by_open is None | `the blocker state could not be read` |
| not author_trusted | `the issue author is not trusted` |
| checkout_changed | `the checkout changed during the analysis or could not be checked` |
| other_base_branch | `the issue sets another base branch` |

## ALGORITHM

```
decide_approval:
  if not facts.status_unchanged: return ApprovalDecision(None, False, None)
  for failed, reason in _checks(facts):        # the table above, in order
      if failed: return ApprovalDecision(SUCCESS_LABEL_ID, False, reason)
  target = blocked_id if facts.blocked_by_open > 0 else to_id
  return ApprovalDecision(target, True, None)

approval_targets:   # IDs of promotes_to / promotes_to_when_blocked of status-11q
  config = load_labels_config(get_labels_config_path()); lookups = build_label_lookups(config)
  name = lookups["id_to_name"][SUCCESS_LABEL_ID]
  current, to, blocked = next(p for p in get_promotions(config) if p[0] == name)
  return lookups["name_to_id"][to], lookups["name_to_id"][blocked]

approval_line:
  None if decision.label_id is None
  approved: f"Approved automatically: status set to `{label_name}`." (+ f" Open blockers: {blockers}." when blockers)
  else:     f"Not approved automatically: {decision.reason}; the issue is back with you."
```

## Tests first (`test_approval.py`)

- All facts good with 0 blockers → `02` (`awaiting_planning` ID), approved.
- All facts good with 2 blockers → `01b` ID, approved.
- One test per row of the table: that fact alone is bad → `SUCCESS_LABEL_ID`, not approved, the expected reason.
- Status changed (combined with other bad facts) → `label_id is None` and no reason.
- `approval_targets()` returns the IDs of `status-02:awaiting-planning` and `status-01b:analysed-awaiting-blocker`.
- `approval_line`:
  - approved without blockers
  - approved with blockers
  - not approved
  - status changed → None

## DATA

`ApprovalFacts`, `ApprovalDecision` (frozen dataclasses); `approval_targets() -> (to_id, blocked_id)`.
