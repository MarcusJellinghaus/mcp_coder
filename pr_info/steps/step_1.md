# Step 1: introduce the hub and `/epic_run` in the key docs

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement step 1. It is a
> documentation-only change to five files. Keep edits small, explain each topic once and link to
> it elsewhere, and describe the current situation only (no history).

## WHERE

1. `docs/hub/README.md`
2. `docs/processes-prompts/development-process.md`
3. `docs/processes-prompts/claude_cheat_sheet.md`
4. `README.md`
5. `docs/README.md`

## WHAT / HOW

No functions, imports or new files.

### Facts the text must keep right

- The toolbar switches **Launch interactive** and **Launch bot** are off by default and have to be
  switched on. The per-repo toggles (Settings → Repos…) are on by default. Wherever a page tells
  the reader to use a switch, it says so.
- The hub opens sessions only for issues assigned to you.
- Launch bot starts Jenkins jobs, so it needs Jenkins.
- The automated steps are started by the scheduled `mcp-coder coordinator --all` job or by the
  hub's Launch bot.
- `/epic_run` does the issue analysis, follow-up and watching, and stops for your plan review and
  code review (except small, clear-cut fixes). It starts no bot steps. Its sub-issues stay
  unassigned, so the hub opens no sessions for them.
- When to use which: hub → you work on single issues assigned to you; `/epic_run` → one session
  works through an epic or a list of issues.

### 1. `docs/hub/README.md`

User overview first:

- What the hub is: a window showing the active work of all configured repos (status, PR, Jenkins,
  session, next action) with actions in each row's context menu.
- When to use it.
- What it needs: `pip install "mcp-coder[hub]"`, `mcp-coder hub`, the
  `[coordinator.repos.<name>]` sections, `[vscodeclaude]` for sessions, `[jenkins]` for bot runs.
- Launch interactive and Launch bot.
- Bot work runs in one of three ways: hub only, scheduled job only, or both. Both works only when
  the hub and the Jenkins agent share the same `~/.mcp_coder`; link to
  `../repository-setup/jenkins.md#dispatch-lock`.
- Links to details: `../coordinator-vscodeclaude.md`, `../cli-reference.md#hub`,
  `../configuration/config.md`, `../processes-prompts/development-process.md`.

Check claims about hub behaviour against the existing user docs, `requirements.md` or the code.

Then the existing file table under `## Design documents`. Remove the `Status:` line and the
sentence about `vscodeclaude launch` / `status`.

### 2. `development-process.md`

Replace the dense `/epic_run` paragraph with a short `## Hub and /epic_run` section (write
`/epic_run` in backticks):

- Where both fit between creating an issue and merging it, and when to use which.
- Who starts the automated steps (said once on this page); link to `../hub/README.md`.
- `/epic_run`: the facts above, plus what the old paragraph says about usage: `<epic>` and
  `--issues <N,N,...>`, order, native blockers, merging (`gh-tool merge-pr`, `[epic_run] merge`,
  asks by default) and its other stops (merges, refused merges, failures). Link to the cheat sheet.

Put the section below the "Full state machine" line and directly above `## Processes`: that line
belongs to the diagram and review explanation, and no existing text is split. Leave the diagram, the process table and the heading anchors as they
are. Keep the existing "Interactive LLM sessions" paragraph.

### 3. `claude_cheat_sheet.md`

- In the four "bot" lines: `mcp-coder coordinator`, `create-plan`, `create-pr`.
- One or two sentences near the happy path: the hub (link `../hub/README.md`) opens the
  interactive sessions, and its Launch bot (toolbar switch, off by default) can start the same bot
  steps.

### 4. `README.md`

Edit existing text; no new section.

- "What it does" / "Why a structured process": the hub shows all active work, opens sessions and
  can start bot runs; `/epic_run` works through an epic or a list of issues in one session. Link to
  `docs/hub/README.md` and `docs/processes-prompts/development-process.md#hub-and-epic_run`.
- Wherever only the coordinator is named as starting the bot steps (bullet list, diagram caption,
  "Work with it"), name Launch bot too.
- Setup item 5: the hub needs the `[coordinator.repos.<name>]` sections too.
- Install: `pip install "mcp-coder[python,hub]"`; other stacks `pip install "mcp-coder[hub]"`.
- Keep the heading `## Why a structured process`.
- Do not describe the three ways to run bot work or the dispatch lock here.

### 5. `docs/README.md`

Under "Usage & Workflows", add links to `hub/README.md` and `coordinator-vscodeclaude.md`. The
process doc is already linked; mention the hub and `/epic_run` in its description.

## ALGORITHM / DATA

None.

## TESTS

- Test files to write or change: none (documentation only).
- Slow or integration tests: none.

## Done when

- The five files contain the changes above.
- A search of all Markdown files outside `pr_info/` for `mcp-coder coordinate\b` finds nothing.
- Every relative link and anchor in the five files points to an existing file and heading.
