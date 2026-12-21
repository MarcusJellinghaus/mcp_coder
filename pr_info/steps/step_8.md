# Step 8 — Documentation

See [summary.md](./summary.md), sections "Flow before → after" and
"Behaviour changes".

## WHERE

- `docs/configuration/toolkits.md` — Bindings table, `rebase` /
  `rebase_automated` rows ("Used by"). Add one rule bullet: rebase requests
  run in binding order, the next only when the previous is clean. A
  request's baseline runs (at the pre-rebase commit) only when it has
  findings.
- `docs/architecture/toolkit-interface.md`:
  - "Rebase" result-handling bullets (`checks.py`, `check_loop.py`,
    `engine.py`): requests one at a time in order; a per-request baseline on
    findings, kept per request; regression = keys minus that request's
    baseline; `_MAX_FIX_ATTEMPTS` and the stall guard per request; after a
    fix turn, start again at the first request.
  - Replace "Baseline checks fail to run → exit 2" with: baseline or
    post-rebase checks fail to run → reset to the pre-rebase commit, exit 1.
  - Prompt-slots bullet on `check_instructions.unattended`: the filter is
    given when the **failing request** is `test@unattended`. The fix
    prompt's check tools and shell ban come from that request's permissions.
- `docs/architecture/architecture.md` — the "Orchestrator vs. worker" bullet:
  "`rebase` compares checks before and after the rebase" → the checks run
  after the rebase, with a baseline only for a request that has findings.
- `docs/cli-reference.md` — `rebase` section, the sentence "The checks before
  and after the rebase …". Rewrite it and add at most two short sentences:
  - the checks run after the rebase, a baseline only for a failing request;
  - while a baseline runs, the folder shows the pre-rebase commit; edits to
    tracked files in that time are lost.

## Precondition

`docs/cli-reference.md` must stay at or below 750 lines (it is about 732). If
the addition cannot fit, write one line to `pr_info/.blocked.txt` and stop.

## WHAT / HOW / ALGORITHM / DATA

Docs only; no code. Keep the writing short (project writing style).

## Tests

None. The project's checks (including the file-size check) must pass.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`. Implement
> step 8 only. Update the four docs listed so they describe the new rebase
> check order, the per-request baseline, the exit code for a baseline that
> cannot run, and the request-scoped test filter. Keep the
> `docs/cli-reference.md` addition to at most two short sentences. Run the
> project's checks; all must pass. Make exactly one commit.
