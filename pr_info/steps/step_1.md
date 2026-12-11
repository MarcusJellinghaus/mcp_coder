# Step 1 — Logging doc + links

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only: create
> `docs/architecture/logging.md` with the content below, shrink `docs/cli-reference.md:69` to the
> default level plus a link, and add the doc to `docs/README.md` under "Architecture & Design".
> No code changes. Run the quality checks (mypy, ruff, unit pytest) — they must still pass.
> One commit: `docs: add log level strategy (logging.md)`.

## WHERE

- Create `docs/architecture/logging.md`
- Edit `docs/cli-reference.md` (the paragraph at line 69, under "Global Options")
- Edit `docs/README.md` ("### Architecture & Design" list)

## WHAT

### `docs/architecture/logging.md`

Title `# Logging: which level for what`. Content (keep it short; wording from issue #1752):

1. Intro paragraph:
   - The CLI default is `--log-level OUTPUT`. The coordinator defaults to INFO and passes its level
     to the executor commands (`workflows/coordinator/command_templates.py`); Jenkins executor runs
     use the configured level — this repo's Jenkins setup runs them at OUTPUT.
   - The OUTPUT log alone should tell what the run did, why it took each branch, and how it ended.
   - Jenkins marks a build UNSTABLE on any `WARNING:` / `ERROR:` line, so a run that went as
     expected prints neither.

2. Level table:

| Level | Use for | Example |
|---|---|---|
| ERROR | The run failed — one failure report, where the failure is decided | the failure banner (`handle_workflow_failure`), e.g. its `Error: <reason>` line |
| WARNING | The run goes on, but with a weaker result than intended, or a configuration problem; a human should look | `WARNING: pytest marker "integration": no tests selected - its 1 test also carries "claude_cli_integration" (excluded). Remove the marker or the second tag` |
| OUTPUT | The story: stage starts, decisions with their reason, a stage failure the run recovers from, unusual outcomes that ended fine, the end line, label changes | `Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py) - aborted, branch unchanged` |
| INFO | Detail inside a stage: guards, sub-steps, retries, check results, file paths, `log_phase` timings | `test@unattended ok: 5210 passed (9m 40s)` |
| DEBUG | Mechanics: commands and their output, prompts, permissions | `git rebase origin/main` |

3. Rules (numbered, verbatim intent):
   1. **The code that knows the consequence picks the level.** Libraries and step functions return
      expected outcomes (conflict, nothing to do, already up to date) and log them at INFO at most;
      the workflow decides OUTPUT, WARNING or ERROR.
   2. **An expected path is never a WARNING.** A fallback about to run is OUTPUT.
   3. **A configuration problem is a WARNING, even when the run can continue** — one line that names
      the cause and the fix (e.g. a pytest marker group that can never select a test,
      MarcusJellinghaus/mcp-tools-py#328).
   4. **One failure report per failed run.** The shared failure banner (`handle_workflow_failure`:
      `WORKFLOW FAILED` / `Category:` / `Stage:` / `Error:`) counts as one. Code that raises or
      returns an error to its caller doesn't also log it as ERROR.
   5. **OUTPUT line shapes:** stage start `<Stage>[ n/m]: <what>`; stage result only when it says
      something new; end line `<Workflow>: <ok|failed> - <key facts> (<duration>)`; label line from
      `update_workflow_label`.
   6. **Plain words, not internal values:** `stopped on conflicts (likely in 2 file(s): …)`, not
      `conflict`.
   7. **Durations on OUTPUT** only on the end line and on result lines that are on OUTPUT anyway
      (e.g. `Conflicts resolved (39s)`); long check stages report their time through the end line
      (`checks 28m 0s`).

4. Section `## Example: fix-conflict` with three code blocks:
   - success via LLM rebase — the 8-line block from `summary.md`;
   - LLM rebase fails:
     ```
     Rebase 1/2: git-only rebase onto origin/main
     Git-only rebase stopped on conflicts (likely in 2 file(s): theme.py, main_window.py) - aborted, branch unchanged
     Rebase 2/2: LLM rebase onto origin/main
     Resolving 2 conflicted file(s) via LLM: theme.py, main_window.py
     Conflicts resolved (41s)
     LLM rebase failed: 3 unfixed regression(s); pre-rebase state restored
     ERROR: ============================================================
     ERROR: WORKFLOW FAILED
     ERROR: Category: pr_merge_conflict
     ERROR: Stage: Merge-conflict verdict
     ERROR: Error: still conflicting - rebase stopped on conflicts - 3 unfixed regression(s); pre-rebase state restored
     ERROR: ============================================================
     Successfully updated issue #1732 label: status-72:fixing-merge-conflict → status-74:pr-merge-conflict
     ```
   - git-only success:
     ```
     Rebase 1/2: git-only rebase onto origin/main
     Fix conflict: ok - git-only rebase (1m 12s)
     ```
   One sentence after the examples: `mcp-coder rebase` (interactive) shares the rebase lines but
   keeps its start and check-stage lines at OUTPUT; instead of `LLM rebase failed: <reason>` it
   logs `Aborted: <reason>` at OUTPUT for exit 1 and a rejected push, and the bare reason at ERROR
   for exit 2 (guards, base, branch check).

### `docs/cli-reference.md`

Replace the paragraph at line 69 with:

```
OUTPUT is the default level. Which level each kind of line uses: [Logging](architecture/logging.md).
```

### `docs/README.md`

Add below the "Toolkit Interface" bullet:

```
- **[Logging](architecture/logging.md)** - Which log level to use for what, and the OUTPUT line shapes
```

## HOW / ALGORITHM / DATA

Docs only — no code, no tests.
