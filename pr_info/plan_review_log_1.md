# review-plan review log 1

## Round 1 — 2026-11-30

**Findings**:

pr_info/steps/step_2.md:20 — medium — After #1513, `tools/jenkins_watch.py` is about 594 lines (609 + 195 − 210 on the #1513 branch). Adding `Tee`, `run()`, `--output` and the docstring lines takes it to roughly 640. That breaks #1513's goal of keeping the watcher under 600 lines for claude-mode-gate. The step should state that limit and say where the extra code goes (e.g. `Tee` and the output-opening code into `tools/jenkins_watch_labels.py` or a small sibling module).
pr_info/steps/summary.md:46 — low — The reason given for extracting `run()` ("to keep `main()` within pylint's limits") is wrong. pyproject disables pylint's whole `R` category, and ruff has no complexity rules. The same line calls the move "unchanged", but step_2.md:43 changes `print(note)` to `say(note)` inside the moved code. Either drop the extraction or give the real reason (avoid re-indenting the tail of `main()` under `try/finally`), and describe it as a move plus that one edit.
pr_info/steps/step_3.md:55 — medium — The notices table sends every watcher completion notice to step 2. Step 1.5 (step_3.md:44-45) needs an exit 2 for "`--output … exists`" to go back to step 1 instead. Step 2 (step_3.md:62-64) also lists "exit 2" as a stderr-only ending to report. That is two conflicting routes for the same notice. Add a table row or rule: completion notice with exit 2 and `--output: … exists` → `TaskStop` → step 1 with a new n.
pr_info/steps/step_3.md:44 — low — In the exit-2 race, our Monitor is already following the other session's `watch_<n>.out` and saves to the shared `<file>.cursor`. The other session's follower then skips the lines ours used up. That breaks "never skips lines" for that session. At minimum, document the risk in the skill; better, delete nothing and tell the user so they can check the other session.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 20), state that tools/jenkins_watch.py must stay under 600 lines (the #1513 goal for claude-mode-gate). After #1513 it is about 594 lines, so say where the new code goes: put `Tee` and the code that opens `--output` in tools/jenkins_watch_labels.py or a small sibling module, and leave only the thin wiring in jenkins_watch.py.
- In pr_info/steps/summary.md:46, fix the reason given for extracting `run()`. pylint's R category is disabled and ruff has no complexity rules, so pylint limits are not the reason. The real reason is to avoid re-indenting the tail of `main()` under `try/finally`. Also describe it as a move plus one edit (`print(note)` becomes `say(note)`, per step_2.md:43), not as "unchanged".
- In pr_info/steps/step_3.md, settle the two routes for a completion notice with exit 2. Add a row or rule to the notices table (around line 55): a completion notice with exit 2 and `--output: … exists` → `TaskStop` → back to step 1 with a new n. In the step 2 endings list (around lines 62-64), make clear that this case is excluded from the 'exit 2' stderr-only ending.
- In pr_info/steps/step_3.md, change the exit-2 race handling (around lines 44-45). Our Monitor may already have advanced the other session's shared `<file>.cursor`, so the skill must not delete the other session's files. It must tell the user that the other session's follower may have skipped lines and that they should check that session.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-11-30

**Findings**:

pr_info/steps/step_2.md:21 — high — Step 2 requires `tools/jenkins_watch.py` to stay under 600 lines, and the plan does not leave room for that. The #1513 branch is about 594 lines. Moving `Tee` and `open_output()` out still leaves these additions in the watcher: the sibling import block (about 4 lines), the `typing` import, the `--output` argument (about 5 lines after black), the mode check, the open with `except FileExistsError`, the tee install, the `try/finally`, the new `run()` def with its signature and Args docstring, and the `Usage:` docstring lines. That is roughly 35–45 lines, so the file ends near 630–640. Either drop the `run()` extraction and indent the tail under `try` (saves the def, signature and docstring), or move a whole context manager (validate, open, tee, restore) into `jenkins_watch_output.py`, or move more existing code out. Otherwise drop the 600-line claim.
pr_info/steps/summary.md:40 — high — The summary says that moving `Tee` and `open_output()` into `tools/jenkins_watch_output.py` keeps the watcher under 600 lines. The size estimate in the step_2.md:21 finding shows it does not. Summary bullet 2's reason for `run()` ("avoid re-indenting") also works against the size goal, because the helper adds more lines than the re-indent would. Fix both lines together with step_2.
pr_info/steps/step_3.md:58 — low — The notices table routes "exit 2 with `--output: … exists`" back to step 1. The message is on stderr, so the completion notice may give only the exit code. Step 1.5 and this row don't say how the skill tells this case apart from other exit-2 endings. Step 3 should say to read the background task output with native `Read`, the same way step 2 does for stderr-only endings.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 21), change the plan so tools/jenkins_watch.py stays under 600 lines. Drop the `run()` extraction. Add one context manager to tools/jenkins_watch_output.py that validates the `--output` mode, opens the file (handling `FileExistsError`), installs the `Tee` and restores stdout/stderr on exit. In `main()`, wrap the existing tail in `with <that context manager>(args.output):` instead of adding a `try/finally`. Then add a line budget for the watcher: about 594 lines plus the import, the `--output` argument, the `with` line and the `Usage:` docstring lines, which must come to under 600.
- In pr_info/steps/summary.md (around line 40 and bullet 2), match the revised step 2. Remove the `run()` extraction and its reason. Say that the watcher calls a single context manager from tools/jenkins_watch_output.py, which holds `Tee`, the open/validate code and the restore. Restate the under-600-line claim with the new line budget.
- In pr_info/steps/step_3.md, at the notices-table row for exit 2 with `--output: … exists` (around line 58) and at step 1.5, say how the skill tells this case apart from other exit-2 endings. It reads the background task output with native `Read`, as step 2 does for stderr-only endings, and checks for the `--output: … exists` message before going back to step 1.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-11-30

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
