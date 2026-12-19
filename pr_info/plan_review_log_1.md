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
