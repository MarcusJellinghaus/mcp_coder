# Step 7 — Docs

## LLM prompt
Read `pr_info/steps/summary.md` and the "Docs" bullet of issue #1661, then implement this step (`pr_info/steps/step_7.md`). Steps 1–6 are done. Update the docs to match the code; describe the current behaviour, not the change. Make one commit (no code changes; run `run_format_code` only if a doc tool requires it).

## WHERE / WHAT
- `docs/hub/requirements.md`:
  - The "GitHub (browser)" row (line ~29): drop "assigning".
  - §8 out of scope (line ~167): "Browsing and editing issues (GitHub does that)". Assigning moves into scope.
  - R-10: mention the optional, hidden "Assigned to" column (logins, `me` for the current user, filterable).
  - Add a sentence (R-10 or the row-actions requirement) on the right-click "Assign to me" action: unassigned open rows; a confirm when a session can start; hidden under `--no-launch`.
  - Next Action: the column says what to do or what happens next; the Session column holds the state.
- `docs/hub/data-model.md`:
  - The `next_action` row: built by the `next_action` contributor at order 330, after the session cell; texts as in the §2 table; no CLI strings.
  - Replace the "duplicate sessions" text with "close the extra sessions".
- `docs/hub/data-inventory/row-view.md`:
  - `next_action` source and texts.
  - The new `assignees` cell.
  - The new `SessionCell` fields `launch_interactive`, `queued`, `dirty_reason`.
- `docs/hub/data-inventory/session.md`: the `git_status` row. Dirty = uncommitted changes, unpushed commits (ahead of upstream, or a never-pushed branch with commits on no remote branch) or a stash; a gone upstream counts as pushed. Also the new `dirty_reason` field.
- `docs/coordinator-vscodeclaude.md`: the Dirty definition, same wording as `session.md`. A dirty folder is never auto-deleted or auto-reopened.

## Checks
- `search_files` for "duplicate sessions", "assigned to @", "waiting on #" and "Uncommitted" under `docs/`. Each hit must match the new behaviour.
