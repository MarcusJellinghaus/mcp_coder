# Step 10 — Docs: the hub replaces the `.bat` loop

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md` only.
> Docs only, no code. Run the checks listed in the summary (they must still
> pass). Produce one commit for this step.

## WHERE

- `docs/coordinator-vscodeclaude.md`
- `docs/hub/data-model.md`
- `docs/hub/architecture.md`

## WHAT

`docs/coordinator-vscodeclaude.md`: a short section "Running from the hub"
near the top-level usage:

- `mcp-coder hub` with **Launch interactive** on (toolbar, and per repo in
  Settings → Repos…) runs the same cleanup → restart → launch cycle as
  `mcp-coder vscodeclaude launch --cleanup`, every 3 min, for the enabled repos
  only. It replaces the `.bat` loop.
- Run only one of the two. The sessions file has no lock across processes; the
  hub shows a duplicate session for one issue in dark red.
- `--no-launch` makes the hub view-only for that run (no launch, no cleanup, no
  open / delete actions); `hub.json` is unchanged.
- Sessions of repos no longer in `config.toml` only get REMOVE_MISSING (folder
  gone); their other sessions stay.
- Each action writes one `mcp_coder.hub.launch` line in `hub.log`
  (`<repo>[#<n>] <kind>[: reason]`); repeated skips are logged only when they
  change.

`docs/hub/data-model.md`:

- The `LAUNCH_OUTCOME` row (§ part keys, `sources/launch_outcomes.py`) → the
  cycle's row facts `LAUNCH_OUTCOMES` in `cycles/interactive_launch.py`; add
  `LAUNCH_CAPACITY` (cycle global fact) and the `SESSION_CELL` cell.
- The `LaunchOutcome` row: "via F1's source" → "via the `interactive_launch`
  cycle's row facts".
- The sessions-file row: writers include F1's `open_session` (through G2); a
  process-local `SESSIONS_LOCK` serialises the hub's writers.

`docs/hub/architecture.md`:

- §4 Threads: actions (2) plus long-running actions (2, `Action.long_running`),
  joined up to the stop timeout.
- §4 Concurrency, "Sessions file": the hub serialises its own writers with a
  process-local lock (cycle, open / delete), taken before `DETECTION_LOCK`. There
  is still no lock across processes, so run either the `.bat` loop or Launch
  interactive.

## HOW

Keep the existing style of each doc: short bullets, no history ("added in …").

## Tests

None. Run the usual checks to confirm nothing else changed.
