# Plan Review Log 2 — #1641

Supervised plan review after implementation build #3806 blocked: the plan predates #1659 (`gh-tool merge-pr`, closes #1534), which landed `## Merging` and the `Bash(mcp-coder gh-tool merge-pr *)` grant in `.claude/skills/epic_run/SKILL.md` and rewrote several docs Step 2 edits.

User decision before round 1: keep the landed `## Merging` section and grant; gate its "When" with the per-run merge opt-in (off by default) and `merge-self #N`, as #1641 §5 and its merge-control comment specify.

## Round 1 — 2026-12-08
**Findings**:
- C1: Step 1 frontmatter dropped `Bash(mcp-coder gh-tool merge-pr *)`; test didn't pin it.
- C2: Precondition and rewrite ignored the landed `## Merging`; nothing gated its always-on "When".
- C3: Plan's own readiness gate and "merge tool available" clauses contradicted `merge-pr` (refused `dirty` / `ci-failed` → wait for the fix bot, not a stop); Flow, Stops, Status table, Writes lost landed merge text.
- H1: Branches lost the PR head-branch fallback; the "PR lookup" bullet vanished unlisted.
- H2: Step 2 old strings no longer matched post-#1659 docs; several docs said `/epic_run` always merges.
- H3: Summary described the pre-#1659 world ("no merge tool until #1534", `merge-pr` out of scope).
- M1: Opt-in switched on with an issue already at `status-10` would never merge under the first-sighting rule.
- M2: "stop merging" / `merge-self` during a running `merge-pr` not covered.
- M3: Two homes for merge rules (Per sub-issue "Merge" vs `## Merging`).
- L1: Self-check missed "merge tool" and the `merge-pr` keep-check. L2: ALGORITHM lacked the `status-10` → Merging line. L3: no `Decisions.md`.
- Branch: no rebase needed.

**Decisions**: C1–C3, H1–H3, M1, L1, L2 accepted (follow the user's merge decision). M3 → one home in `## Merging` (KISS, accepted without asking). M2 → asked user. L3 skipped: the summary's design table carries the decision.

**User decisions**:
- Before the round: keep `## Merging` and its grant; gate "When" with the per-run opt-in (off by default) and `merge-self #N`.
- Running `merge-pr` when merging is withdrawn → A: `TaskStop` it (it writes nothing before the final merge call); an already-merged PR is handled as "Merged".

**Changes**: `step_1.md` — grant kept and pinned by the test; precondition requires `## Merging`; new "`## Merging` — changes only" subsection (Opt-in, `merge-self`, ready-to-merge stop, When with the opt-in-on re-sighting rule, withdrawn-while-running `TaskStop`); Per sub-issue Merge bullet removed; Flow / Stops / Status table / Writes point to "Merging"; landed `status-99` and squash-merge writes restored; Branches falls back to `check_branch_status`'s `Branch:` line; self-check and ALGORITHM extended. `summary.md` — Merge row, design choices, files table (five docs), out of scope updated. `step_2.md` — rewritten against post-#1659 text, adds `development-process.md:104` and `10-pr-merge.md:15`, lists unchanged docs.

**Status**: committed

## Round 2 — 2026-12-08
**Findings**: no critical or high; round 1 changes verified against the current `SKILL.md`, `watch_list_mode.md`, docs and `merge-pr` source (all Step 2 old strings match; all Step 1 "keep" targets exist).
- M: Status table `check_branch_status` lacked `reference_name` for another repo's child.
- M: Clear-cut fixes not limited to sub-issues in this repo (need a local branch switch).
- L: "only reason to stop a running `merge-pr`" overclaimed and duplicated How / Watching.
- L: Opt-in journal lines had no `#N`.
- L: No-fix `status-08` promotion not covered by "promotions after a clear-cut fix" or the one-per-kind count.
- L: "Return to `main`" after branch steps only implied under base update.
- L: Self-check missing `("PR lookup")` and `**Resume:**`.
- L: Two target texts with nested backticks not fenced.

**Decisions**: all accepted (wording within settled decisions). No-fix `status-08` counts toward the one-per-kind limit (matches the issue: "the next hand-off of that kind is a stop").

**User decisions**: none.

**Changes**: `step_1.md` only — `reference_name` on the status-table lookup; clear-cut hand-offs only in this repo; overclaiming sentence removed; opt-in lines `#N` = the epic; one clear-cut hand-off per kind incl. no-fix `status-08`, journal / Flow / ALGORITHM wording aligned; "Return to `main` after each branch step, then restart the watcher" under Branches; self-check extended; two target texts fenced.

**Status**: committed

## Round 3 — 2026-12-08
**Findings**: no critical, high or medium; round 2 edits verified (cross-repo `reference_name`, this-repo clear-cut scope, journal wording, fences, self-check); all Step 1 keep targets and Step 2 old strings still match.
- L: "Restart the watcher after … returning to `main`" duplicated the new Branches bullet.
- L: Two Stops edits described as fragments, leaving the implementer to splice the bold label.
- L: ALGORITHM merge line omitted the other-repo and no-`merge-pr` cases.

**Decisions**: all accepted — cheap, and they remove implementer ambiguity (the previous implementation run blocked on plan ambiguity).

**User decisions**: none.

**Changes**: `step_1.md` only — base-update bullet reduced to "Restart the watcher after updating."; both Stops edits given as full target lines (fenced); ALGORITHM line lists "this repo" in the merge-pr condition.

**Status**: committed

## Round 4 — 2026-12-08
**Findings**: no critical or high; round 3 diff verified; whole-plan pass clean (precondition, keep targets, tool semantics, test, deploy-neutral prose, all Step 2 old strings).
- M: `tool-inventory.md:34` guards row says `git_branch` "never fetches"; the skill now grants it and relies on `update=True` (fetch + fast-forward). Step 2 already edits that file.
- Optional: add `epic_run` to the `git_branch` "Where" list at `tool-inventory.md:125`.

**Decisions**: guard row accepted (A) — same file, one row, this PR introduces the reliance. Line 125 skipped (cosmetic).

**User decisions**: none.

**Changes**: `step_2.md` — item 6 adds the line 34 guard-row edit (`update=True` fetches `origin`, fast-forwards only; refuses create when `origin/<name>` exists and any call during a rebase or merge); WHERE line names line ~34. `summary.md` — files-table `tool-inventory.md` row names line 34.

**Status**: committed

## Round 5 — 2026-12-08
**Findings**: none — round 4 diff verified against mcp-workspace `git_branch` semantics; every Step 2 old string matches the current docs; Step 2's search check currently hits exactly the four edited lines; Step 1 precondition, keep targets, test fixture and deploy-neutral prose verified.
**Decisions**: none needed.
**User decisions**: none.
**Changes**: none.
**Status**: no changes needed

## Final Status
- Rounds: 5 (4 with plan changes, round 5 clean).
- Commits: `aede4d3` (round 1), `4c0f37e` (round 2), `267070e` (round 3), `3916296` (round 4), plus this log.
- Outcome: the plan now keeps the landed `## Merging` flow and its `merge-pr` grant, gated by the per-run opt-in and `merge-self #N`; Step 2 is written against the post-#1659 docs. Build #3806's blocker is resolved; the plan is ready for approval (`status-06f-blocked:implementation-blocked` → `status-05:plan-ready`).
