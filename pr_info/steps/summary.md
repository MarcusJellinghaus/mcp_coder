# Summary — Hub: PR column and attention colours (#1574, epic #1561 step F3)

## Goal

Every hub row in the PR range shows its PR number and health flags in a new PR
column (double-click opens the PR). Every row gets an attention level:
yellow (automation handles it), red (needs me, a process covers it),
dark red (I have to look). The hub never writes labels.

## Architectural / design changes

All new code plugs into the existing H1a extension points (`hub/core/sources`,
`hub/core/assess`, `hub/core/columns`, `hub/core/actions`); each piece adds one
module plus one registration line. Nothing in the engine, the UI or the model
changes.

1. **Label data drives attention (D-22).** `workflow_labels` entries in
   `labels.json` get an optional `attention` field (`"yellow"`, `"red"`,
   `"dark_red"`). `label_config.py` validates it (`_validate_attention`, rule 11)
   and exposes it (`get_label_attention`). The hub catalogue
   (`hub/core/labels.py`) reads it through that accessor into
   `StatusInfo.attention`; an unknown value reads as `None`, logged once per
   value. Hex colours never decide attention.
2. **New fact source `pr_health`** (`hub/core/sources/pr_health.py`,
   `cost="github"`, interval 2 min, `after=("issue_cache",)`).
   - Part `PR: PartKey[PrHealth] = PartKey("pr_health")` — the payload is G3's
     `PrHealth` itself (no wrapper type).
   - Selects `ctx.active_keys` ∩ open issues carrying a PR-range status label
     (held issues included).
   - Per-PR throttle in source memory `{IssueKey: (Fact, next_due)}`:
     a final result is re-assessed every run (served from mcp-workspace's cache
     slots); a non-final result is re-assessed only after `next_due`
     (2 min); keys no longer selected are dropped.
   - Per repo with due issues: one run-scoped `BranchLookupCache` /
     `PullRequestCache` / `CIResultsManager`, caches saved in `finally`.
   - Calls `assess_pr(..., first_hit_only=False, log_level=logging.INFO)`.
   - Errors isolated per issue and per repo; only `GitHubRateLimitError`
     escapes. A partial `PrHealth.lookup_error` gives the fresh partial
     `PrHealth` with `Fact.error` set (the PR cell greys via `RowView.stale`).
   - Returns a `Fact` for every selected key on every run.
3. **Two pure contributors** (`hub/core/assess/`):
   - `pr_cell.py` (order 110) sets `PR_CELL: CellKey[PrCell]` (number, url,
     branch, head_sha, base_branch, draft, flags as `(text, source)` pairs,
     `merge_ready`); "merged" / "merge failed" come from the status alone;
     "no PR: branch …" why lines.
   - `attention.py` (order 120) emits the label's `attention` level plus F3's
     PR rules, one reason line each. "Held" is computed locally
     (`is_held` → `ignore_reason(issue, ctx.labels.ignore_labels)`).
   - Both read `PrHealth`'s own properties (`merge_conflict`, `ci_failed`,
     `ci_running`); no rule is duplicated between them. The row keeps the max
     level of all contributors (existing `RowDraft.raise_attention`).
4. **PR column** (`hub/core/columns/pr.py`, order 45, between Status 40 and
   Next Action 50): text `#518 · merge conflict, CI failing`; tooltip one line
   per flag with its source; `background` → `None` so the attention tint shows;
   `parts = frozenset({PR.name, ISSUE})`; `double_click="open_pr"`.
5. **Row action `open_pr`** (`hub/core/actions/open_pr.py`):
   `webbrowser.open(PR_CELL.url)`; `False` → `ActionResult(ok=False)`; applies
   when `PR_CELL` has a number.

Data flow:

