# review-implementation review log 1

## Round 1 — 2027-01-01

**Findings**:

interactive_session.py:246 — low — On Linux or with broken pywin32, a folder already queued in `.to_be_deleted` is now never retried, but the hub still shows `deleting` (line 220) and `(to be deleted)` in the Session tooltip, announcing a delete that won't happen.
tests/workflows/vscodeclaude/_code_status_samples.py:3 — low — The `code --status` fixtures are hand-written, not recorded as the issue requires, so the process-list header that decides "not listed" is unverified on a real Mac; if it differs, closed windows read "can't tell" and are never cleaned up while tests still pass.

**Decisions**:

escalate

**Changes**:

escalate

**Escalate reason**: Someone with a Mac must record real `code --status` output (window open and window closed) to replace the hand-written fixtures the issue requires to be recorded, otherwise closed windows may never be cleaned up while tests pass; also still to fix (interactive_session.py:246): on Linux or with broken pywin32, queued folders are never retried but still show `deleting` / `(to be deleted)`.
