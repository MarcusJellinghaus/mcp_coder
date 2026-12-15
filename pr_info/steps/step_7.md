# Step 7 — Docs: D-31 and `architecture.md`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`):
add decision D-31 and the `architecture.md` edits. Documentation only, no tests. One
commit.

## WHERE

- `docs/hub/open-decisions.md`
- `docs/hub/architecture.md`

## WHAT

1. **`open-decisions.md`** — new row after D-30:
   `| D-31 | Read-only headless engine for mcp-coder watch | Amends D-27: a headless engine is allowed for \`mcp-coder watch\` only — sources and assessment for the watched issues, no cycles, no actions, no writes to \`hub.json\` or \`hub.log\` (\`build_watch_engine\` in \`hub/core/app.py\`, settings in memory through \`MemorySettingsStore\`). \`mcp-coder hub --headless\` stays forbidden. | The watch ends when its builds end, so D-27's objections to a forever-running process do not apply; read-only keeps a running hub window's settings and logs intact. Rejected: \`hub --headless\` (D-27). |`
2. **D-26 rationale** — `--headless` (D-27) → `--headless` (D-27; D-31 allows only the
   read-only engine of `mcp-coder watch`).
3. **`architecture.md` §1** — replace "No headless hub: …" by: "No headless hub: the
   one-shot bot cycle for Jenkins is `mcp-coder coordinator --all` (D-27); the only
   headless engine is the read-only one of `mcp-coder watch` (D-31)."
4. **`architecture.md` §7** — amend only the `--headless` part: "No `--repo`,
   `--settings`, `--headless` (D-27, D-31)."
5. **`architecture.md` log-handlers row** — append: "`build_watch_engine` attaches none
   (D-31)."

## HOW

Leave D-15 and §9 as they are (they cite D-27 and stay true). Keep the table format of
`open-decisions.md` (one row per decision, columns: id, topic, decision, rationale).