```
issue_cache ──after──> pr_health source ──Fact[PrHealth]──> RowFacts
                                                     │
StatusContributor(100) → PrCellContributor(110) → AttentionContributor(120) → NextAction(300)
                               │ PR_CELL                    │ attention + reasons
                               ▼                            ▼
                         PR column (45) ── double-click ──> open_pr     row tint (H1b, unchanged)
```

## Shared constants

- `PR_RANGE_IDS` (in `sources/pr_health.py`): `pr_created`, `merge_conflict`,
  `fixing_merge_conflict`, `merge_conflict_failed`, `pr_merge_conflict`,
  `failing_ci`, `fixing_ci`, `ci_fix_failed`, `pr_ci_failed`,
  `pr_review_comments`, `merge_failed`.
- `RECHECK = timedelta(minutes=2)` — interval and per-PR next-due.

## Files created / modified

### Created

| File | Step |
|---|---|
| `src/mcp_coder/hub/core/sources/pr_health.py` | 3 |
| `src/mcp_coder/hub/core/assess/pr_cell.py` | 4 |
| `src/mcp_coder/hub/core/assess/attention.py` | 5 |
| `src/mcp_coder/hub/core/actions/open_pr.py` | 6 |
| `src/mcp_coder/hub/core/columns/pr.py` | 7 |
| `tests/hub/core/sources/test_pr_health.py` | 3 |
| `tests/hub/core/assess/test_pr_cell.py` | 4 |
| `tests/hub/core/assess/test_attention.py` | 5 |
| `tests/hub/core/actions/test_open_pr.py` | 6 |
| `tests/hub/core/columns/test_pr.py` | 7 |
| `tests/hub/ui/test_pr_column.py` | 9 |

### Modified

| File | Step | Change |
|---|---|---|
| `src/mcp_coder/config/labels.json` | 1 | `attention` values |
| `src/mcp_coder/config/label_config.py` | 1 | `ATTENTION_LEVELS`, `_validate_attention`, `get_label_attention` |
| `src/mcp_coder/config/labels_schema.md` | 1 | `attention` row |
| `tests/config/test_label_config.py` | 1 | attention tests |
| `src/mcp_coder/hub/core/labels.py` | 2 | `StatusInfo.attention` |
| `tests/hub/core/test_labels.py` | 2 | catalogue attention tests |
| `src/mcp_coder/hub/core/sources/__init__.py` | 3 | register `PrHealthSource` |
| `tests/hub/core/test_app.py` | 3 | `test_sources_are_registered` |
| `src/mcp_coder/hub/core/assess/__init__.py` | 4, 5 | register contributors |
| `tests/hub/core/assess/test_next_action.py` | 4, 5 | `test_contributor_spec` |
| `src/mcp_coder/hub/core/actions/__init__.py` | 6 | register `OPEN_PR` |
| `src/mcp_coder/hub/core/columns/__init__.py` | 7 | register `PR_COLUMN` |
| `tests/hub/core/columns/test_basic.py` | 7 | `test_registry_lists_columns_by_order` |
| `docs/hub/open-decisions.md` | 8 | D-22 rule ownership |
| `docs/hub/requirements.md` | 8 | R-41 "auto-merge" |
| `docs/hub/data-model.md` | 8 | §4.1, §4.6, §5.4 |
| `vulture_whitelist.py` | any, only if vulture flags a `PrCell` field read only by F9 | whitelist entry |

## Steps

1. Label data: `attention` in `labels.json`, validator, accessor, schema row.
2. Label catalogue: `StatusInfo.attention`.
3. `pr_health` fact source (+ registration).
4. `PR_CELL` contributor (+ registration).
5. `attention` contributor (+ registration).
6. `open_pr` action (+ registration).
7. PR column (+ registration).
8. Docs (D-22, R-41, data-model §4.1 / §4.6 / §5.4).
9. `hub_ui_integration` test.

Each step is one commit: tests first, then the implementation; pylint, mypy,
the fast pytest run, ruff, lint-imports, tach and vulture pass.
