# Step 7 — Docs: coordinator order, replacement issues, writers

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` only.
> Docs and one docstring; run pylint and the fast pytest set (docstring change);
> format; one commit.

## WHERE

- `docs/hub/architecture.md` §4
- `docs/hub/data-model.md` §5.1, §5.2
- `src/mcp_coder/hub/core/sources/issue_cache.py` (module docstring)

## WHAT

1. `architecture.md` §4 "Cycles: launch toggles", **Launch bot** bullet: replace the
   order with the coordinator's real one: per-repo capacity gate first → issue cache /
   eligible issues → park (natively blocked `status-02` → `status-01b`, D-23, G6) →
   PR-health escalations → global sort → trust gate → dispatch. Add: the hub runs it
   as `LaunchBotCycle` (1 min, `owner="hub"`), logs on `mcp_coder.hub.bot`.
2. `architecture.md` §4 sentence "Labels the hub writes itself … go straight into the
   cache" — keep it, and add that the bot cycle shows its own label writes as
   replacement issues built from the dispatch records (no cache re-read);
   PR-health escalations show at the next `issue_cache` poll.
3. `architecture.md` §4 "Concurrency with the CLI": hub close waits for a running
   bot cycle (`engine.stop()` joins it), so a started dispatch finishes its label write.
4. `issue_cache.py` docstring: drop "The only writer of the shared issue cache";
   say it refreshes the cache through `build_cached_issues_by_repo`, and that the
   Launch bot cycle also patches it (dispatch / park labels).
5. `data-model.md` §5.1, "Issue cache files" row: add the F4 Launch bot cycle
   (coordinator label patches) to the writers.
6. `data-model.md` §5.2: keep steps 1–3 (F9 uses step 3). Add a "Launch bot cycle"
   variant: GitHub write and cache patch happen inside the coordinator; the hub
   builds replacement `IssueData` from the records (`STARTED` / `NOT_STARTED` →
   `next_label`, park → blocked target, none for `STARTED_LABEL_RATE_LIMITED`),
   `fetched_at` = the repo's `last_fetched`. Note the `NOT_STARTED` behaviour: the
   coordinator patches the cache to `next_label` although no job started, so the
   issue stays there until a full refresh and isn't retried meanwhile — existing
   coordinator behaviour, mirrored by the hub.

## HOW / ALGORITHM / DATA

Text edits only; keep the docs' terse style.
