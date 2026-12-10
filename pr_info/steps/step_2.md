# Step 2 — `pr_health` assesses every active, open, non-parent issue

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> TDD: update the tests in `tests/hub/core/sources/test_pr_health.py` first, run them to
> see them fail, then change `src/mcp_coder/hub/core/sources/pr_health.py` and the three
> docs. Keep the change minimal. Run mypy, ruff, the tests of the changed module, and
> then the full unit suite once (unit filter from CLAUDE.md). Format the code and make
> exactly one commit.

## WHERE

- `src/mcp_coder/hub/core/sources/pr_health.py`
- `tests/hub/core/sources/test_pr_health.py`
- `docs/hub/data-model.md`, `docs/hub/architecture.md`, `docs/hub/data-inventory/status-label.md`

## WHAT

No new functions; signatures are unchanged.

- `PrHealthSource.poll(self, ctx: PollContext) -> SourceResult`: new selection.
- Keep `PR_RANGE_IDS` exactly as it is (step 1's `in_pr_range` imports it).

## ALGORITHM (selection in `poll`)

```
names = id_to_name lookup                        # still needed for assess_pr label names
parents = ctx.snapshot.links.is_parent
for key in sorted(ctx.active_keys):
    issue = ctx.snapshot.issues.get(key)
    if issue is not None and issue["state"] == "open" and key not in parents:
        selected[key] = issue
```

Delete the `pr_names = {...}` line and the `pr_names & set(issue["labels"])` condition.
Everything after the selection (memory pruning, due / not-due, `_assess_repo`) stays the same.

## Docstrings

- Module docstring, first line: "read-only PR health of every active, open issue that is
  not a parent". Add one sentence saying that parents (issues with sub-issues,
  `snapshot.links.is_parent`) are skipped because child PRs mention their epic.
- Class docstring: "Assesses the PR of every active, open issue that is not a parent."
- `poll` Returns: "A ``PR`` fact for every active, open issue that is not a parent."
- `PR_RANGE_IDS` docstring: keep the meaning; add that it gates the why-line and the
  held rule (it no longer selects issues).

## DATA

`SourceResult(facts={key: Fact[PrHealth]})` for every selected key, as before; only the
key set is wider.

## Tests (`tests/hub/core/sources/test_pr_health.py`), written first

- `_ctx(issues, active=None, *, repos=("repo",), links: LinkIndex | None = None)`: pass
  `links=links or LinkIndex()` to `make_snapshot(issues=issues, links=...)`
  (`make_snapshot` accepts overrides). Import `LinkIndex` from `mcp_coder.hub.core.model`.
- Rename `test_selects_active_open_pr_range_issues` to
  `test_selects_active_open_non_parent_issues`. Issues:
  1 (S10), 2 (S71 + blocked), 3 (`CODE_REVIEW`), 4 (S10, closed), 5 (S10, not active),
  6 (no status label: `make_issue(6, repo=REPO, labels=())`), 7 (S10, parent),
  8 (`CODE_REVIEW`, parent). Active: all except 5. Links:
  `LinkIndex(is_parent=frozenset({(REPO, 7), (REPO, 8)}))`.
  Expect facts and `assess_pr` calls for {1, 2, 3, 6}; `env.trusted_calls == 1`.
  (`_issue` defaults to S10 when no labels are given, so issue 6 is built directly.)
- `test_nothing_selected_reads_nothing`: a `CODE_REVIEW` issue is now selected, so use a
  closed issue instead (`_issue(3, CODE_REVIEW, state="closed")`). Expectations unchanged.
- All other tests stay as they are.

## Docs

- `docs/hub/data-model.md` line ~160: replace the example "no PR-range label" with
  "e.g. a closed issue or a parent issue".
- `docs/hub/data-model.md` line ~253 (`pr_range` row of the §4.x status table): the
  "Shown as" cell "PR source selection" becomes "`no PR: branch …` why-line and held-rule
  gate". Leave the other cells alone.
- `docs/hub/data-model.md` §4.6 (line ~285): "for open issues with a PR-range label, held
  ones included" becomes "for every active, open issue at any status, held ones included;
  parents (`links.is_parent`) are skipped, since child PRs mention their epic". Add one
  sentence: outside the PR range, an issue with no status-91 event has no review watermark,
  so every non-❌ comment / changes-requested review counts as new (accepted).
- `docs/hub/data-model.md` line ~463 (PR / branch row of the unknown-vs-empty table):
  qualify the "empty cell with a why line" part: `branch_status` `not_found` /
  `ambiguous` gives an empty cell with a why-line only when the status is in the PR range,
  and an empty cell without a why-line otherwise.
- `docs/hub/architecture.md` line 119, PR health row, trigger column: "active open issues
  except parents, after each issue poll".
- `docs/hub/data-inventory/status-label.md` line 39 (`pr_range` row): the "Use in hub"
  cell "PR source selection (R-40, F3)" becomes "`no PR: branch …` why-line and held-rule
  gate (F3)"; the "breaks if missing" cell "PR column empty outside the range" becomes
  "why-line / held rule shown outside the range"; the meaning cell "status where the PR
  column applies" becomes "statuses that gate the branch why-line and the held rule".

## Checks and commit

mypy, ruff, pytest on `tests/hub/core/sources/test_pr_health.py` with the unit filter;
then the full unit suite once. Run `run_format_code`, then one commit:
`feat(hub): assess PR health for every active issue except parents`.
