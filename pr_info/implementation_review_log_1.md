# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

`src/mcp_coder/cli/parsers.py:324` — low — `_positive_int` is a third copy of the same validator. The other two are `jenkins_tools/builds.py:59` (`positive_int`) and `utils/config_readable.py:23` (`_positive_int`). Reuse one shared helper instead of adding another, but check before importing `jenkins_tools` into `parsers.py`, which loads at CLI startup.

**Decisions**:

tasks

- Remove the new `_positive_int` at src/mcp_coder/cli/parsers.py:324 and use one shared helper instead. Move the validator into a lightweight shared module under `mcp_coder.utils`, for example by making the `_positive_int` in `utils/config_readable.py` public or by moving it to a small utils module. Point `parsers.py`, `utils/config_readable.py` and `jenkins_tools/builds.py` at that helper, keeping the existing `positive_int` name importable from `jenkins_tools.builds` if other code uses it. Do not import `jenkins_tools` into `parsers.py`. Check the import-linter and tach contracts and the existing tests for all three call sites.

**Changes**:

rebase-needed

**Escalate reason**: rebase
