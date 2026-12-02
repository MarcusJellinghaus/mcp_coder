# review-implementation review log 1

## Round 1 — 2026-12-02

**Findings**:

- `.claude/skills/epic_run/SKILL.md:35` — medium — The skill says to "set the retry label once" for a transient failure but never says which label that is. `labels.json` has no retry field, and the retry label for each failure is listed in the process docs (see `docs/processes-prompts/processes/failure-handling.md` step 3, "the retry label is listed in the owner doc"). Point the skill there, adding "in the mcp-coder repository" on the same line, so the manager doesn't have to guess.
- `.claude/skills/epic_run/watch_list_mode.md:24` — low — The `unwatched` row reads as if one entry can be unwatched. In the watcher, this result fires only when every entry has no coordinator section and is not in the issue cache. A single such entry gets the `not watched` note instead (row at line 37).
- `.claude/skills/epic_run/SKILL.md:70` — low — The status table has a "branch / PR" column, but the lookup it names is `github_issue_view(include_comments=False)`, which does not return linked branches. The issue's lookup notes call for `include_linked_branches=True` to fill that column.
- `.claude/skills/epic_run/SKILL.md:62` — low — The issue says the user's "proceed" / "skip" answer on untrusted text is asked again after a restart. The skill only says the answer "holds for the session".

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md:35, say where the retry label comes from: point to the owner doc listed in docs/processes-prompts/processes/failure-handling.md step 3, and add "in the mcp-coder repository" on that same line. labels.json has no retry field, so the manager must not have to guess the label.
- In .claude/skills/epic_run/watch_list_mode.md:24, reword the `unwatched` row: it fires only when every entry has no coordinator section and is not in the issue cache. Make clear that a single entry like that gets the `not watched` note instead (the row at line 37).
- In .claude/skills/epic_run/SKILL.md:70, change the lookup for the status table's "branch / PR" column to pass `include_linked_branches=True` to github_issue_view, so the column has linked-branch data to show.
- In .claude/skills/epic_run/SKILL.md:62, say that the user's "proceed" / "skip" answer on untrusted text holds only for the current session and is asked again after a restart, as the issue requires.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-02

**Findings**:

`.claude/skills/epic_run/SKILL.md:15` — medium — The skill has no start or main-loop flow. Plan step 4's ALGORITHM says the skill should describe one: build the status table, take the first open sub-issue as the active one, run it if it's at a human step or start the watcher if it's at a bot step or `status-10`, and on resume start the watcher with `--watch-only`. The issue's "Skill style" also asks for "the general flow (which sub-issue is next, who does each step, when to watch, when to ask, how to resume)". At the moment the manager has to piece the entry point together from scattered bullets across sections.
`.claude/skills/epic_run/watch_list_mode.md:18` — low — The `your-turn` action says "Run that step" with no exception. `SKILL.md`:34 makes `status-04` / `status-07` and failure labels stops, so the row should point to `SKILL.md` "Per sub-issue" / "Stops that need the user" so it doesn't contradict them.

**Decisions**:

tasks

- Add a short start / main-loop flow section near the top of .claude/skills/epic_run/SKILL.md (around line 15), as plan step 4's ALGORITHM and the issue's "Skill style" ask. It covers: (1) build the status table; (2) take the first open sub-issue as the active one; (3) if that sub-issue is at a human step, run the step; if it is at a bot step or status-10, start the watcher; (4) on resume, start the watcher with --watch-only. Name who does each step, when to watch and when to ask, and point to the existing detail sections rather than repeating them.
- In .claude/skills/epic_run/watch_list_mode.md:18, change the `your-turn` action from a plain "Run that step" to point to the SKILL.md "Per sub-issue" and "Stops that need the user" sections. Then status-04, status-07 and failure labels stay stops and the two files no longer contradict each other.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-02

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
