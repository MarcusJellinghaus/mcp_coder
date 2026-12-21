# Step 4 — Contract doc and `/jenkins_watch` skill

Bring `docs/hub/watch-contract.md` and the `/jenkins_watch` skill in line with
steps 2–3. Documentation only. See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and implement `pr_info/steps/step_4.md` only
> (steps 1–3 are done). Edit the two documents; keep each row's existing style
> and change only what this feature changes. One commit.

## WHERE

- `docs/hub/watch-contract.md`
- `.claude/skills/jenkins_watch/SKILL.md`

## WHAT — `docs/hub/watch-contract.md`

1. **"Saved logs" list:**
   - Failed build: keep "from `LogCache`", drop "(no new request)".
   - New bullet: **Look-back finding and start-check problem** — the build's log
     is read through `LogCache.get` (a cache miss downloads it with the watch's
     own Jenkins client, created on the first download), saved and scanned (the
     `log:` block). `--since`: the newest 5 findings (`FINDING_LOGS`). A failed
     download prints `  log download failed: <error>`; the result still prints.
   - "No other build's log …": drop "start-check builds"; replace the sentence
     "A build that finished before start has no log (#1872 decision 3; WX-28)"
     with: the hub still makes no request for builds that failed before it
     started (#1872 decision 3); the watch does (WX-19, WX-28).
2. **Line formats:**
   - log-scan `label:` row: add that a finding's or start-check problem's block
     prints the log's own last label change (`  label: <change>`, scrubbed, as
     the log has it: `A → B`, `A → A` or a bare label). It does not compare with
     the row's status, does not set the announced label and suppresses no
     GitHub-read `label:` line.
   - look-back row: each `unresolved` line is followed by its `log:` block (the
     newest 5); then `[HH:MM:SS] look-back: <n> older finding(s) without a log
     block` when there are more; all before the `RESULT:` / `EVENT: unresolved`
     lines. Add the new info line to the format column.
   - start check row: a `newest` build with a bad end is followed by its `log:`
     block.
   - `log:` scan block row, "printed when": a failed build, a look-back finding
     (newest 5), a start-check problem; for the latter two the `  label:` line is
     the log's own change (see above). "No other build".
3. **Deliberate differences:**
   - WX-19: new-watch column — findings still come from build statuses only, but
     the newest 5 findings print the old watcher's `log:` block and `  label:`
     line; still no `label` finding and no `log unreadable` line (a failed
     download prints `log download failed`). Why: add #1969.
   - WX-24: new-watch column — failed builds, look-back findings (newest 5) and
     start-check problems: saved and scanned; others (successful, heartbeat)
     nothing; stalled tail unchanged.
   - WX-28: new-watch column — the start check's problem build gets its log
     read (downloaded when not cached): `log:` block, the log's `  label:`
     line, saved log; the label result still comes from the GitHub read. Why:
     #1969; #1872 decision 3 holds for the hub only.
4. **Scenario rows** (insert the block, abbreviated as the doc does:
   `  log: <log dir>/jenkins_log_<issue>_implement_<n>_<YYYY-MM-DD_HH-MM-SS>.txt (<n> lines; …)`<br>`…`):
   - WC-01: block after the `newest` line; drop "No `log:` block, no `  label:`
     line, no saved log"; say the log is saved. Diff column: WX-28 (unchanged
     ID, new meaning).
   - WC-44, WC-62, WC-92, WC-93, WC-94: a block after each `unresolved` line.
   - WC-68: block after `newest failure #1`.
   - WC-78: blocks after the `unresolved` lines, before the `EVENT:` lines.
   - New rows (next free WC numbers): the limit (7 findings → 5 blocks, info
     line) and a failed download (`  log download failed: <error>`, result still
     printed). Check the doc for the next free WC ID.

## WHAT — `.claude/skills/jenkins_watch/SKILL.md`

Before editing, check the base branch: has #1878 (removes the old watcher)
merged? Edit the text that is there. The download command for a finding
without a block is then:
- #1878 merged: `tools/jenkins_download_log.sh <job_path> <n> <run folder>/<file>`
  plus a search;
- #1878 not merged: `tools/jenkins_watch.sh --inspect <build> --job <job_path> --log-dir <run folder>`
  (mcp-coder repository only).

Below, `<download command>` means that command.

- `problem` row: also covers the start check (the newest build had already
  ended badly at start): its `log:` block and the log's `  label:` line follow
  the `newest` line, as for a live failure; the `unstable` rule reads that
  `label:` line.
- `unresolved <n>` row: the blocks of the newest 5 findings are in
  `watch_<n>.out` (log path, command-section range, matches, the log's
  `  label:` line); analyse from them (step 3). The `unstable` rule applies to
  each block's `label:` line. Only the findings printed without a block (past
  the first 5; the `look-back: <n> older finding(s) without a log block` line
  counts them) need the `<download command>` (see above:
  `tools/jenkins_download_log.sh` if #1878 has merged,
  `tools/jenkins_watch.sh --inspect` if not). Drop the "each `unstable`
  finding needs that download" sentence (`--inspect` or
  `jenkins_download_log.sh`, whichever the base branch has).

## Done when

Both documents describe the new behaviour; no other text changes.
