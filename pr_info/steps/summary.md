# Summary — #1891: one shared merge check, refuse open reviews; split coordinator cycle and commit-message generation

Paths are relative to `src/mcp_coder/` unless they start with `tests/` or `docs/`.

## Goal

1. **Part 1 (steps 1–2):** split `_run_cycle` and `generate_commit_message_with_llm` below C901 15. Extract function only, behaviour unchanged, tests unchanged.
2. **Part 2 (steps 3–7):** one shared merge check and one merge attempt with a neutral result, used by the bot (`run_auto_merge`), the hub merge actions and `gh-tool merge-pr`. No repo-URL mode in `run_auto_merge`; the shared result has no label id.
3. **Part 3 (steps 8–9):** the bot and the hub refuse a PR with an unresolved review thread, a standing changes-requested review, or an unreadable review state.

## Architectural / design changes

### Before

```
create-pr / fix-ci / fix-conflict ─┐
hub merge / merge_pr (repo URL) ───┴─> run_auto_merge (mode switch on Target type) ─> MergeOutcome(label_id, ...)
gh-tool merge-pr ─────────────────────> _decide (own sequence of the same helpers)
```

### After

```
                      workflow_steps/merge_check.py  (neutral, no labels)
                      ├─ find_single_pr(target, branch)
                      ├─ check_merge(target, branch, number, sha, *, wait_ci, judge_mergeable) -> MergeCheck
                      ├─ squash_merge(target, pr, sha) -> MergeAttempt
                      ├─ review_block(feedback), check_ci_on_sha, is_real_green, pr_head_sha
                      └─ MergeReason, READY_STATES
                            ▲               ▲                    ▲
 bot: workflow_steps/merge.py     hub: hub/core/actions/merge.py    cli/commands/merge_pr.py
 run_auto_merge(project_dir)      _merge_chain(repo_url, ...)       _decide
 check → attempt → rebase once    check → attempt, no rebase        check(wait_ci, judge_mergeable)
 → MergeOutcome (label, fields)   → _HubMerge → status-bar text;    → refusal tokens / exit codes
                                    issue row: MergeOutcome for
                                    finish_merge_outcome
```

- **New module `workflow_steps/merge_check.py`** holds everything the three callers share. It knows nothing about labels or comments. `merge.py` keeps only the bot part (outcome type, rebase loop, comment fields, issue resolution).
- **One reason vocabulary.** `MergeReason` (moved into `merge_check.py`) is used by the check, the bot's `MergeOutcome.reason` and the hub's texts. The existing values stay; new ones: `threads`, `changes_requested`, `review_read_failed` (step 4, returned by `review_block`; the bot and the hub see them only from step 8) and `ci_failed`, `ci_not_green`, `not_mergeable` (step 5). No translation table between check and bot or hub.
- **Check** (`check_merge`): order CI wait (only `wait_ci`) → alert gate → mergeable state (only `judge_mergeable`) → review judgement (part 3, always) → head check (always). Returns `MergeCheck` with `reason=None` for ready, else the reason plus detail, the feedback the alert gate read, the mergeable state and the rate-limit reset. Rate limits raised by GitHub calls and 401/403 propagate, so each caller keeps its existing exception mapping.
- **Attempt** (`squash_merge`): the existing function now returns `MergeAttempt(kind, result)`, with `kind` one of `merged`, `pr_changed` (409), `rate_limited` (429), `refused`, `error`.
- **Caller rules:**

  | Caller | `wait_ci` | `judge_mergeable` | Rebase | Mergeable poll after refused merge |
  |---|---|---|---|---|
  | bot | when it has no verified SHA (and after a rebase) | no | once on `dirty` / `behind` | yes |
  | hub | no | no | never | yes |
  | `merge-pr` | yes | yes | never | no |

- **Head comparison before the first check:** the bot (only when `verified_sha` is given) and the hub compare the looked-up PR's `head_sha` with the verified SHA, without a GitHub call. Skipped after the rebase.
- **Hub** has its own small result type `_HubMerge(reason, fields, rate_limit_reset[, detail])` (`reason=None` = merged). Only the issue-row action turns it into a `MergeOutcome` (`merged` / `merge_failed`) for `finish_merge_outcome`.
- **One builder for the `merge_failed` comment fields:** `merge_failed_fields` and `auth_failed_fields` in `workflow_steps/merge.py`, used by the bot and the hub. The hub appends `Branch` and `PR` (no `PR` when the lookup did not succeed).
- **`MergeOutcome.failed`** (part 3): an optional exit flag, excluded from equality. `exit_failure` is the flag when set, else `label_id in _EXIT_1_LABELS`. Exit code and WORKFLOW FAILED banner both read it.

### Behaviour changes (decided in the issue)

