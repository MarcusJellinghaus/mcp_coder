# Step 3 — `/epic_run` merges through `merge-pr`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only. Preconditions:
> `mcp-coder gh-tool merge-pr` exists (step 2: `src/mcp_coder/cli/commands/merge_pr.py`), and
> `.claude/skills/epic_run/SKILL.md` contains the #1533 line "`status-99:merged` on a sub-issue
> still open after a confirmed merge"; if either does not hold, write one line to
> `pr_info/.blocked.txt` and stop. Edit only the two skill files named below. Keep the prose
> toolkit-neutral: no Python tool names and no `.py` file names in the body
> (`tests/cli/commands/test_init_deployed_neutral.py`, `test_init_deployed_paths.py`). Keep the
> skill's style: short bullets, no new sections beyond "Merging". Run the fast unit pytest set
> (`-n auto`), pylint and mypy; all must pass. One commit.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md` (the `done <entry> merged #<pr> into <base>` row only)

No `.claude/settings.local.json` change — deliberately (the bots' sessions load that file; merging stays out of their hands).

## WHAT / HOW — `SKILL.md` edits

1. **Frontmatter `allowed-tools`:** add `"Bash(mcp-coder gh-tool merge-pr *)"` — the only grant.
2. **Flow, step 3:** "At a bot step or `status-10` → start the watcher" gains: at `status-10` also run `merge-pr` ("Merging").
3. **New section `## Merging`** (after "Per sub-issue"):
   - **When:** `mcp-coder gh-tool merge-pr <N>` on the first `status-10` sighting of an issue in the session; again only after the issue was seen at another label and came back to `status-10`. Not on every `PR created` line (the watcher repeats it on each restart). Never while a `merge-pr` run for that issue is still running. At most 3 runs per issue per session, then a stop.
   - **How:** run it in the background (worst case about 18 min: CI wait, code-scanning wait, mergeable-state poll). Read the result from the line starting with `merged PR #` or `refused: `; the output also holds log lines such as "Merge refused (405)…". Watcher restarts (`TaskStop` of watcher and Monitor) never stop a running `merge-pr` task.
   - **Merged** → confirm with `github_pr_view`, set `status-99:merged` without a `from_status` guard (open or closed issue; PR-health may have relabelled it meanwhile), then "After a merge". A merge is handled once: any later watcher `done` for that entry is ignored.
   - **Refused `dirty` / `ci-failed`** → one line to the user: waiting for the coordinator to move it to a fix bot. The watcher keeps going; when the issue is back at `status-10`, `merge-pr` runs again.
   - **Any other refusal, or exit 2** → a stop: report the token. `alerts`, `threads` and `changes-requested` need a human anyway (PR-health moves trusted ones to `status-91`).
   - Only this repo: the command works on the local repository.
4. **Per sub-issue → new bullet "PR lookup"** (next to "Merged-PR lookup"): GitHub removes the linked branch once a PR is open → `github_search("<N> is:pull-request is:open")`, then `github_pr_view` per candidate, keeping a head branch matching `(^|/)<N>[-_]` (`github_search` rows don't show the head branch). A PR whose title and body don't contain N isn't found — accepted.
5. **Branches, first bullet:** "whenever a linked branch exists" → "whenever a linked branch exists, else the open PR's head branch ("PR lookup")".
6. **Stops that need the user → Merge:** replace "the user merges" with: the user merges only children in other repos and when the installed `mcp-coder` has no `merge-pr` (its output says `invalid choice: 'merge-pr'`; match that text, not the exit code). Say "PR #N for #X is ready to merge". Add: a `merge-pr` stop as in "Merging" (refusal other than `dirty` / `ci-failed`, exit 2, a 4th run).
7. **Status table:** the "branch / PR" column and the `PR created` event use "PR lookup" instead of the linked branch. The `PR created` line: look up the PR for the table; no ready-to-merge message (merging follows "Merging"). The merged-PR lookup's `head:<branch>` search stays as is.
8. **Watching:** add "A watcher restart never stops a running `merge-pr` task."
9. **Writes without asking:** add "the squash-merge by `merge-pr` (Merging)", and merge the two `status-99` rules into one line:
   `status-99:merged` — after a watcher-reported merge while the issue is open (`from_status` guard, `watch_list_mode.md`); after the session's own `merge-pr` merge, open or closed, without a guard.

## `watch_list_mode.md`

`done <entry> merged #<pr> into <base>` row, Action column: append "; ignored when the session's own `merge-pr` already merged that PR (`SKILL.md`, Merging)".

## ALGORITHM

None (prose only).

## DATA

The skill relies on the stdout contract from step 2: `merged PR #<pr> into <base>` / `refused: <token>`.

## Tests

No new tests. `tests/icoder/test_repo_skills.py`, `tests/cli/commands/test_init_deployed_neutral.py` and `test_init_deployed_paths.py` must pass.
