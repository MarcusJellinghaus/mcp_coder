# Step 5 — Docs match the behaviour

Implements item 3 (Docs) of #1996. Documentation only, no code.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Steps 1–4 are done. Read the code of `cleanup.py`, `session_restart.py` and `cycle.py` where a doc statement depends on it.
> Keep edits minimal: fix the named statements, don't restructure the page. This step is one commit.

## Precondition

`docs/coordinator-vscodeclaude.md` still documents the `launch` dry run (without `--cleanup`). If #1587 has removed it on this branch, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `docs/coordinator-vscodeclaude.md`
- `docs/hub/data-inventory/session.md`
- `docs/hub/data-model.md`
- `docs/cli-reference.md`

## WHAT / HOW

### `docs/coordinator-vscodeclaude.md`

1. **One list of restart skip reasons.** Add it under "Restart verification" (decision 6). It replaces the `!!` entries of "Status indicators" that the display never shows. Restart reasons appear in the log, in the hub (after a requested run) and in the "Open session" message, not in the status table. The branch reasons (`No branch`, `Multi-branch`, `Git error`) carry the `branch check:` prefix there, e.g. `branch check: No branch` (step 3 DATA). The list:
   - `No branch`: the status needs a linked branch (`requires_branch` in `labels.json`), and no linked branch was found or the lookup failed
   - `Multi-branch`: the lookup is ambiguous. Three causes: several linked branches, several open PRs, or several branch names matching the issue number. Removing a link helps only for the first.
   - `Git error`: fetch, checkout or pull failed
   - `issue data missing`
   - `repo … not in config`
   - `workspace file missing`
   - `launch failed: …`
   - `status update failed: …`, `branch check failed: …`, `session files not updated: …`
   - `window opened, session not saved` (a failure)

   Log levels: `repo … not in config` is INFO; launch errors and `window opened, session not saved` are ERROR; the others are WARNING.
2. **Status indicators.** Remove `!! No branch`, `!! Dirty` and `!! Git error`. Add `!! dirty` (the real spelling), `!! issue facts unknown` and `!! no status label`.
3. **Restart verification.** Steps b, d and g name the reason instead of `show "!! …"`. Add the "Multi-branch" skip. Dirty folders are skipped by the assessment before restart runs, so drop the dirty check from this list or mark it as the assessment's.
4. **Restart behaviour table.**
   - The Indicator column of the skip rows names the reason (e.g. `Skip: No branch`), not an `!!` indicator.
   - Dirty rows: the action is the assessment's skip (`!! dirty`), and Git Fetch is `-`, because fetch never runs for them.
5. **Scenario 4.** Display `!! dirty`, skipped by the assessment.
6. **Scenario 5 and Scenario 8.** Keep the reason and drop the `Display: "!! …"` line, e.g. `Reason: No branch (in the log, hub, Open session message)`.
7. **Scenario 6.** Its fix contradicts decision 5. Name the three causes, and say unlinking helps only when several branches are linked. Drop the `Display: "!! Multi-branch"` line, so only the reason remains.
8. **Scenario 2.** A running VS Code shows `(active)`. Delete appears only after the window is closed and the 5-minute wait is over (`-> Delete (with --cleanup)`).
9. **State transitions.** The `!! Multi-branch` / `!! No branch` / `!! Dirty` entries name reasons; dirty shows `!! dirty`.
10. **"Status changes (01→04): Auto-switch to linked branch".** Replace it: in the normal cycle a changed status makes the session stale. A clean folder is deleted (only listed without `--cleanup`), and a dirty one is kept. "Open session" in the hub does switch the branch.
11. **Priority order.** The assessment decides the ignore label, stale and the native blocker before restart runs. Branch reasons come from restart, after a Restart decision. Reorder:

    ```
    active
    ignore label / stale -> Delete (clean) / Skip (dirty)
    native blocker -> Hold
    Restart -> restart skip reasons
    ```

    Keep the existing notes on the time guard.
12. **Rate limits section.** "A session whose issue state cannot be fetched is never treated as closed or stale" becomes "… is skipped (neither restarted nor deleted); one whose folder is gone is still removed." Add to the `vscodeclaude launch` bullet that orphans are still removed. A small conflict with #2001 on `main` is expected later; do not anticipate it.
13. **The epic's rules.** Add two short sentences near "Restart verification":
    - unknown issue facts mean skip
    - a failed step before the launch means no launch
14. **Orphans.** "Orphaned sessions are automatically removed" is still true. Add: with or without `--cleanup`, including the leftover `.code-workspace` file.

### `docs/hub/data-inventory/session.md`

The Reopen bullet names the `skip_reasons` sink. Replace it: the reopen reads the skip reason from the `RestartResult` that `restart_closed_sessions` returns.

### `docs/hub/data-model.md`

The `LaunchOutcome` row says "filled by the deciding functions". Change it: `restarted` comes from the callers' shared helper `record_restarted` (`session_restart.py`), and `removed_missing` only from cleanup.

### `docs/cli-reference.md`

The `--cleanup` bullet of `vscodeclaude launch`: records whose folder is missing (and their `.code-workspace` file) are removed even without `--cleanup`.

## ALGORITHM

None (docs only).

## DATA

None.

## TESTS

None to write; the existing suite must stay green. Slow or integration tests that exercise this step: none.
