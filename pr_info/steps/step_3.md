# Step 3: Docs — work order, config keys, `config get` grant

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly. Edit only the five docs listed. Change wording and add links; don't re-describe the config keys (`docs/configuration/config.md#epic_run` already does). Commit once.

## WHERE

- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/processes-prompts/development-process.md`
- `docs/processes-prompts/processes/10-pr-merge.md`
- `docs/repository-setup/claude-code.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`

## WHAT

There is no test for this step: it changes docs only.

1. **`claude_cheat_sheet.md`, `/epic_run` row:**
   - "in epic order" → "in work order (the sub-issue that unblocks most first)".
   - "only when you allow it for the run" → "when merging is on for the run ([`[epic_run]`](../configuration/config.md#epic_run) `merge`; default: asks at start)".
   - Add "in [`[epic_run]`](../configuration/config.md#epic_run) `lanes` parallel analysis lanes" next to "early analysis".
2. **`development-process.md`:**
   - `/epic_run` paragraph: "in epic order" → "in work order (the sub-issue that unblocks most first)"; "when you allow it for the run" → "when merging is on for the run ([`[epic_run] merge`](../configuration/config.md#epic_run), default: asks at start)".
   - PR-merge table row: "when you allow it for the run" → "when merging is on for the run (`[epic_run] merge`)".
3. **`10-pr-merge.md`, Actor paragraph:** "With the run's merge opt-in, `/epic_run` merges" → "When merging is on for the run ([`[epic_run] merge`](../../configuration/config.md#epic_run): `on`, or `ask` answered `on`), `/epic_run` merges".
4. **`claude-code.md`, `/epic_run` row:** "unless you allow it to merge for the run" → "unless merging is on for the run ([`[epic_run] merge`](../configuration/config.md#epic_run), default: asks at start)". Add "in work order" after "sub-issues".
5. **`tool-inventory.md`:**
   - "**Bash only as last resort.**" paragraph: in the turn-scoped grant list, add the `epic_run` `config get` grant (e.g. "`epic_run` skill grants (`jenkins_watch`, `config get`)").
   - New row in the "Bash left" table, after the `merge-pr` row: `` | `mcp-coder config get *` | Reads allowlisted config values (`epic_run.*`, `coordinator.executor_capacity`) for skills that can't read `config.toml`; read-only, no MCP tool | `epic_run` skill (turn-scoped; run once per invocation) — not in `settings.local.json` | ``.

Before committing, check that each link anchor resolves: the `### [epic_run]` heading in `config.md` gives `#epic_run`. If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## HOW

Markdown only; relative links as the files already use them.

## ALGORITHM

None.

## DATA

None.
