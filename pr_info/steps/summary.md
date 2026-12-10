# Summary — #1720 feat(hub): PR health for every active issue, not only the PR-range statuses

## Goal

The hub's PR column shows the full picture of an issue at any status. Until now, the
`pr_health` source assessed only open active issues that carried a PR-range status label
(`PR_RANGE_IDS`). An issue at an earlier status with an open PR or a pushed branch
(for example a hand-made PR on a `status-01` issue) showed nothing.

## Architectural / design changes

| Area | Before | After |
|------|--------|-------|
| `pr_health` selection (`hub/core/sources/pr_health.py`) | active + cached + open + **status label in `PR_RANGE_IDS`** | active + cached + open + **not a parent** (`key not in ctx.snapshot.links.is_parent`), at every status |
| `PR_RANGE_IDS` | filters the selection | stays in `sources/pr_health.py`; it now gates only the two status-dependent outputs below |
| `no PR: branch not_found / ambiguous` why-line (`assess/pr_cell.py`) | shown for every assessed row | only when the resolved status is in the PR range; none without a status |
| Held rule in `_pr_rules` (`assess/attention.py`, `held and problems` → RED) | limited only by the narrow selection | explicit `in_range` flag next to `is_10` |
| Other PR rules | `is_10` gated, or ungated (untrusted author / feedback) | unchanged; the untrusted rules now reach early-status rows because the selection is wider |

Design points:

- **One range predicate.** A new helper `in_pr_range(draft) -> bool` in `assess/pr_cell.py`
  (next to `is_held`) defines the gate. It is true when the resolved status exists and its
  `internal_id` is in `PR_RANGE_IDS`. `pr_cell` and `attention` both call it, so the two
  gates cannot drift apart. `attention.py` already imports `is_held` from `pr_cell`, so this
  adds no coupling.
- **Parents are excluded at every status**, the PR range included. Every child PR mentions
  its epic ("Part of #N"), so the mention-based branch fallback would put a child's PR, or
  `ambiguous`, on the epic row. `ctx.snapshot.links.is_parent` is the set `assess/hold.py`
  already uses. It comes from the last published snapshot, so it can lag by one publish;
  this is accepted.
- **Cell rules unchanged.** `#<n> · <flags>` with a PR, `CI failing` from branch CI without
  one, nothing without a branch.
- **Review watermark outside the PR range accepted as is.** With no status-91 event in the
  issue's history, every non-❌ conversation comment and every changes-requested review
  counts as new.
- **Request cost.** Every active issue with a branch and no PR now costs 1 + R live CI
  requests per check (`get_latest_ci_status`), plus branch-cache misses. No code
  mitigation in this issue: MarcusJellinghaus/mcp-workspace#479 caches branch CI later.
  The core and GraphQL budget, measured with the hub running before and after, goes into
  the PR description (a manual step, not part of the implementation steps).
- The hub stays read-only. Closed issues stay out of scope (#1727 covers them).

## Files modified

No files are created; no folders change.

| File | Step | Change |
|------|------|--------|
| `src/mcp_coder/hub/core/sources/pr_health.py` | 1 | selection without the label filter, parent exclusion, docstrings |
| `tests/hub/core/sources/test_pr_health.py` | 1 | `_ctx(links=...)`, rewritten selection test, new trigger in `test_nothing_selected_reads_nothing` |
| `docs/hub/data-model.md` | 1 | §3 example (line ~160), §4.6 source paragraph |
| `docs/hub/architecture.md` | 1 | PR health row of the sources table |
| `docs/hub/data-inventory/status-label.md` | 1 | `pr_range` row: no longer the source selection |
| `src/mcp_coder/hub/core/assess/pr_cell.py` | 2 | `in_pr_range` helper, why-line gate |
| `src/mcp_coder/hub/core/assess/attention.py` | 2 | `in_range` parameter of `_pr_rules`, held-rule gate |
| `tests/hub/core/assess/test_pr_cell.py` | 2 | S07 label in `CONFIG`, range variants of `test_branch_not_resolved` |
| `tests/hub/core/assess/test_attention.py` | 2 | early-status cases in `test_pr_rule` |

## Steps

1. [step_1.md](./step_1.md): selection widened to every active, open, non-parent issue, plus docs.
2. [step_2.md](./step_2.md): range gates for the why-line and the held rule (`in_pr_range`).

Step 2 depends on step 1 only logically (the gates matter once the selection is wide); the
code of step 2 does not need step 1.
