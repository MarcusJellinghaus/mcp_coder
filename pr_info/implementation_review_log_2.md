# review-implementation review log 2

## Round 1 — 2026-12-07

**Findings**:

docs/hub/data-model.md:291 — low — §4.7 doesn't document the new `JenkinsPart.running` field (`src/mcp_coder/hub/core/sources/jenkins.py:71`), and the mismatch contributor and F3's `auto_merge_pending` (line 275) rely on it. The `newest` row says "else `RowMemory.last_build`", but only the cell contributor falls back to memory; the part has no fallback. Both are drift the issue asks to fix in this PR.
docs/hub/data-model.md:168 — low — The `last_build` row lists "F2 M1 reason line, M3" as readers. The code reads `JenkinsPart.finished_by_step` for those; only `jenkins_cell` reads `last_build`.
src/mcp_coder/hub/core/sources/jenkins.py:439 — low — After a Jenkins outage longer than `KEEP_FINISHED`, `_new_finished` downloads the console log of every build that finished during the outage (up to 50 per job path, in one poll) and registers overlays for them (lines 442–445). The 2 h age filter is only applied afterwards, at line 441. Filter by `build_end >= now - KEEP_FINISHED` before calling `_log_label`.

**Decisions**:

tasks

- docs/hub/data-model.md §4.7 (around line 291): document the `JenkinsPart.running` field (src/mcp_coder/hub/core/sources/jenkins.py:71). Name its readers: the mismatch contributor and F3's `auto_merge_pending` (around line 275). Fix the `newest` row. Only the cell contributor falls back to `RowMemory.last_build`; `JenkinsPart.newest` has no memory fallback.
- docs/hub/data-model.md around line 168: correct the readers listed for `last_build`. The F2 M1 reason line and M3 read `JenkinsPart.finished_by_step`, not `last_build`. Only `jenkins_cell` reads `last_build`.
- src/mcp_coder/hub/core/sources/jenkins.py around lines 439-445: in `_new_finished`, drop builds whose `build_end < now - KEEP_FINISHED` before calling `_log_label` and registering overlays. Builds that finished during a long outage should not have their console logs downloaded. Add a unit test: after an outage longer than `KEEP_FINISHED`, builds older than the cutoff trigger no log download and no overlay.

**Changes**:

rebase-needed

**Escalate reason**: rebase
