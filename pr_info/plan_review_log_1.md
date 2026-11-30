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
