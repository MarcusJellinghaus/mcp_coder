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
