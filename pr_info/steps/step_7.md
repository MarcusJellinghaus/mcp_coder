# Step 7 — Docs and config template

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`). Update the docs and the config template text listed below to match steps 1–6. Keep the existing table formats and line style of each file. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE / WHAT

- `docs/hub/requirements.md`
  - **R-43**: default is **All**; the mode is also on the toolbar ("PRs: Mine / All / None"), synced with View → Pull requests without issue. PR rows offer Merge (same-repo, merge-ready, not draft, not stale) and, for `dependabot[bot]` PRs, "Ask dependabot to rebase" (conflict / behind) and "Ask dependabot to recreate" (confirm); none with `--no-launch`.
  - **R-105**: the tray counts red and dark-red non-context rows the window lists (after Show toggles and column filters; collapsed groups included); tooltip "N issues, M PRs need attention" plus top reasons; label-only group headers show the worst level and the count.
- `docs/hub/data-model.md`
  - `prs.unlinked` row: default `all`; an invalid value → `all`.
  - Notifications paragraph: `notify.diff` over the non-context `rows` (not `scope_rows`).
  - `GroupNode` description (if listed): `attention`, `attention_lines`.
- `docs/hub/architecture.md`
  - U5 Extensions row: the tray repaints when (worst level, tooltip) changes and diffs only new `rows`.
  - Publish pipeline / PR rows paragraph: header-attention pass after the favourites lift.
- `docs/hub/data-inventory/hub-memory-and-settings.md` — `prs.unlinked` row: default `"all"`, invalid → `"all"`.
- `docs/hub/data-inventory/work-groups.md` — add rows for `GroupNode.attention` (worst level of non-context children) and `GroupNode.attention_lines` (one line per red / dark-red non-context child; count = length; set by `groups.with_header_attention`, rendered on label-only headers only).
- `docs/configuration/config.md` — `trusted_commenters` row: list bots that open PRs (e.g. `dependabot[bot]`) so their PRs are assessed (otherwise dark red, no Merge); it also decides issue-body trust and bot dispatch, not only PR display.
- `src/mcp_coder/utils/user_config_template.py` — in the `trusted_commenters` comment block add two lines: list bots that open PRs (e.g. `dependabot[bot]`); also decides issue-body trust and bot dispatch. If a test pins the template text, update it.

## Tests

No new tests. Run the tests that cover the config template (search `tests/` for `user_config_template`).
