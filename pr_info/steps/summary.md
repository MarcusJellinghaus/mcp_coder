# Issue #1933 — `analyse-issue`: analyse an issue and rewrite its body (run by hand)

Read epic #1912 for the flow, the issue layout and the security rules. This plan
implements step 3 of the epic: a new command `mcp-coder analyse-issue <N>` that
analyses an issue, rewrites its body in the epic's layout and hands it back to
the user (`status-11q`) with open questions. No coordinator pickup (#1934).

## Run in one picture

```
CLI: flags off? -> refuse, exit 1 (before any LLM call)
entry (outside run_workflow; failure -> exit 1, no label, no comment):
    fetch issue (raising read) -> open and at 01/01b/11/11i/11q/11f*? -> set 11i
run_workflow (busy label 11i; WorkflowAbort -> 11f* + fixed-text comment):
    trust check -> base-branch check -> comments (raising read) -> run kind
    -> new trusted answers -> linked issues -> checkout snapshot
    -> LLM: drafter + supervisor (rounds cap, limit repairs) -> checkout snapshot
    -> Python builds the body -> end sequence:
       fetch again -> open and at 11i? (no: exit 0, nothing changed)
       -> body unchanged? (no: "please run again" comment, 11q, exit 0)
       -> trust check -> write -> read again and compare -> summary comment -> 11q
```

## Architectural / design changes

1. **New workflow package `workflows/analyse_issue/`**, built like the other
   converted workflows (script + definition + steps + technical helpers,
   see `docs/architecture/workflows.md`):
   - `body.py` — pure: issue-layout rules (markers, run kind, first-run split,
     building the body, limit checks, base-branch check, `#N` references).
   - `comments.py` — pure: hidden comment markers, recognising the bot's own
     comments, selecting new trusted answers, fixed comment texts.
   - `llm.py` — the two LLM sessions: a **drafter** (persistent, resumed for
     supervisor tasks, limit repairs and the final "remaining points" turn) and a
     **supervisor** (persistent) returning the machine-readable verdict parsed by
     the existing `workflows/review/verdict.parse_verdict`.
   - `steps.py` — steps up to the LLM call (claim, trust, reads, linked issues,
     checkout snapshot, LLM step, body build).
   - `finish.py` — end sequence, comments, final label.
   - `definition.py` — definition, label constants and the abort guard
     `still_busy` (kept here so `steps.py`/`finish.py` can import the
     constants without an import cycle).
   - `core.py` — script plus entry function.
2. **Python, not the LLM, writes the issue.** The LLM returns the draft
   (upper part without "Original idea", lower part without `### Base Branch`)
   between `<<<DRAFT` / `DRAFT>>>` delimiters. Python inserts the original text
   verbatim between the epic's markers, writes `### Base Branch` itself and
   checks the result with `parse_base_branch`.
3. **Python passes the text in.** The prompts receive the trusted body, the
   trusted new comments and trusted linked issues inline; a stranger's title is
   withheld. The new prompts never ask for `github_issue_view`.
4. **Runtime hook `WorkflowDefinition.abort_report_guard`** (optional
   `Callable[[RunContext], bool]`). `_report_abort` calls it first; when it
   returns False the abort is only logged (no label, no comment). The
   analyse-issue guard re-reads the issue and returns False when it is closed or
   no longer at `11i` (True when the read fails). Generic, default `None`, so
   no other workflow changes.
5. **Comment markers instead of state files.** The summary comment carries
   `<!-- analyse-issue:summary last-read=<id|none> -->`; the "please run again"
   comment carries `<!-- analyse-issue:rerun -->`. The next run reads comments
   with `id > last-read`. Only markers in comments by the token user count.
6. **New shim export** `parse_base_branch` in `mcp_coder.mcp_workspace_github`.
7. **New CLI command** `analyse-issue` (registry entry, `context="workflow"`, no
   `--update-issue-labels` / `--post-issue-comments` flags: only the repo config
   switches it on).

## Decisions taken for this plan

| Topic | Decision |
|---|---|
| Sessions | Two: drafter + supervisor (KISS; the issue requires a reviewer/supervisor pair with a verdict, `review` lets the reviewer apply fixes too) |
| Review rounds cap | `MAX_REVIEW_ROUNDS = 3` |
| Limit repairs | `LIMIT_REPAIRS = 2`, then `11f` |
| Linked issues cap | `MAX_LINKED_ISSUES = 5`; the rest are named by number only |
| Verdict | `parse_verdict` reused; `escalate` is treated like the rounds cap |
| Remaining points | The supervisor orders tasks by importance; the drafter turns the first 5 into questions; `len(points) - 5` is reported as "left out" |
| Comment position | `comment id > last-read id` (GitHub comment IDs grow) |
| Checkout check | `get_working_tree_status` + HEAD SHA before/after the LLM; a failed read counts as "could not be checked" |
| Progress lines | `logger.log(OUTPUT, ...)`; `step_texts={}` like `review` |

## Files

### Created

```
src/mcp_coder/workflows/analyse_issue/__init__.py
src/mcp_coder/workflows/analyse_issue/body.py
src/mcp_coder/workflows/analyse_issue/comments.py
src/mcp_coder/workflows/analyse_issue/llm.py
src/mcp_coder/workflows/analyse_issue/definition.py
src/mcp_coder/workflows/analyse_issue/steps.py
src/mcp_coder/workflows/analyse_issue/finish.py
src/mcp_coder/workflows/analyse_issue/core.py
src/mcp_coder/cli/commands/analyse_issue.py
tests/workflows/analyse_issue/__init__.py
tests/workflows/analyse_issue/test_body.py
tests/workflows/analyse_issue/test_comments.py
tests/workflows/analyse_issue/test_llm.py
tests/workflows/analyse_issue/test_steps.py
tests/workflows/analyse_issue/test_finish.py
tests/workflows/analyse_issue/test_definition.py
tests/workflows/analyse_issue/test_core.py
tests/cli/commands/test_analyse_issue.py
docs/processes-prompts/processes/11-automated-issue-analysis.md
```

### Modified

```
src/mcp_coder/mcp_workspace_github.py          (export parse_base_branch)
tests/test_mcp_workspace_github_smoke.py       (export count 61 -> 62)
src/mcp_coder/workflow_utils/runtime.py        (abort_report_guard hook)
tests/workflow_utils/test_runtime.py
src/mcp_coder/prompts/prompts.md               (two new prompt sections)
.importlinter                                  (workflow_scripts contract)
src/mcp_coder/cli/registry.py                  (COMMANDS, HELP_CATEGORIES)
tests/cli/test_registry.py, tests/cli/test_help.py, tests/cli/test_pipeline.py
docs/cli-reference.md                          (table row + section)
docs/architecture/workflows.md                 (hook + workflow list)
docs/processes-prompts/github_Issue_Workflow_Matrix.html
docs/processes-prompts/processes/failure-handling.md
docs/processes-prompts/claude_cheat_sheet.md
```

## Steps

1. `body.py` + `parse_base_branch` export
2. `comments.py`
3. Runtime hook `abort_report_guard`
4. Prompts + `llm.py`
5. `definition.py` + `steps.py`
6. `finish.py`
7. `core.py` + package export + import contract
8. CLI command, registry, CLI reference
9. Process docs (page 11, matrix, failure handling, cheat sheet)
