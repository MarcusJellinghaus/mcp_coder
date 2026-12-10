# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_3.md:69 — medium — The Operator section gives `from_status="status-17f-tasks"`, which is not a real label. The full name is `status-17f-tasks:code-review-open-tasks`. `github_issue_set_status` needs full, existing label names, and step_2's operator passes `from_status` "exactly as the prompt gives". So the 17f→17 write would fail and stop the run every time. The same risk applies to the clear-cut `status-07` → `status-17` write, where the full name is `status-07:code-review`. Fix: write the full label names, and add a rule that `status` and `from_status` in the operator launch prompt must be full `status-*:…` names.
pr_info/steps/step_3.md:14 — medium — The gate token `live test: background-ok` is never defined, here or in summary.md:43-48. Acceptance 1 has three checks: (a) no prompt after several user replies, (b) the result line and the exit-2 log line reach the agent, (c) `TaskStop` ends the `merge-pr` process. If (b) fails the fallback applies; if (c) fails the run must stop and be reported. State that `background-ok` means all three passed. Also give (c) its own failing outcome, so a failed stop check cannot be recorded as `background-ok` or `redirect-fallback`.
pr_info/steps/summary.md:46 — low — The implement workflow runs step 3 right after step 2. Step 3 will therefore usually write `.blocked.txt` (→ `status-06f-blocked`) before the live test can happen. The gate does not say this or how to resume: after recording the comment, reset to `status-05:plan-ready`.
pr_info/steps/step_1.md:61 — low — The test file does not follow the source layout. The script is `tools/hooks/epic_run_operator_allow.py`; the existing nested tools follow the layout (`tools/mlflow/…` → `tests/tools/mlflow/…`), so the test belongs at `tests/tools/hooks/test_epic_run_operator_allow.py`. Fix the path in summary.md:55, step_1.md:6/8/13 and step_4.md:35 as well.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 69), replace the short label `status-17f-tasks` with the full name `status-17f-tasks:code-review-open-tasks`. Write every other status label in the Operator section, including the clear-cut `status-07` -> `status-17` write, by its full name (`status-07:code-review`, plus the matching full `status-17:...` name). Add a rule that `status` and `from_status` in the operator launch prompt must always be full `status-*:...` label names.
- In pr_info/steps/step_3.md (around line 14) and pr_info/steps/summary.md (lines 43-48), define the gate token `live test: background-ok` as meaning all three Acceptance 1 checks passed: (a) no prompt after several user replies, (b) the result line and the exit-2 log line reach the agent, (c) `TaskStop` ends the `merge-pr` process. Give check (c) its own failing outcome that stops the run and is reported. A failed stop check must never be recorded as `background-ok` or `redirect-fallback`.
- In pr_info/steps/summary.md (around line 46), state that step 3 usually runs right after step 2. It will therefore write `.blocked.txt` (-> `status-06f-blocked`) before the live test can happen. Say how to resume: record the live-test comment, then reset the issue to `status-05:plan-ready`.
- Move the planned test path to `tests/tools/hooks/test_epic_run_operator_allow.py`, matching the source layout `tools/hooks/epic_run_operator_allow.py`. Update every reference: pr_info/steps/summary.md:55, pr_info/steps/step_1.md lines 6, 8, 13 and 61, and pr_info/steps/step_4.md:35.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

pr_info/steps/step_4.md:79 — medium — The plan changes the tool-inventory §1 `git_branch` row from `A` = `S` to `S, H`. That is wrong once step 3 lands. `epic_run` is the only skill whose `allowed-tools` grants `mcp__mcp-workspace__git_branch` (a search of `.claude/**` finds no other), and step 3 removes it. The value should be `H` alone, not `S, H`.
pr_info/steps/step_4.md:60 — low — The `docs/repository-setup/README.md` edit adds only the agent row. The new `tools/hooks/epic_run_operator_allow.py` gets no internal (`I`) row, unlike the other mcp-coder-only `tools/` entries in that table (`tools/mlflow/*`, `tools/safe_delete_folder.py`).

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 79), change the planned tool-inventory §1 `git_branch` row value from `S, H` to `H` alone. Step 3 removes `mcp__mcp-workspace__git_branch` from the `epic_run` skill's `allowed-tools`, and `epic_run` is the only skill that grants it.
- In pr_info/steps/step_4.md (around line 60), extend the `docs/repository-setup/README.md` edit with an internal (`I`) row for `tools/hooks/epic_run_operator_allow.py`, next to the agent row. Use the same format as the existing mcp-coder-only `tools/` entries (`tools/mlflow/*`, `tools/safe_delete_folder.py`).

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
