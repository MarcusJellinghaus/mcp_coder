# review-plan review log 1

## Round 1 — 2026-12-18

**Findings**:

`pr_info/steps/step_8.md:6` — high — Step 8 pushes `_session_action` over the C901 limit. ruff already measures it at 15, the project's `max-complexity` limit. The new `if a.verdict.active and (text := _superseded_action(...))` makes it 16, and adding a `# noqa: C901` is forbidden. Fix: move the active branch into a helper, e.g. `_active_session_action`, that returns either the out-of-date text or `continue in VS Code`; the branch count then stays the same.
`pr_info/steps/step_9.md:31` — high — The folder-gone branch adds one more inner `if` (`not on`, then eligible) inside `_session_action`, so C901 fails again even if step 8 is fixed. Move the Missing handling into a helper, e.g. `_folder_gone_action`.
`pr_info/steps/summary.md:46` — medium — The design note says the new texts can go in `_session_action` because it has "no complexity baseline". That reasoning is wrong: the function is already at the 15 limit, so the summary should name the helper split the steps need.
`pr_info/steps/step_8.md:57` — medium — `has_active_session(facts)` ("one live session, and it is active") is also true for the stray-window case (active and Missing) and for rows with unknown issue facts. `kept_merged` would then clear attention and give `KEPT_RANK` to a closed row whose Next Action stays red `close the stray VS Code window`, or plain `continue in VS Code`. This goes against the issue's decision that the stray-window case keeps its place. The check should match `_superseded_action`: leave out git Missing / `INVESTIGATE_ZOMBIE` and require known issue facts.
`pr_info/steps/step_8.md:12` — low — The tests in steps 8 and 10 need `is_ineligible`, `unknown` and `transition.inactive_seconds`, but the `_assessment` helper in `tests/hub/core/assess/next_action_rows.py` takes none of them. Neither step lists that helper file under WHERE.
`pr_info/steps/step_4.md:40` — low — `pr_turn` decides the turn from the Next Action text prefix (`PR_NEXT_ACTIONS[4]`). It should use the rank that `pr_next_action` already returns (rank 4), because #1920 changes the PR row texts and their order in the same file.

**Decisions**:

tasks

- In pr_info/steps/step_8.md, keep `_session_action` within the C901 limit of 15. Move the active-session branch into a new helper, e.g. `_active_session_action`. It returns the `_superseded_action` out-of-date text when there is one, otherwise `continue in VS Code`. `_session_action` then calls the helper without adding a branch. Do not use `# noqa: C901`.
- In pr_info/steps/step_9.md, move the folder-gone (Missing) handling, including the `not on` check and the eligible check, into a new helper, e.g. `_folder_gone_action`, so `_session_action` gains no inner `if`. Update the step's WHERE/HOW to match.
- In pr_info/steps/summary.md around line 46, remove the claim that `_session_action` has no complexity baseline. Say instead that it already sits at the C901 limit of 15, and name the helpers that steps 8 and 9 add (`_active_session_action`, `_folder_gone_action`).
- In pr_info/steps/step_8.md around line 57, tighten the `has_active_session(facts)` check used by `kept_merged` to the same conditions as `_superseded_action`. Exclude git Missing / `INVESTIGATE_ZOMBIE` (the stray-window case) and require known issue facts, so a stray-window row keeps its attention and rank. Add a test for a closed row with an active session and Missing git: it must not get `KEPT_RANK`.
- In pr_info/steps/step_8.md and step_10.md, add `tests/hub/core/assess/next_action_rows.py` under WHERE. Describe extending its `_assessment` helper to accept `is_ineligible`, `unknown` and `transition.inactive_seconds`, as the new tests need.
- In pr_info/steps/step_4.md around line 40, make `pr_turn` decide the turn from the rank that `pr_next_action` returns (rank 4), not from the `PR_NEXT_ACTIONS[4]` text prefix, and update its tests to match.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-18

**Findings**:

`pr_info/steps/step_10.md:34` — medium — `_delete_reason` does not say that `is_ineligible` maps to `status moved on`. The issue defines "status moved on" as `is_stale or is_ineligible`. In `assessment.py:494-498`, `is_stale` is only computed when `not is_ineligible`. So the most common delete after a status change (the issue moved to a status that needs no session) has `is_stale=False, is_ineligible=True`. `_ineligibility_reasons` has no term for it, so the tooltip would read `Decision: delete — ineligible`. Fix: map `is_stale or is_ineligible` → `status moved on`, and add a test for an `is_ineligible`-only DELETE. The planned "stale + unassigned" case cannot happen in production, because `is_stale` is only set for assigned issues.

**Decisions**:

tasks

- In pr_info/steps/step_10.md around line 34, have `_delete_reason` map `is_stale or is_ineligible` to `status moved on`, so a DELETE with only `is_ineligible` set never reads `Decision: delete — ineligible`. Add a test for a DELETE with `is_ineligible=True, is_stale=False` that expects `status moved on`. Replace the planned 'stale + unassigned' test case with one that can happen in production, since `is_stale` is only set for assigned issues.

**Changes**:

applied
applied

## Round 3 — 2026-12-18

**Findings**:

`pr_info/steps/step_10.md:34` — high — `_delete_reason` adds `status moved on` whenever `is_stale or is_ineligible` is set, even for a closed issue. In `assessment.py:476-479`, `is_ineligible` is computed from the status label without checking whether the issue is closed, so a merged issue with `status-99` has both `is_closed` and `is_ineligible` set. Its tooltip would then read `Decision: delete — issue closed, status moved on` instead of the issue's example `Decision: delete — issue closed`. The planned test at line 61 does not catch this: it builds the closed case with `is_ineligible=False`, a combination a merged issue does not have in production. Fix: add `status moved on` only when `state.is_open`, and change the closed-issue test to set `is_ineligible=True`.

**Decisions**:

tasks

- In pr_info/steps/step_10.md around line 34, have `_delete_reason` add `status moved on` only when the issue is open (`state.is_open`) and `is_stale or is_ineligible` is set. A closed issue then reads `Decision: delete — issue closed`. Around line 61, change the closed-issue test case to set `is_ineligible=True`, as a merged issue with `status-99` has in production, and assert that the reason is only `issue closed`.

**Changes**:

applied
applied

## Round 4 — 2026-12-18

**Findings**:

`pr_info/steps/step_2.md:47` — medium — Session rows of held issues lose the ⏸ marker. The Turn glyph comes from the session text (👤 `continue in VS Code` / `double-click Session to reopen`, ✓ `folder will be removed`), and step 5 removes ⏸ from the Issue cell. A label-held issue with a session therefore shows no ⏸ anywhere in the row; only the Issue tooltip still names the hold. Context rows keep ⏸ because the issue wants to keep that information, but held session rows do not get the same treatment. Either accept this and state it in the summary decisions, or keep ⏸ for held session rows whose text does not need the user.
`pr_info/steps/step_3.md:13` — low — `tests/hub/core/columns/test_basic.py::test_default_visible_columns_by_order` also pins the default-visible column list (`"session", "next_action"`) and will fail once Turn is added. Step 3 only lists `test_registry_lists_columns_by_order`; add `"turn"` to both.

**Decisions**:

dismiss

**Changes**:

dismiss
