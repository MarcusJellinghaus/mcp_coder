# review-implementation review log 1

## Round 1 — 2026-12-09

**Findings**:

tests/workflows/vscodeclaude/test_folder_git_state.py:1 — medium — Every git call in this file is mocked, so no test runs the real `git_status(["--porcelain=v2","--branch","--show-stash"])` and `git_branch(["-r","--contains","HEAD"])` through the mcp-workspace allowlist or checks real porcelain-v2 output. If either is rejected or the output format differs, every session folder becomes "Error". Add a `git_integration` test on a real repo (with a local bare remote) covering: ahead of upstream, never pushed, gone upstream, stash, clean.
src/mcp_coder/hub/core/assess/next_action.py:51 — low — `_hold_text` lists every known blocker ref with no limit (the old `awaiting_blocker` text stopped at 3 and added `+K`). It also drops the count-only "+K more" `BlockerHold` when some refs are known, so the text can under-report the number of open blockers.
src/mcp_coder/hub/core/actions/assign.py:107 — low — If `refresh_issue_in_cache` raises after `edit_issue` has already assigned the issue, `run` returns `ok=False` "assign error". The footer then says the assign failed even though GitHub applied it.
src/mcp_coder/hub/core/actions/sessions.py:63 — low — `_LOSS_TEXT` repeats the dirty-reason keys of `DIRTY_REASON_TEXT` (`status.py`). It could be built from that map instead. Also, `DirtyReason` is defined but the new `dirty_reason` fields (`types.py:130`, `interactive_session.py:72`, `assessment.py:354`) are typed `str | None`, so the Literal is never checked.

**Decisions**:

tasks

- Add a `git_integration`-marked test for the folder git state code (tests/workflows/vscodeclaude/test_folder_git_state.py or a sibling integration test file). It must run the real `git_status(["--porcelain=v2","--branch","--show-stash"])` and `git_branch(["-r","--contains","HEAD"])` calls against a real temp repo cloned from a local bare remote, with no mocks. Cover these cases: clean, ahead of upstream, never pushed, upstream gone, and stash present. Assert the expected dirty reason for each and that none of them resolves to "Error".
- In src/mcp_coder/hub/core/assess/next_action.py `_hold_text` (around line 51), limit the listed blocker refs to 3 and append `+K` for the rest, as the old `awaiting_blocker` text did. Also keep the count-only "+K more" `BlockerHold` when some refs are known, so the text always shows the full number of open blockers. Add unit tests for: more than 3 known refs, and known refs plus a count-only remainder.
- In src/mcp_coder/hub/core/actions/assign.py `run` (around line 107), handle an exception from `refresh_issue_in_cache` after `edit_issue` has succeeded on its own. Return ok=True with a message saying the assign succeeded but the cache refresh failed; do not return ok=False "assign error". Add a unit test for this path.
- Change the new `dirty_reason` fields (types.py:130, interactive_session.py:72, assessment.py:354) from `str | None` to `DirtyReason | None` so mypy checks the Literal. In src/mcp_coder/hub/core/actions/sessions.py:63, make `_LOSS_TEXT` share its keys with `DIRTY_REASON_TEXT` in status.py. Either type it as `dict[DirtyReason, str]`, or keep it separate and add a unit test that asserts both maps have the same key set.

**Changes**:

applied
applied
applied
applied
applied
