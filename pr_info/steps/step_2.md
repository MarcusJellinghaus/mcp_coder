# Step 2 — `--repo owner/repo` for issue analysis and issue update

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly. Use MCP
> tools only. The cross-repo resolution rule lives in `.claude/skills/issue_approve/SKILL.md`,
> section "Cross-Repo Issues". Point to it; don't copy it. `tests/icoder/test_repo_agents.py`
> is the test for the agent change. Run the checks listed in the summary, then make one
> commit.

## WHERE

- `.claude/skills/issue_analyse_supervisor/SKILL.md`
- `.claude/skills/issue_analyse/SKILL.md`
- `.claude/skills/issue_update/SKILL.md`
- `.claude/agents/issue-updater.md`
- `docs/repository-setup/README.md`: the `.claude/agents/issue-updater.md` row.

## WHAT

### `issue_analyse_supervisor/SKILL.md`

- `argument-hint`: `"<issue-number> [--repo owner/repo]"`. Leave `allowed-tools` unchanged.
- Setup step 1: also parse `--repo owner/repo` from `$ARGUMENTS`. If it is given, resolve it
  as in `issue_approve`'s "Cross-Repo Issues" section (read
  `.claude/skills/issue_approve/SKILL.md`). Cross-repo → pass `reference_name` on every
  `github_issue_view` call.
- Setup step 5 (log name): `<key>` is the issue number, or `<owner>_<repo>_<N>` for another
  repo's issue.
- Workflow step 1 (analyst launch) and step 5 (updater launch): include `--repo owner/repo`
  in the launch prompt for a cross-repo issue. Finalize already passes it to the approver.

### `issue_analyse/SKILL.md`

- `argument-hint`: `"<issue-number> [--repo owner/repo]"`. Leave `allowed-tools` unchanged.
- New section `## Cross-repo` after "Resolve Issue Number". It applies when `--repo` is given
  in `$ARGUMENTS` or in the launch prompt:
  - Resolve it as in `issue_approve`'s "Cross-Repo Issues" section.
  - Read the issue with `reference_name`.
  - Read the other repo's code with `list_reference_directory`, `read_reference_file`,
    `search_reference_files`, and `git` with `reference_name`.
  - Probes run only in this workspace, so label cross-repo findings analytical.
  - Base-branch check: `git` `ls_remote` with `reference_name`.

### `issue_update/SKILL.md`

- `argument-hint`: `"<issue-number> [--repo owner/repo]"`.
- `allowed-tools`: add `mcp__mcp-workspace__git` and `mcp__mcp-workspace__get_reference_projects`.
- New short section `**Cross-repo:**`:
  - `--repo` (argument or launch prompt) resolves as in `issue_approve`'s "Cross-Repo
    Issues" section.
  - Pass `reference_name` on `github_issue_view` and `github_issue_edit`.
- Instruction step 4: the body file is `.scratch/issue_body_<key>.md`, where `<key>` is
  `<N>`, or `<owner>_<repo>_<N>` for another repo's issue.

### `.claude/agents/issue-updater.md`

- `tools:` add `mcp__mcp-workspace__get_reference_projects` and `mcp__mcp-workspace__git`.
  Both are allow-listed, so `test_hooked_agent_allow_hook` still sees exactly
  `{github_issue_edit}` as the extra tool. Leave the hook unchanged.
- Scope bullet: the repo and issue number in your launch prompt must match the issue you are
  about to edit. The repo is `--repo owner/repo`; without it, this workspace's repo.
- Mention that a `--repo owner/repo` in the launch prompt applies the skill's cross-repo
  section.

### `docs/repository-setup/README.md`

`issue-updater.md` row, requirements: append a cross-repo requirement, as the
`issue-approver.md` row states it. Cross-repo updates also need `get_reference_projects` and
the target configured as an mcp-workspace reference project with a `url`.

## HOW

- Use `edit_file`.
- The deployed-text rules from the summary apply.
- `issue-analyst.md` is not changed: its preloaded `issue_analyse` carries the rule, and it
  already has the reference tools and `git`.

## ALGORITHM (shared resolution, by reference)

```
if "--repo owner/repo" given:
    follow issue_approve "Cross-Repo Issues": compare with origin url
    match -> workspace path; no match -> reference_name from get_reference_projects
    no reference entry -> stop and report "not a reference project"
use reference_name on every GitHub read/edit of that issue
```

## DATA

`<key>` = `<N>` | `<owner>_<repo>_<N>`. It is used in file names only.

## Precondition

`issue_approve/SKILL.md` has a "Cross-Repo Issues" section. Otherwise write one line to
`pr_info/.blocked.txt` and stop.

## Commit

`feat(skills): --repo for issue analysis and issue update`
