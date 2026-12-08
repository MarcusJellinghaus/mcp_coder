# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:139 — high — The plan leaves out the merge-control addition from the issue comment (agreed after approval, and it extends the AC). Missing pieces: the user can switch the opt-in on or off at any point, with the latest journal line winning, also on resume. Per-issue `merge-self #N` journal lines keep the "PR #N for #X is ready to merge" stop even while the opt-in is on, and are read on resume. Those issues are marked in the status table. Fix the Merge bullet here and also the Status table (:163), Flow resume (:90), Logs (:199) and Stops (:151).
pr_info/steps/step_1.md:95 — high — The work-picker order conflicts with the branch rule at :127. The picker ranks "released `01b` final round in a free lane" above "human step that blocks the bots" (clear-cut fixes, failure-label steps, `17f-tasks`, PR triage are all branch steps). But :127 says "a pending branch step goes before a new lane". When both are pending, the prose gives opposite answers. State one resolution in the Flow, e.g. "a pending branch step: launch no new lane, wait for the running lanes to drain, run it, then resume the picker".
pr_info/steps/step_1.md:117 — medium — "An open blocker at `status-99:merged` passes too" cannot happen, because :115 releases only when `blocked_by_open` is 0. As written, a dependant whose blocker merged into a non-default base (open at `status-99`) is never released. "End" then never fires and no stop names this. Either count open `status-99:merged` blockers as released, or make that case an explicit stop.
pr_info/steps/step_1.md:90 — medium — Resume reads only the held set and the merge opt-in from the journal. The "one clear-cut fix per sub-issue per hand-off kind" rule (:123) also needs the earlier fixes, which only the journal holds. Without this, a resumed run can make a second fix and start the `07`↔`17` loop the rule exists to prevent. Add clear-cut fixes to what is read from the journal on resume and to the journal-line list at :199.
pr_info/steps/step_1.md:139 — medium — "With it, merge a ready PR yourself" names no way to merge, and the summary (:30) keeps the merge tool out of the skill until #1534 lands. Until then the manager has to improvise (Bash `gh`/API) or cannot act. Add a fallback, e.g. "no merge tool available → the ready-to-merge stop".

**Decisions**:

tasks

- pr_info/steps/step_1.md:139 (Merge bullet): add the merge-control addition agreed in the issue comment. The user can switch the merge opt-in on or off at any point, and the latest journal line wins, also on resume. A per-issue `merge-self #N` journal line keeps the "PR #N for #X is ready to merge" stop for that issue even while the opt-in is on, and these lines are read on resume. Reflect this in the Status table (:163) by marking `merge-self` issues, in Flow resume (:90) by also reading `merge-self` lines and the latest opt-in line, in Logs (:199) by listing the opt-in on/off and `merge-self #N` journal lines, and in Stops (:151) by noting that the ready-to-merge stop still applies to `merge-self` issues.
- pr_info/steps/step_1.md:95 and :127: settle the conflict between the work-picker order and the branch rule, and state the one answer in the Flow. While a branch step is pending (clear-cut fix, failure-label step, `17f-tasks`, PR triage), launch no new lane, including a released `01b` final round. Wait for the running lanes to drain, run the branch step, then resume the picker. Make the picker list at :95 and the rule at :127 say the same thing.
- pr_info/steps/step_1.md:115-117: remove the contradiction about blockers at `status-99:merged`. Define the release condition so that an open blocker at `status-99:merged` counts as resolved, i.e. release when every open blocker is at `status-99:merged`, not only when `blocked_by_open` is 0. A dependant whose blocker merged into a non-default base then gets released and End can fire.
- pr_info/steps/step_1.md:90 and :199: add earlier clear-cut fixes (sub-issue + hand-off kind) to the state read from the journal on resume. Make sure the journal-line list at :199 includes a clear-cut-fix line carrying the sub-issue and the hand-off kind, so the one-fix-per-sub-issue-per-hand-off-kind rule (:123) survives a resume.
- pr_info/steps/step_1.md:139 (Merge bullet): add a fallback for when no merge tool is available to the skill (until #1534 lands). In that case the manager does not merge, even with the opt-in on: it takes the "PR #N for #X is ready to merge" stop. Say explicitly not to improvise with Bash `gh` or API calls, and keep this consistent with the summary at :30.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:171 — high — The ready-to-merge message now goes out only "when ready", and readiness is read only on an event (`PR created` line or a `status-10` row at the next rebuild). CI is usually still running when the `PR created` line arrives, and a PR with red CI or a non-clean mergeable state never becomes ready. In list mode the watcher reports nothing for a `status-10` entry until the PR merges or closes. So on the last open sub-issue, or whenever no other event follows, the "PR #N for #X is ready to merge" stop never fires and the run waits silently. That breaks the issue's requirement that the merge stop stays (§5). Fix: when the PR is not ready, either send the stop anyway with its readiness state (merge only when ready), or name the re-check trigger, and make a red CI or a non-clean mergeable state a stop.
pr_info/steps/step_1.md:202 — medium — Holds, the merge opt-in, `merge-self` and clear-cut fixes are read on resume "from the journal", but the journal is `<epic>_<date>.md`, so a run resumed on a later day finds a new or empty file. Holds would be lost (held sub-issues analysed and approved), and so would the one-fix-per-hand-off-kind count. Also say which journal files are read on resume and in what order (e.g. all of the epic's dated journals, oldest first, latest line wins). Keep `<epic>_bash_commands.md` out of that set. Apply the same wording at :92.
pr_info/steps/step_1.md:129 — medium — Branch steps wait until "no lane runs", and a lane stays busy until its approval returns, including while it waits for the user's answer to an analysis question. Two lanes parked on unanswered questions then block every failure-label step, `status-17f-tasks` and clear-cut fix (bot-blocking work), even though no analyst is reading the checkout. The issue's rationale only covers analysts that are reading the checkout. State that a branch step waits only for running analyst / updater / approver agents, not for a lane waiting on the user. Keep :102 consistent with that.

**Decisions**:

tasks

- pr_info/steps/step_1.md:171: make sure the "PR #N for #X is ready to merge" stop cannot be lost silently. When the `PR created` line or a `status-10` row shows a PR that is not ready yet, send the stop anyway and include its readiness state (CI pending, red, or mergeable state). Merge only when the PR is ready. A red CI or a non-clean mergeable state is a stop. Keep the opt-in and `merge-self` rules unchanged.
- pr_info/steps/step_1.md:202 and :92: say which journal files are read on resume. Read all of the epic's dated `<epic>_<date>.md` journals, oldest first, with the latest line winning, so that holds, the merge opt-in, `merge-self` and clear-cut fixes survive a resume on a later day. Keep `<epic>_bash_commands.md` out of that set. Use the same wording at both places.
- pr_info/steps/step_1.md:129 and :102: state that a pending branch step waits only for running analyst, updater and approver agents to finish. It does not wait for a lane that is parked on an unanswered user question. Make :102 say the same.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

No critical or high findings in round 3. One medium finding is below; the supervisor will only act on critical/high from this round.

pr_info/steps/step_1.md:100 — medium — Work picker item 3 (and ALGORITHM line 59) says "an unanalysed `status-01` sub-issue". The `Resume` rule is dropped and a sub-issue stays at `status-01` until its approval returns, so this wording also matches a sub-issue that is already being analysed in the other lane. When a lane frees up, the picker can launch a second analysis on the same sub-issue. Fix: say "a `status-01` sub-issue not already in a lane".

**Decisions**:

dismiss

**Changes**:

dismiss
