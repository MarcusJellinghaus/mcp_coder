# Step 1 — "What a step may do" in the knowledge base; skills and docs point to it

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> Add the section "What a step may do" to `.claude/knowledge_base/planning_principles.md` with the
> text given in this step, clarify "One step = one commit", then add the pointer lines to the four
> skills and the sentences to the four docs. Keep the wording neutral: no Python tool or file names
> in any `.claude/` file. Run the project's configured checks and the TESTS below, and fix what they
> report.

## WHERE

- `.claude/knowledge_base/planning_principles.md`
- `.claude/skills/plan_review/SKILL.md`
- `.claude/skills/plan_review_supervisor/SKILL.md`
- `.claude/skills/plan_update/SKILL.md`
- `.claude/skills/implementation_new_tasks/SKILL.md`
- `docs/processes-prompts/processes/02-plan-creation.md`
- `docs/processes-prompts/processes/04-plan-review.md`
- `docs/processes-prompts/processes/14-automated-plan-review.md`
- `docs/repository-setup/claude-code.md`

## WHAT

Markdown only; no functions.

### 1. `planning_principles.md`

In "Step Design", change the "One step = one commit" bullet to:

```
- **One step = one commit.** Each step should produce exactly one commit, which the workflow makes after the step: write tests, implement, verify checks pass. If a step needs multiple fix-and-commit cycles, split it into smaller steps.
```

Add this section after "Step Design" (before "Testing"):

```markdown
## What a step may do

A step is run by the automated `implement` workflow. It asks only for what that run can do.

### A step must not ask for

- **Commits, pushes, branches, PRs, or waiting for / reading CI results.** The workflow commits and pushes after each step. `implement` itself waits for CI after the last task and tries to fix failures; `create-pr` waits again. So a step simply drops such a check.
- **Dependency changes** (adding, removing or upgrading a dependency) **and lockfile edits.** Other edits to the dependency manifest (tool config, test markers, metadata) are allowed unless they take effect only after a reinstall.
- **Shell commands:** no installs, ad-hoc scripts, or git through a shell.
- **GitHub writes** (comments, labels, PR edits). Headless runs allow only GitHub read tools.
- **Edits to protected files** (`.mcp*.json`, `.claude/settings*.json`, `.mcp-file-access`). They are read-only for the MCP file tools.
- **Work that needs a person** (manual tests, approvals, decisions).
- **Build or install state.** No exit criteria or tests that depend on anything that exists only after a build or install: installed package metadata such as entry points, console scripts, wheel/sdist contents, lockfile resolution. This includes "reinstall and verify" instructions. A step's exit criteria depend only on source and the project's checks and tests.

### A step may

- Read the code, the issue and the plan.
- Create, edit, move and delete repo files with the MCP file and refactoring tools, tests first.
- Run the project's configured checks, the formatter and the step's TESTS, and fix what they report.
- Tick its own tasks in `TASK_TRACKER.md`.
- Write `pr_info/.commit_message.txt`, and `pr_info/.blocked.txt` when a precondition fails.

### Where the other work goes

- **Dependency changes:** the planner edits the dependency manifest in the plan commit only when the issue asks for that dependency and no tracked lockfile must change. Otherwise it lists the change as an open item for the owner, and plan review reports it as a `high` finding that needs a human.
- **Work that needs a person:** listed in `summary.md` under "Open items for the owner", unless the issue already has it. Plan review shows these items to the user.
```

### 2. `plan_review/SKILL.md` — "Focus on" list

Add after the "Step granularity" bullet:

```
- **What a step may do** — every step asks only for what the `implement` run can do (see "What a step may do" in `.claude/knowledge_base/planning_principles.md`). Flag a step that does not as blocking the run.
```

Replace the "Requirement changes" bullet with:

```
- **Requirement changes** — flag dependency changes (the dependency manifest or lockfile); they are handled during planning as "Where the other work goes" in `.claude/knowledge_base/planning_principles.md` says, never in a step
```

### 3. `plan_review_supervisor/SKILL.md`

In "Workflow" step 2 ("Triage the findings"), add a third sub-bullet:

```
   - **Steps the `implement` run cannot do** (see "What a step may do" in `.claude/knowledge_base/planning_principles.md`): flag as blocking the run and have `plan-engineer` drop or rewrite the task with its preloaded `plan_update`; work that needs a person goes to "Open items for the owner" in `summary.md`
```

Replace the "Requirement changes during planning" paragraph with:

```
**Requirement changes during planning:** Dependency changes follow "Where the other work goes" in `.claude/knowledge_base/planning_principles.md`; never leave them to a step. Present them and other requirement-level changes (e.g. checker configuration) to the user during the review and, once agreed, have `plan-engineer` apply them immediately (name the files in the launch prompt). When a tracked lockfile would have to change, ask the user to make that change. This allows starting the implementation with the updated development environment.
```

### 4. `plan_update/SKILL.md` — "Guidelines" list

Add:

```
- Steps ask only for what the `implement` run can do — see "What a step may do" in `.claude/knowledge_base/planning_principles.md`
```

### 5. `implementation_new_tasks/SKILL.md` — "Requirements for the new implementation steps"

Add the same bullet as in 4 after the "Keep code changes minimal" bullet.

### 6. Docs (one linked sentence each)

Link target from `docs/processes-prompts/processes/`: `../../../.claude/knowledge_base/planning_principles.md#what-a-step-may-do`.

- `02-plan-creation.md`, after the list of the three prompts:
  `Steps ask only for what the `implement` run can do ([What a step may do](<link>)).`
- `04-plan-review.md`, after "Iterate review, discussion and update …":
  `The review flags any step that asks for more than the `implement` run can do ([What a step may do](<link>)).`
- `14-automated-plan-review.md`, after the numbered list in "How a review runs":
  `A step that asks for more than the `implement` run can do is a `high` finding ([What a step may do](<link>)).`
- `docs/repository-setup/claude-code.md`, the `planning_principles.md` line becomes:
  `- `.claude/knowledge_base/planning_principles.md` — Used by plan creation, plan review and the other step-writing skills`

## HOW

No code integration. The section heading "What a step may do" is the anchor that the prompts (step 2), skills and docs refer to; keep it exactly.

## ALGORITHM

None.

## DATA

None.

## TESTS

- No new or changed test files.
- Existing test that covers this step: `tests/cli/commands/test_init_deployed_neutral.py` (deployed `.claude/` prose stays free of Python terms).
- Slow or integration tests: none.
