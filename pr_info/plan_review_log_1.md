# review-plan review log 1

## Round 1 — 2026-12-19

**Findings**:

pr_info/steps/step_6.md:85 — medium — No test covers `execute_define_labels` passing `issue_conversation=get_repo_flag(project_dir, "issue_conversation")` to `write_github_actions`. The Tests section only covers `write_github_actions` and the generator, so the wiring from the flag to the generated file is untested. Also, the existing `--all` test in `tests/cli/commands/test_define_labels.py` (lines 554–607) would call the real `get_repo_flag`, which reads the git remote and the user's `config.toml`. Add the test in a new file such as `tests/cli/commands/test_define_labels_flag.py` (not `test_define_labels.py`, because of the size gate), and patch `get_repo_flag` there.
pr_info/steps/step_3.md:66 — low — The test hint says to build the registry with `make_registry` and a `RepoRef` carrying `issue_conversation=True`, but `make_registry(*names)` in `tests/hub/builders.py:155` only takes names. Use `RepoRegistry(refs=(replace(make_repo_ref("a"), issue_conversation=True),))` instead, or extend `make_repo_ref`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (Tests section, around line 85), add a test that checks execute_define_labels passes issue_conversation=get_repo_flag(project_dir, "issue_conversation") to write_github_actions. Put the test in a new file, tests/cli/commands/test_define_labels_flag.py, not test_define_labels.py, because of the file-size gate. Patch get_repo_flag in that test and assert the value reaches write_github_actions for both True and False. Also say that the existing --all test in tests/cli/commands/test_define_labels.py (lines 554–607) must patch get_repo_flag so it does not read the git remote or the user's config.toml.
- In pr_info/steps/step_3.md (around line 66), fix the test hint. make_registry(*names) only takes names, so tell the implementer to build the registry with RepoRegistry(refs=(replace(make_repo_ref("a"), issue_conversation=True),)) instead.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-19

**Findings**:

`pr_info/steps/step_6.md:113` — low — The plan says to add `analyse-command.yml` to the hardening tests "via `_generated_workflows()`". But `test_top_level_permissions_empty` and `test_uses_sha_pinned` (`tests/cli/commands/test_define_labels_actions.py:353,359`) take hard-coded `["label-new-issues.yml", "approve-command.yml"]` lists, not the helper's keys. Changing only the helper adds no coverage, so the step should say to update both parametrize lists too.

`pr_info/steps/step_4.md:57` — low — The changed `ignore_reasons` behaviour also reaches `workflows/vscodeclaude/issues.py:174`, `workflows/vscodeclaude/session_restart.py:414` and `workflows/pr_health/checks.py:136`. The step's list of caller tests to run (`tests/hub/core/assess/`, `tests/jenkins_tools/`, `tests/workflows/coordinator/`) leaves out `tests/workflows/vscodeclaude/` and `tests/workflows/pr_health/`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 113), add an instruction to put "analyse-command.yml" in the hard-coded parametrize lists of test_top_level_permissions_empty and test_uses_sha_pinned in tests/cli/commands/test_define_labels_actions.py (around lines 353 and 359). Updating only _generated_workflows() is not enough.

**Changes**:

applied
applied

## Round 3 — 2026-12-19

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
