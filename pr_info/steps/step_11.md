# Step 11 — Doc fixes

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_11.md`), then issue #1576 (Plan step 6: doc fixes).
> Update the docs below to match the code from steps 1–10. Change no code.
> Run `check_file_size` and the fast unit tests (doc-only, as a sanity check).
> Commit once with message `docs(hub): work groups, holds, links and priority as implemented`.

## WHERE

- `docs/hub/data-model.md`
- `docs/hub/data-inventory/holds.md`
- `docs/hub/data-inventory/links.md`
- `docs/hub/data-inventory/work-groups.md`
- `docs/hub/data-inventory/row-view.md`

## WHAT

**`data-model.md`**
- §3 `LinkIndex`:
  - `components: Mapping[IssueKey, GroupKey]`.
  - New `progress`, `headers` (header candidate; `None` = several heads / cycle) and `open_blockers` (keys of open blockers).
  - `epics` = the epic's `sub_issues` ref order, then cached children (open or closed) found via `parent`.
  - Built by `build_work_groups` (`links.py`), the one registered builder.
- §4.4:
  - `hold_reasons` = `LabelHold(name, color, description)` per ignore label, except an `epic: true` label on an `is_parent` issue (not "group header");
  - `BlockerHold(ref)` per open blocker, `+K more`, count-only `blocked by N`;
  - "dependencies unknown" is a why-line only;
  - held marker `⏸ ` in the Issue cell.
- §4.5:
  - `parent` is MW1 `IssueParentData {repo, number}` (no state);
  - `blocking` keys may be uncached blockers;
  - `open_blockers`.
- §4.9:
  - epic = `sub_issues` non-empty, `sub_issues_total > 0`, or parent of a cached child;
  - header = top-most parent (ties → smallest key), else the single chain head; label-only when the header is not a row, there are several heads, or a cycle;
  - progress = done / total over resolved ref states (not payload counts), including closed cached children whose `parent` points to the epic;
  - `external_refs` row: drop it. No step builds a header tooltip for refs into unconfigured or unshown repos. Such refs stay refs: they count in progress via their ref state, and a blocker ref shows only as `blocked by #N (owner/repo)`. Remove the row's R-21 header-tooltip text with it;
  - `next_in_epic` excludes label-held issues;
  - `next_to_pick` = ready, not label-held, not `is_parent`. Replace "superset of `next_in_epic`" with: `next_in_epic` is a subset of `next_to_pick`, except children that are parents;
  - rank via `RowDraft.rank (rank, tiebreak)`.
- §4.3: `failure` / `session_eligible` on `StatusInfo`.
- §4.10: `priority = (rank, tiebreak, updated_at or "", repo order, number)`.

**`holds.md`**
- The epic exemption applies to `is_parent`, not the "group header" (summary bullet, "epic-header exemption" row).

**`links.md`**
- `parent` row: MW1 `IssueParentData`, from the list payload.
- `ref_state` and `blocking` rows: implemented in F5's `LinkIndex`.

**`work-groups.md`**
- Drop the "Sort: priority" control (`rank` row: "default sort" only).
- `progress` from resolved ref states.
- `header` rule as in §4.9.
- Rank 1 includes `assignment == "me"` and excludes any ignore label.

**`row-view.md`**
- `next_to_pick` row: replace "not an epic header" with "not `is_parent`" (as step 3). Replace "superset of `next_in_epic`" with: `next_in_epic` is a subset of `next_to_pick`, except children that are parents.

## HOW

Edit only the rows and sentences named above. Keep each doc's table structure and wording style (see CLAUDE.md "Writing style").