| Change | Step |
|---|---|
| Head check after the alert wait for all callers; plus the head comparison before the first check (bot with `verified_sha`, hub) | 6 (hub), 7 (bot) |
| Bot: 409 from the merge call → `pr_created`, reason `pr_changed`, exit 0, no comment (was `merge_failed`) | 7 |
| Hub path no longer logs the `auto_merge` phase | 6 |
| Bot / hub refuse open review threads, standing changes-requested reviews and an unreadable review state | 8 |

Everything else stays: labels, exit codes, comment fields, hub texts, `merge-pr` tokens and stdout lines, log lines, phase names `auto_merge` / `code_scanning_wait`.

### Interim rule in part 2 (removed in step 8)

`merge-pr` judges the review state on the check's feedback when the check is ready **or** returned `pr_changed`. That keeps its token for "head moved and threads" at `threads`, as today. Step 8 moves the judgement into the check, before the head check.

## Files

### Created

| File | Step |
|---|---|
| `src/mcp_coder/workflow_steps/merge_check.py` | 4 |
| `tests/workflow_steps/test_merge_check.py` | 4 |

### Modified

| File | Steps |
|---|---|
| `src/mcp_coder/workflows/coordinator/cycle.py` | 1 |
| `src/mcp_coder/workflow_utils/commit_operations.py` | 2 |
| `tests/cli/commands/test_gh_tool_merge_pr.py` | 3, 4, 5, 8 |
| `src/mcp_coder/workflow_steps/merge.py` | 4, 6, 7, 8 |
| `src/mcp_coder/cli/commands/merge_pr.py` | 4, 5, 8 |
| `src/mcp_coder/workflows/create_pr/post_creation.py` (import of `is_real_green`) | 4 |
| `src/mcp_coder/hub/core/actions/merge.py` | 6, 8 |
| `src/mcp_coder/workflow_steps/merge_finish.py` | 8 |
| `src/mcp_coder/workflows/create_pr/core.py` (phase B docstring) | 9 |
| `tests/workflow_steps/test_merge.py`, `test_merge_reasons.py`, `test_merge_alerts.py`, `test_phase_lines_rebase_merge.py`, `test_merge_finish.py` | 4, 7, 8 |
| `tests/workflows/fix_ci/test_output_lines.py` (and other tests that patch moved names) | 4, 7 |
| `tests/hub/core/actions/test_merge.py`, `test_merge_pr.py` | 6, 8 |
| `docs/architecture/architecture.md`, `docs/configuration/config.md`, `docs/processes-prompts/processes/71-pr-follow-up.md`, `docs/hub/data-inventory/pr.md`, `docs/hub/data-inventory/repo.md` | 7 |
| `docs/configuration/config.md`, `docs/cli-reference.md`, `docs/processes-prompts/processes/08-pr-creation.md`, `10-pr-merge.md`, `71-pr-follow-up.md`, `docs/repository-setup/github.md`, `docs/hub/requirements.md` (R-42), `docs/hub/data-inventory/pr.md`, `docs/hub/data-inventory/repo.md` | 9 |

### Deleted

| File | Step |
|---|---|
| `tests/workflow_steps/test_merge_helpers.py` (its classes move to `test_merge_check.py`) | 4 |
| `tests/workflow_steps/test_merge_repo_url.py` (its outcome cases move to the hub action tests) | 7 |

## Steps

| # | Part | Step |
|---|---|---|
| 1 | 1 | Split `_run_cycle`: `_workflow_label`, `_dispatch_one` |
| 2 | 1 | Split `generate_commit_message_with_llm`: one helper per step |
| 3 | 2 | Test first: `merge-pr` with a `dirty` PR and open threads → `refused: dirty` |
| 4 | 2 | `merge_check.py`: moved helpers, `MergeReason`, `find_single_pr`, `review_block`, `squash_merge` → `MergeAttempt` |
| 5 | 2 | `check_merge`; `merge-pr` uses it |
| 6 | 2 | Hub merge chain on check and attempt; shared comment-field builders |
| 7 | 2 | Bot `run_auto_merge` for a project directory only; 409 and head-check decisions; part 2 docs |
| 8 | 3 | Review rule inside the check; `MergeOutcome.failed`; bot, hub and `merge-pr` mappings |
| 9 | 3 | Part 3 docs |

## Constraints that apply to every step

- `cycle.py` stays below 750 lines (696 today); helpers stay in their modules (tests patch names there; the hub's warn-once filter is bound to the `mcp_coder.workflows.coordinator.cycle` logger).
- Tests change only where a step says so: patch targets that follow moved code, the decided behaviour changes, and new cases.
- `merge-pr` tokens and exit codes are a contract with `/epic_run`; `merge-pr` never rebases or writes labels.
- The hub path never touches a checkout.
- No force option anywhere.
