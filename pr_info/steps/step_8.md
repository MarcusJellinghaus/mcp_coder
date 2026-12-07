# Step 8 — Docs: D-22, R-41, data-model §4.1 / §4.6 / §5.4

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`.
> Docs only, no code. Edit with `edit_file`; keep the surrounding table
> formats. Then run the fast pytest run (docs-link tests, if any) and commit:
> "docs(hub): F3 attention ownership and PR fields".

## WHERE

- `docs/hub/open-decisions.md` (D-22 row)
- `docs/hub/requirements.md` (R-41)
- `docs/hub/data-model.md` (§4.1, §4.6, §5.4)

## WHAT / HOW

1. **D-22** (`open-decisions.md`): replace the sentence "Rules that stay in
   code (F3's contributor): …" with rule ownership:
   "Rules that stay in code: status rules (more than one status label,
   unknown status label) → H1a's `status` contributor; 2+ sessions → H1a's
   `next_action` contributor; label / Jenkins mismatch and stuck bot label →
   F2's mismatch contributor; PR rules (status-10 + `PrHealth` combinations,
   held PR-range rows with a problem, branch not found / ambiguous, untrusted
   PR author / feedback) → F3's `attention` contributor. The row takes the
   highest level."
2. **R-41** (`requirements.md`): "auto-merge pending" → "auto-merge".
3. **§4.1** (`data-model.md`), `auto_merge` row, "Shown / used":
   `repo dialog read-only; "auto-merge pending"` →
   `repo dialog read-only; "auto-merge" PR flag (with an open PR)`.
4. **§4.6** (`data-model.md`):
   - Intro: source is F3's `pr_health` source; the part payload is G3's
     `PrHealth` as merged: branch, `branch_status`
     (`found` / `not_found` / `ambiguous`), `pr_number`, `pr_author`,
     `head_sha`, `draft`, `base_branch`, `mergeable_state` (conflict =
     `dirty`), `ci_status` / `ci_conclusion` with `ci_failed` / `ci_running`,
     `author_trusted`, `alerts` / `alerts_final`, `trusted_feedback`,
     `untrusted_feedback`, `approved`, `lookup_error: tuple[str, ...]` (failed
     checks, incl. a failed CI lookup on the no-PR path). No URL, no
     `assessed_at`, no `updated_at`; the assessment time is `Fact.fetched_at`.
   - Hub-derived fields now live in F3's `PR_CELL` (`assess/pr_cell.py`):
     `pr_url` row → `url` = `RepoIdentifier.from_repo_url(repo_url).https_url`
     + `/pull/<n>`.
   - `ci_state` row → derived from `ci_status` / `ci_conclusion`:
     `"none"` → none; `ci_running` → running; `ci_failed` → failure;
     completed + `success` → success.
   - Drop the `auto_merge_pending` row.
   - `merge_ready` row: CI condition `ci_status == "completed"` and
     `ci_conclusion == "success"`; "owned by F3's PR cell; F9 consumes it".
5. **§5.4** (`data-model.md`): "`assessed_at` for PR facts" → "the poll time
   of the assessment for PR facts".

## ALGORITHM / DATA

None (text edits).

## Checks

- `search_files` for `auto_merge_pending` and `auto-merge pending` under
  `docs/hub/` returns nothing afterwards.
