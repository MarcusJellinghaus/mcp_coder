# Step 9 — Docs for the review rule; complexity baseline gone

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`: update the documentation for the merge redesign and the review rule, update the phase B docstring in `src/mcp_coder/workflows/create_pr/core.py`, and confirm that no `noqa: C901  # complexity baseline, #1891` remains. One commit.

## WHERE

| File | What to describe |
|---|---|
| `docs/configuration/config.md`, Auto-merge section | Auto-merge also refuses a PR with an unresolved review thread or a standing changes-requested review, by any author → `status-10:pr-created`, exit 0, no comment. Review state unreadable → `status-10:pr-created`, comment, exit 1. Rate limit on the review read → `status-10`. Add the rows to the outcome table. |
| `docs/configuration/config.md`, `merge-pr` paragraph | The difference to auto-merge: both now run the same check (CI, alert gate, review state, head); `merge-pr` also judges the mergeable state before merging, waits on CI itself, never rebases and writes no label. |
| `docs/cli-reference.md`, Auto-merge paragraph | Same rule in one sentence. |
| `docs/processes-prompts/processes/08-pr-creation.md` | Outcome table rows for open reviews and unreadable review state; the exit-code sentence: exit 1 also for "review state unreadable" although the label is `status-10`. |
| `docs/processes-prompts/processes/10-pr-merge.md` | The bot, the hub and `merge-pr` share one merge check; the review rule; no force option (resolve the thread, dismiss the review, or merge on GitHub). |
| `docs/processes-prompts/processes/71-pr-follow-up.md` | After an auto-merge refused for review state, PR-health moves unresolved trusted threads and new trusted reviews to `status-91`. These stay at `status-10`: a changes-requested review older than the last `status-91` → `status-10` relabel (already triaged, not re-reviewed); feedback from untrusted authors; any feedback on a PR by an untrusted author. |
| `docs/repository-setup/github.md`, Pull requests token row | Review reads (threads, reviews) are now also done by auto-merge and the hub merge, not only by `merge-pr` and PR-health. |
| `docs/architecture/architecture.md` | The `workflow_steps` row names the shared check (`merge_check.py`) and the review rule (if step 7 did not already cover the wording). |
| `docs/hub/requirements.md`, R-42 | Merge uses the shared merge check (squash, head SHA guard, code-scanning check, review state); refuses open review threads, changes requested, or an unreadable review state. |
| `docs/hub/data-inventory/repo.md`, `docs/hub/data-inventory/pr.md` | Rows that name the merge chain: the hub uses `check_merge` / `squash_merge` (`workflow_steps/merge_check.py`); the review state comes from the feedback the alert gate reads (no extra GitHub call); `merge_ready` stays a snapshot judgement without network calls. |
| `src/mcp_coder/workflows/create_pr/core.py`, phase B docstring (module docstring and `post_creation_checks`) | Phase B ends with the auto-merge (shared check, review state included) or the final label. |

## WHAT / HOW

- Docs describe behaviour, not history. No issue numbers in docs or docstrings.
- Use the real texts: hub status-bar texts, `merge-pr` tokens and the labels as implemented in steps 6–8.

## ALGORITHM

```
for each file above: find the paragraph / row, edit it, keep surrounding structure
search src/ for "complexity baseline, #1891": must find nothing
search src/ for "too-many-return-statements" / "too-many-statements" on the touched functions: remove the no-op ones
```

## Precondition

If the search still finds `complexity baseline, #1891` in `src/`, bring that function to C901 ≤ 15 by extracting a helper in the same module; if that is not possible without a logic change, write one line to `pr_info/.blocked.txt` naming the function and stop.

## DATA

- None.

## TESTS

- No new tests. The full unit suite must pass; `tests/test_module_exports.py` covers `__all__`.
- Slow / integration tests: none.
