# review-implementation review log 1

## Round 1 — 2026-12-10

**Findings**:

`src/mcp_coder/hub/core/render.py:84` — medium — `make_finisher` hands every registered action to `inline_action()` (`actions/base.py:70`). That function goes through `applicable_actions`, so it calls `applies` on all ~12 row-scope actions for every row on every full publish, then throws away every non-`inline` result (only `MERGE` is inline). This adds row-count × action-count work to the `hub-publish` worker, which holds the GIL (coupling item 9). It also passes the provisional, row-less snapshot to the `applies` of every non-inline action, while the issue only checked that this is safe for `MERGE`. Fix: keep only `inline` and `scope == "row"` actions before calling `applies` (precompute the tuple in `make_finisher`).

`tests/hub/ui/test_scale.py:59` — low — `BUILD_BOUND_SECONDS` was raised from 1.0 to 2.0 to absorb a `build_snapshot` regression measured at 1.32–1.45 s, about +0.3–0.4 s at 10k rows. The issue's budget was about +0.11 s, and the extra cost was not traced first; the redundant `applies` calls above are one likely contributor. Re-measure after that fix, then tighten the bound or record the reason for the remaining cost.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/render.py make_finisher (~line 84): precompute once a tuple of the registered actions that are both `inline` and `scope == "row"`, and pass only that tuple to inline_action() so `applies` is never called on non-inline actions per row. Non-inline actions must also never see the provisional, row-less snapshot. Add or adjust a unit test asserting that `applies` of a non-inline row action is not called during finishing.
- After the render.py fix, re-run tests/hub/ui/test_scale.py and record the build_snapshot timing at 10k rows. In tests/hub/ui/test_scale.py (~line 59), tighten BUILD_BOUND_SECONDS to fit the new measurement with reasonable headroom. If the cost still exceeds the issue's ~+0.11 s budget, add a comment next to the constant naming what accounts for the remaining cost.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

`src/mcp_coder/hub/ui/stall.py:142` — medium — The stall logger measures lateness from the last heartbeat, not from when the next beat was due (`last + BEAT_MS`). The 100 ms beat period therefore counts as stall time. In the 200 ms DEBUG mode a UI block of about 100 ms is flagged, and a block of about 400 ms reaches the 500 ms WARNING threshold. The duration logged at line 148 (`last - self._start`) is also up to 100 ms too long. Fix: subtract `BEAT_MS / 1000` in both the detection check and the duration, and update the expectations in `tests/hub/ui/test_stall.py` (e.g. "700 ms", "300 ms").

**Decisions**:

tasks

- In src/mcp_coder/hub/ui/stall.py (~lines 142-148), measure stall time from when the next beat was due (last heartbeat + BEAT_MS / 1000), not from the last heartbeat. Apply this both in the DEBUG/WARNING threshold check and in the logged duration, so the 100 ms beat period no longer counts as stall time. Update tests/hub/ui/test_stall.py to match: shift the logged-duration expectations (e.g. to "700 ms" and "300 ms"). Add a case where a UI block shorter than the DEBUG threshold plus the beat period is not flagged.

**Changes**:

applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
