# Step 9: Documentation

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_9.md`, then update the docs for
> issue #2046 ("Docs to update", "Consequences", "Workaround"). Describe the code as
> implemented; read it before writing. Change documentation only.

## WHERE

- `docs/coordinator-vscodeclaude.md`: cleanup, session states, decision matrix,
  troubleshooting
- `README.md`: step 4 of "Work with it"
- `docs/hub/architecture.md`, `data-model.md`, `data-inventory/row-view.md`,
  `data-inventory/session.md`, `open-decisions.md` (D-30)

## WHAT

- macOS detection: silent check, `code --status` only before an action (brief Dock icon),
  remembered answers, cleanup possibly more than 30 minutes after closing a window.
- Setup process: the session shows open and can't be force-deleted (macOS, Linux).
- Fallback (Linux, broken pywin32, macOS "can't tell"): closed folders are **not** cleaned
  up or restarted automatically; Force-delete and Open session are the routes; no new
  session starts while the old folder exists; open windows can exceed `max_sessions`.
- Limits: VS Code Insiders, VSCodium, a separate `--user-data-dir`, and a hand-started
  `claude` are not detected.

## HOW

Edit existing sentences that promise automatic delete or restart; add no new documents.

## ALGORITHM / DATA

None.

## TESTS

None; documentation only. Integration tests: none.
