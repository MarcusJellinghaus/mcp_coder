# Step 5 — Docs drift and the `issue_cache.py` docstring

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only. Steps 1–4 are done. Docs and one module docstring only; no behaviour change, no new tests. Keep each edit to the sentence or table cell named below. Run the checks listed in the summary; all must pass. Then make one commit.

## Precondition

F2 (#1573) may already have rewritten the `issue_cache.py` docstring. If it no longer says "The only writer of the shared issue cache", skip that edit; the other edits still apply.

## WHERE / WHAT

1. `docs/hub/mcp-workspace-improvements.md`, section "W-3 Refresh one issue in the cache (R-71)":
   - Signature: `refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData | None`.
   - Replace "one issue read (`get_issue` also resolves `base_branch`, so a few calls)" with: one raw issue read (not `get_issue`), then a forced re-list of its non-zero link lists and a triggered sub-issue re-list of its old and new parent, so a few calls.
   - Add: `None` when the issue is gone (404 / 410) or was transferred; its cache entry is dropped.
   - Keep the remaining sentences (F7 / F2 usage; why not `additional_issues`).
2. `docs/hub/data-model.md` §4.2 (line ~194): `(`refresh_issue_in_cache`, planned: MW1)` → `(`refresh_issue_in_cache`)`.
3. `docs/hub/data-inventory/hub-memory-and-settings.md`, row `RowMemory.refreshed_at`:
   - Source column "quick refresh completion" → "quick refresh completion (F7 `refresh_issue` via `refresh_issue_in_cache`)".
   - "none (`refresh_issue_in_cache` is MW1)" → "none".
   - Status "missing: F2 / F7 (+ MW1)" → "missing: F2". F7's part exists and MW1 is merged.
4. `src/mcp_coder/hub/core/sources/issue_cache.py` module docstring: replace "The only writer of the shared issue cache (through ``build_cached_issues_by_repo``)." with "Writes the shared issue cache through ``build_cached_issues_by_repo``; the ``refresh_issue`` action writes single entries too (``refresh_issue_in_cache``)." Keep the rate-limit sentence.

## HOW / ALGORITHM / DATA

None: text only. Before editing, search for any other "planned: MW1" or "only writer" wording in `docs/hub/` that refers to the quick refresh, and fix only those occurrences.

## Commit

`docs(hub): update quick-refresh docs for MW1 and F7`
