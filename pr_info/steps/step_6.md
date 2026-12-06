# Step 6 — Docs

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`).
Implement step 6 only: the three doc edits below, nothing else. Run format,
pylint, pytest (fast unit set, `-n auto`) and mypy; all must pass. This step is
one commit.

## WHERE / WHAT

1. `docs/hub/data-inventory/hub-memory-and-settings.md`, row "poll / cycle
   intervals": `F1 2 min` → `F1 3 min`.
2. `docs/hub/data-inventory/snapshot-footer.md`:
   - Row `rate_limit[resource]`: drop `; optional \`GET /rate_limit\`` from the
     cost cell (leave `0 extra calls (headers)`), and change the description
     `(core, graphql, search)` → `(core, graphql)` (the source's allowlist).
   - Row `stretch_factor`: state it is computed by `stretch_factor` in
     `hub/core/rate_budget.py` — per scheduler tick by `BudgetIntervalPolicy` and
     per publish by the `rate_limit` footer segment (replace "memory | engine |
     per publish" cells accordingly; keep the table shape).
3. `docs/hub/data-model.md` §3 key table, row `footer: EXECUTORS, CPU,
   RATE_LIMIT`: "Declared in" `sources/rate_limit.py` → `rate_budget.py`
   (`RATE_LIMIT` lives next to `BudgetIntervalPolicy`; the source imports it).

## HOW / ALGORITHM / DATA

Plain text edits with `mcp__mcp-workspace__edit_file`; keep the Markdown table
column count unchanged.
