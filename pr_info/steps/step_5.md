# Step 5 — Document the new keys in `docs/configuration/config.md`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only. Docs only, no code. One commit.

## WHERE
- `docs/configuration/config.md` (allowlisted for size)

## WHAT
1. `### [coordinator]` table: add a row
   `| `executor_capacity` | integer | Executor agents available to the bots (server-level). Shown by the hub and `/epic_run`; does not change the coordinator's capacity gate | No | unset (unknown) |`
   and one sentence after the existing `dispatch_delay_seconds` note: a non-integer `executor_capacity` is a config error (exit 1); a value ≤ 0 logs a warning and is treated as unset. Add `executor_capacity = 4` (commented as optional) to the "Default Configuration" example.
2. New section `### [epic_run]` right after `### [coordinator]`'s subsections (before `### [mcp]`):
   - One sentence: settings for the `/epic_run` skill, read through `mcp-coder config get`.
   - Table: `lanes` (integer, default 2: parallel `issue_analyse_supervisor` lanes), `merge` (string `"ask"` | `"on"` | `"off"`, default `"ask"`: whether a run merges its sub-issues' PRs through `gh-tool merge-pr`; `ask` = ask once at the start of the run).
   - Rules: `lanes` non-integer → config error (exit 1), ≤ 0 → warning + 2. `merge` values are exact lowercase strings; any other string → warning + `"ask"`; `merge = true` (a TOML boolean) is a type error (exit 1).
   - Note: independent of `[coordinator.repos.*] auto_merge`, which is the bot's own merge inside `create-pr` / `fix-ci` (link `#auto-merge`).
   - Example:
     ```toml
     [epic_run]
     lanes = 2      # default
     merge = "ask"  # default; "on" or "off" to skip the question
     ```
3. Configuration Template block near the top of the file: add a commented `# [epic_run]` block with `# lanes = 2` and `# merge = "ask"`.

## Tests
None (docs only).
