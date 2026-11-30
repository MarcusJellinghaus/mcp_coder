# review-implementation review log 1

## Round 1 — 2026-11-30

**Findings**:

`tests/tools/test_jenkins_watch_labels.py:622` — medium — The new test file has 622 lines. The plan (`pr_info/steps/summary.md`, "each test file below 600") and the issue's Downstream section (claude-mode-gate's 600-line convention also covers test files) both require it to stay below 600. Move part of it into another test file, for example the GitHub-read and setup tests.
`tools/jenkins_watch.py:349` — low — When the GitHub check has failed (`not github_ok`), `due` makes a retry read even while a build runs. If that read succeeds, `check_labels` can end the watch with `your-turn` or `done` before the running build finishes. A later failure of that build would then never be reported as `problem`, although the issue says `problem` wins. Limit the retry to polls where no build runs, as the normal 5-minute read already is.

**Decisions**:

tasks

- Split tests/tools/test_jenkins_watch_labels.py (622 lines) so that every test file stays below 600 lines, as the plan and the issue's Downstream section require: move a coherent group, such as the GitHub-read and setup tests, into a new test file under tests/tools/ and keep the shared fixtures or helpers importable from both files.
- In tools/jenkins_watch.py around line 349, make the retry read that follows a failed GitHub check (`not github_ok`) run only on polls where no build is running, the same condition the normal 5-minute read uses. This stops check_labels from ending the watch with `your-turn` or `done` while a build is still running, so a later build failure is still reported as `problem`. Add a test where a running build plus a failed GitHub check does not trigger the retry read and does not end the watch.

**Changes**:

applied
applied
applied

## Round 2 — 2026-11-30

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
