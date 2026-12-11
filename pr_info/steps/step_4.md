# Step 4 — `epic-run-operator` and `/epic_run`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done. Prose-only edits; keep each change to the sentences named here. Run the
prose tests (`tests/cli/commands/test_init_deployed_neutral.py`,
`tests/cli/commands/test_init_deployed_paths.py`, `tests/icoder/test_repo_skills.py`,
`tests/icoder/test_repo_agents.py`, unit marker filter from CLAUDE.md) and ruff / mypy. One commit.

Prose rules for agent and skill bodies: no "python", ".py", "pytest"; a backticked
`tools/hooks/…` needs "in the mcp-coder repository" on the same line. Do not change the
agent's frontmatter.

## WHERE

- `.claude/agents/epic-run-operator.md`
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md` — no change expected (its only merge rule
  already takes `reference_name`); edit only if a bare `#N` key there would collide across repos.

## WHAT — `epic-run-operator.md` ("Operations")

- `merge <N>` or `merge <owner>/<repo>#<N>`:
  - local: unchanged command, log `.scratch/merge_pr_<N>.log`;
  - another repo: exactly
    `mcp-coder gh-tool merge-pr <N> --repo <owner>/<repo> > .scratch/merge_pr_<owner>_<repo>_<N>.log 2>&1`.
  - Report additionally the log path. On exit 2 (or no result line) the last log line
    verbatim, plus any line with `invalid choice: 'merge-pr'` or
    `unrecognized arguments: --repo`.
- `status`: the `github_pr_view` check passes the prompt's `reference_name` for another
  repo's PR.

## WHAT — `SKILL.md`

- **Operator** bullet: `merge <N>`, or `merge <owner/repo>#<N>` for a child in another repo.
- **Merging → Ready-to-merge stop:** drop "a child in another repo (the command works on the
  local repository only)". The text-match rule reads: the operator's report has
  `invalid choice: 'merge-pr'`, `unrecognized arguments: --repo` (installed `mcp-coder` too
  old), or a log line containing `No coordinator section matches --repo` (the repo has no
  coordinator section; the line carries a log-formatter prefix such as `ERROR: `, so match
  the text anywhere in the line) → ready-to-merge stop. Any other exit 2 stays a stop.
- **Merging → When:** a sibling-repo child at `status-10` gets `merge <owner/repo>#<N>`;
  `merge-pr` decides whether its repo has a section.
- **Merging → How:** delete the log path the operator reports (`delete_this_file`), not a
  fixed name. When withdrawn (`TaskStop`), the operator reports no log path: leave the log
  for the end-of-run cleanup. **Watching** (run folder bullet): at the end delete, with
  `delete_this_file`, only the logs of this run's own children that are still there:
  `.scratch/merge_pr_<N>.log` for a local child, `.scratch/merge_pr_<owner>_<repo>_<N>.log`
  for a child in another repo. Leave every other `merge_pr_*` log alone: `.scratch/` is
  shared with other sessions.
- **Withdrawn while running**, **Merged**, **After a merge:** `github_pr_view` /
  the `status` launch with `reference_name` for another repo's child.
- **Stops → Writes outside the flow:** "writes in another repo beyond analysis,
  01→02 / 01→01b / 01b→02, the `merge-pr` merge and `status-99:merged` after it".
- **Writes without asking:** the squash-merge by `merge-pr` covers a sibling repo with a
  coordinator section.
- **Logs:** one rule — a child in another repo is written `owner/repo#N` wherever a key or
  line says `#N` (first `status-10` sighting, run count, `merge-self`, journal and Bash-log
  lines). Bash-log merge line: `mcp-coder gh-tool merge-pr <N> [--repo <owner/repo>]`.
- **Cross-repo:** the "don't mix the two" bullet gains: except `merge-pr`, whose `--repo`
  takes `owner/repo`.
- "Updating the base branch" already says another repo's merge needs no local update — keep.

## HOW / ALGORITHM / DATA

No code. The operator's command strings must match the hook patterns of step 3 exactly.
