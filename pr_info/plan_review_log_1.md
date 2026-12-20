# review-plan review log 1

## Round 1 — 2026-12-20

**Findings**:

`pr_info/steps/step_4.md:47` — low — New test `test_init_just_skills_no_setup_step` repeats the existing `test_just_skills_skips_config` (`tests/cli/commands/test_init.py:228`), which already asserts that `create_default_config` is not called. Add `caplog` to that test and assert `"define-labels" not in caplog.text` instead of writing a second test.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 47), drop the new test `test_init_just_skills_no_setup_step`. Instead, have the step extend the existing `test_just_skills_skips_config` in tests/cli/commands/test_init.py (line ~228): add the `caplog` fixture and assert `"define-labels" not in caplog.text`.

**Changes**:

applied
applied

## Round 2 — 2026-12-20

**Findings**:

`pr_info/steps/step_2.md:58` — low — The text to append to `docs/cli-reference.md:616` ("; otherwise it prints that `/analyse` is not set up") is wrong in one case. "Otherwise" also covers flag off with an existing `analyse-command.yml`. That case prints the "left unchanged" note, not the "not set up" line. Change the wording to "with the flag off and no `analyse-command.yml`, it prints that `/analyse` is not set up".

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 58), change the text to append to docs/cli-reference.md:616. Replace "; otherwise it prints that `/analyse` is not set up" with "; with the flag off and no `analyse-command.yml`, it prints that `/analyse` is not set up". With the flag off and an existing `analyse-command.yml`, the command prints the "left unchanged" note instead.

**Changes**:

applied
applied

## Round 3 — 2026-12-20

**Findings**:

pr_info/steps/step_6.md:79 — medium — The wiring test can't be written as specified. `run_verify_err_sections` calls `capsys.readouterr()` itself and returns only the exit code and the `[ERR]` section titles, so the captured output is used up before the test can check it for "analyse-command.yml is missing". Use `run_verify(probes, project_dir=str(tmp_path))` and read `capsys.readouterr().out` once, then get the sections from that text with `err_sections(...)` and check the warning in the same text.

**Decisions**:

dismiss

**Changes**:

dismiss
