# Step 6 — Automatic approval in the workflow

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`. Write the tests first, then make them
pass. Change nothing outside this step. Finish with one commit.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/approval.py` (add the I/O step)
- `src/mcp_coder/workflows/analyse_issue/core.py`
- New: `tests/workflows/analyse_issue/test_approval_check.py`
- `tests/workflows/analyse_issue/test_core.py`

## WHAT

```python
# approval.py
def check_approval(
    run: RunContext,
    *,
    start: IssueData,
    written: IssueData,
    answers: list[CommentData],
    last_read_id: int | None,
    trusted: frozenset[str],
    result: AnalysisResult,
    checkout_changed: bool,
    other_base_branch: bool,
) -> tuple[str | None, str | None]:
    """Gather the facts, decide, and return (final label ID or None, approval line)."""

def open_blockers(run: RunContext, count: int) -> str:
    """Open blockers as '#3, owner/repo#5'; falls back to '<count> issue(s)' when the
    list fails or is empty. Never raises."""

# core.py
def analyse_issue(run: RunContext, *, start: IssueData) -> int: ...   # signature unchanged
# auto mode: run.definition is ANALYSE_ISSUE_AUTO (the definition step 2 picks from --auto-approve);
# no separate flag, so the mode has one source of truth
```

## ALGORITHM

`check_approval`:

```
try: comments = IssueManager(run.project_dir).get_comments_or_raise(number)
except Exception: comments = None, log a warning   # one guard for the manager and the read
                                                   # -> 11q, never an abort to 11f
again = None if comments is None else _keys(new_answers(comments, last_read_id, trusted)) == _keys(answers)
facts = ApprovalFacts(status_unchanged=written open and its status labels == [busy name of run.definition],
        dismissed=result.dismissed, no_open_questions=open_questions_none(result.draft),
        answers_unchanged=again, title_unchanged=written["title"] == start["title"],
        is_epic=any(label.lower() in epic_names for label in written["labels"]),
        blocked_by_open=written.get("blocked_by_open"),
        author_trusted=is_trusted_author(written["user"], written["author_association"], trusted),
        checkout_changed=..., other_base_branch=...)
to_id, blocked_id = approval_targets(); decision = decide_approval(facts, to_id, blocked_id)
blockers = open_blockers(run, facts.blocked_by_open) if decision.label_id == blocked_id else None
return decision.label_id, approval_line(decision, id_to_name.get(decision.label_id, ""), blockers)
```

- `_keys(cs) = [(c["id"], c["body"]) for c in cs]`.
- Status labels are the issue's labels that are in `build_label_lookups(config)["all_names"]`.
- `epic_names = {name.lower() for name in get_epic_label_names(config)}`: both sides are lowercased, so the
  bundled `Epic` matches a label written `epic` or `Epic`.

`open_blockers`: `manager.list_dependencies(full_name, number, "blocked_by")`. Keep refs with `state == "open"`;
format `#N` for the same repo (compared ignoring case), `owner/repo#N` otherwise.

`analyse_issue` (after the existing BODY_CHANGED branch):

```
trusted = trusted_logins(run)                    # computed once, before new_answers
checkout_changed = _checkout_changed(before, after); other = _other_base_branch(start, before)
label_id, line = SUCCESS_LABEL_ID, None
if run.definition is ANALYSE_ISSUE_AUTO:
    label_id, line = check_approval(run, start=start, written=written, answers=answers,
        last_read_id=last_id, trusted=trusted, result=result,
        checkout_changed=checkout_changed, other_base_branch=other is not None)
post_summary(run, RunSummary(..., approval_line=line))
return 0 if label_id is None else finish(run, label_id)
```

The order is: write → recheck and decide → summary → label. In `/analyse` mode the outcome is unchanged
(`finish(run, SUCCESS_LABEL_ID)`, no line). CLOSED_OR_MOVED and BODY_CHANGED behave as before in both modes.

## Tests first

`test_approval_check.py` mocks `IssueManager`; the label config is real.

- The happy path returns the `02` ID and an "Approved automatically" line.
- `blocked_by_open=2` → the `01b` ID; the line names `#3, other/repo#5`; closed refs are left out.
- `list_dependencies` raises → the line says `2 issue(s)`.
- A failed comment read → `11q` with the "could not be read again" reason.
- A raising `IssueManager` constructor during the second read → `11q` with the same reason, no abort.
- A new trusted comment, and an edited answer body → `11q`.
- A new untrusted comment or a `/analyse_auto` comment doesn't block approval. The latter needs step 8's
  `GITHUB_COMMANDS`; until then, test only the untrusted case.
- Title changed → `11q`.
- An `epic` label in lower case → `11q`.
- An untrusted author → `11q`.
- Closed issue, another status, or a second status label next to `11ai` → `(None, None)`.

`test_core.py`:

- Add `check_approval` to the patched steps.
- With an `ANALYSE_ISSUE_AUTO` run, the call order is write_body → check_approval → post_summary → finish, and `finish`
  receives the returned ID.
- `RunSummary.approval_line` is set.
- `(None, None)` → summary posted, `finish` not called, return 0.
- With an `ANALYSE_ISSUE` run, `check_approval` is not called.

## DATA

`check_approval -> (label_id | None, line | None)`.
