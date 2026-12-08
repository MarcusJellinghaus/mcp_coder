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

