# Step 4 — hub text for a session whose folder is gone: launch preview and free slots

## LLM prompt

> Read `pr_info/steps/summary.md` (section 4, "Hub text for a session whose folder is gone") and this file. Implement step 4 only, test first. Follow decisions 10 and 11 of issue #1995 and their constraints:
> - keep the `is_eligible` / `dependency_blocked` / `unknown` checks
> - no `ctx.status_rows`, no branch lookup
> - no preview means "will not launch"
> - with Launch interactive off, the texts stay as today
>
> One commit with tests, implementation, doc updates and passing checks.

## WHERE

- `src/mcp_coder/hub/core/assess/next_action.py`
- `src/mcp_coder/hub/core/sources/issue_cache.py`: `LaunchPreview` docstring only
- `docs/hub/data-model.md`: the `next_action` row and the `LaunchPreview` row
- `docs/hub/data-inventory/row-view.md`: the `next_action` row

## WHAT

In `next_action.py`:

```python
LINK_BRANCH = "link a branch"
QUEUED_NO_SLOT = "queued: no free session slot"
# both also used by _launch_action, replacing its literals

def _preview_kind(ctx: AssessContext, key: IssueKey) -> Literal["needs_branch", "eligible"] | None:
    """Where the launch preview lists the issue; None when not listed or no preview."""

def _folder_gone_action(
    st: IssueState,
    cell: SessionCell | None,
    key: IssueKey,
    ctx: AssessContext,
    draft: RowDraft,
) -> Next:
```

- `_session_action` calls `_folder_gone_action(st, cell, facts.key, ctx, draft)`.
- `_preview_kind` reads `ctx.global_facts.get(LAUNCH_PREVIEW)`. `LAUNCH_PREVIEW` and `LaunchPreview` come from `..sources.issue_cache`. A value that is not a `LaunchPreview` counts as no preview. Keys are compared ignoring case on the repo full name:
  - `needs_branch`, when the key is in `preview.needs_branch`
  - `eligible`, when `(repo, issue["number"])` of an entry in `preview.eligible` matches the key
- Docstrings to update:
  - `_folder_gone_action`, `GONE_RESTART`, `GONE_REMOVED`
  - the module docstring line for folder-gone sessions
  - `LaunchPreview`: launchable issues, as the pre-assess pass and `next_action` read them; `eligible` may include issues that still have a session record

## ALGORITHM (`_folder_gone_action`)

```
if cell is None or not cell.launch_interactive: return GONE_OFF, TURN_DONE
if not st.is_eligible or st.dependency_blocked or st.unknown: return GONE_REMOVED, TURN_DONE
kind = _preview_kind(ctx, key)
if kind == "needs_branch": draft.raise_attention(YELLOW, "linked branch missing"); return LINK_BRANCH, TURN_ME
if kind is None: return GONE_REMOVED, TURN_DONE
cap = cell.capacity
if cap is not None and cap.current >= cap.max_sessions: return QUEUED_NO_SLOT, TURN_BOT_WAIT
return GONE_RESTART, TURN_BOT_WAIT
```

## DATA

`Next = (text, turn)`. The attention is yellow only for `link a branch`, with the same reason text as `_launch_action`.

## Docs

- `data-model.md`, the `next_action` row: the folder-gone rule becomes "(on, eligible, unblocked, known facts, listed in the launch preview, a free slot)". Also list `link a branch` and `queued: no free session slot`. Don't list label or branch rules.
- `data-model.md`, the `LaunchPreview` row: it is also read by Next Action for rows whose session folder is gone.
- `row-view.md`, the `next_action` row: add `LAUNCH_PREVIEW` and `SESSION_CELL.capacity` to the inputs.

## TESTS

- New `tests/hub/core/assess/test_next_action_folder_gone.py`. It reuses the `next_action_rows.py` helpers and the test context with `LAUNCH_PREVIEW` set (and `LAUNCH_CAPACITY` from `hub.core.cycles.interactive_launch` for the capacity case). With Launch interactive on and a gone folder of an eligible issue:
  - in `preview.eligible` → `new session starts shortly` (⏳, no attention)
  - not in the preview → `nothing to do — removed shortly` (✓)
  - in `preview.needs_branch` → `link a branch`, yellow
  - no preview fact → `nothing to do — removed shortly`
  - in `preview.eligible`, capacity `current >= max_sessions` → `queued: no free session slot`
  - repo spelled in a different case in the preview → still matched
- A separate test in the same file, with real labels and not in the preview, for the colours:
  - no status label → yellow, reason "no status label"
  - two `human_action` status labels → dark red, reason "2+ status labels: …"
  - the text is `nothing to do — removed shortly` in both
- `tests/hub/core/assess/test_next_action.py`: the `test_folder_gone` "on eligible" case needs a preview that lists `KEY`. Add the preview to that case's context, and keep its no-attention asserts.
- `tests/hub/core/assess/test_next_action_turn.py`: the "folder gone, restart" case needs the same preview.
- Integration tests: none.
