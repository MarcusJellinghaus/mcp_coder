# review-plan review log 1

## Round 1 — 2026-12-22

**Findings**:

`pr_info/steps/step_3.md:31` — high — Deleting only `TestMcpCoderOnlyExclusions` leaves the step red: `TestUpdateSkills::test_excluded_file_not_in_source` (`tests/cli/commands/test_init_deploy_skills.py:484-497`) asserts that `skills/epic_run/SKILL.md` is `not in source` and stays unchanged. That fails once the filter is gone, and the step does not mention it.
`pr_info/steps/step_3.md:53` — high — The TESTS item does not match the step. It says "No replacement test", so nothing test-first proves the issue's "Done when" (deploy, then a later `--update` refreshes both files). Turn `test_excluded_file_not_in_source` into a failing-first test that `--update` overwrites `skills/epic_run/SKILL.md`, and add an assertion that `_deploy_skills` deploys `agents/epic-run-operator.md` and `skills/epic_run/`.
`pr_info/steps/step_3.md:31` — medium — Deleting the whole class also drops `test_source_files_keeps_python_without_skip` and the sorted-order check of `_source_files`. Neither depends on `MCP_CODER_ONLY`. Keep them, minus the excluded-file expectations, instead of deleting them with the class.
`pr_info/steps/step_1.md:19` — medium — `vulture_whitelist.py:862` lists each `configure_*` registry target by name (e.g. `_.configure_merge_pr`). `configure_epic_run_hook` is reached only through the registry string, so vulture will flag it. Add `vulture_whitelist.py` to WHERE with the new name.
`pr_info/steps/step_5.md:34` — medium — The sibling-repo allow list omits `mcp__mcp-workspace__read_file`'s partner `mcp__mcp-workspace__read_reference_file`. Decision 5 makes the skill read `watch-contract.md`, `failure-handling.md` and `labels.json` through it. The skill's `allowed-tools` does not grant it, and this repo allows it in `.claude/settings.local.json`, so without it every docs read in a sibling prompts.

**Decisions**:

tasks

- In pr_info/steps/step_3.md, add tests/cli/commands/test_init_deploy_skills.py `TestUpdateSkills::test_excluded_file_not_in_source` (lines ~484-497) to the step's WHERE/HOW. Removing the MCP_CODER_ONLY filter makes its assertions that skills/epic_run/SKILL.md is not in source and stays unchanged fail, so the step must rewrite this test.
- In pr_info/steps/step_3.md, replace the 'No replacement test' TESTS item with failing-first tests. (1) Turn test_excluded_file_not_in_source into a test that `--update` overwrites skills/epic_run/SKILL.md. (2) Add a test that _deploy_skills deploys agents/epic-run-operator.md and skills/epic_run/. Together they cover the issue's 'Done when': deploy first, then a later --update refreshes both files.
- In pr_info/steps/step_3.md, do not delete all of TestMcpCoderOnlyExclusions. Keep test_source_files_keeps_python_without_skip and the sorted-order check of _source_files, remove only their excluded-file expectations, and move them into a suitable class if needed.
- In pr_info/steps/step_1.md, add vulture_whitelist.py to WHERE. List `_.configure_epic_run_hook` next to the other configure_* registry entries (around line 862), because the function is reached only through the registry string.
- In pr_info/steps/step_5.md (around line 34), add mcp__mcp-workspace__read_reference_file to the sibling-repo allow list. Without it, every skill read of watch-contract.md, failure-handling.md and labels.json in a sibling repo prompts for permission.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-22

**Findings**:

`pr_info/steps/step_1.md:19` — low — The issue lists `docs/cli-details.md` under "Docs for the new command", but the plan edits that file only for the `init` sentence (step 3). Either add a short `gh-tool epic-run-hook` entry there or say in the plan that the `docs/cli-reference.md` section alone is enough. Today `cli-details.md` covers only `init`, `verify` and the two `check` commands.
`pr_info/steps/step_3.md:33` — low — The renamed `TestSourceFiles` keeps `_make_source` unchanged, so its docstring ("mcp-coder-only files next to generic ones") goes stale once the exclusion is gone. Update it along with the class docstring.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add docs/cli-details.md to WHERE with a short `gh-tool epic-run-hook` entry. The issue lists this file under 'Docs for the new command', and the step currently documents the command only in docs/cli-reference.md.

**Changes**:

applied
applied

## Round 3 — 2026-12-22

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
