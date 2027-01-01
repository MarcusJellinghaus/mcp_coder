# Step 10: Docs, `coordinator-vscodeclaude.md`

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_10.md`, then implement step 10.
> Edit in place. Verify hub behaviour in `src/mcp_coder/hub/` before describing it.
> No migration note: the docs describe only the hub.

## WHERE
`docs/coordinator-vscodeclaude.md` (keep the file name).

## WHAT
- Replace the intro, Quick Start, Usage, Options, Subcommands and "Running from the hub"
  with a short hub section: `mcp-coder hub`, **Launch interactive is off by default and has
  to be switched on**, toolbar and per-repo toggle.
- Cover the interactive behaviour as the hub's: selection, folders, cleanup (automatic, no
  flag), rate limits.
- Keep the session decision rules; change only CLI wording. `-> Delete (with --cleanup)`
  becomes `-> Delete`.
- `--explain` → the Next Action tooltip; history is
  `~/.mcp_coder/coordinator_cache/vscodeclaude_audit.json`.
- `--intervene`: gone. The hub offers no Open session on `bot_busy` rows; change the status
  label first.
- Sessions of repos no longer in `config.toml` are not handled: delete the folder by hand.
- Troubleshooting: replace CLI commands with hub actions.
- Keep the coordinator content: PR health, blocked issues, dispatch lock, budget slowdown.
- These anchors must still resolve: `#session-lifecycle`, `#issue-selection`,
  `#pr-health-checks-for-status-10pr-created`, `#coordinator---all-slowdown`.

## HOW / ALGORITHM / DATA
None.

## TESTS
No new tests; existing `tests/docs/` must pass. Slow / integration: none.
