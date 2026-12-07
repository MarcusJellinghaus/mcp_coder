# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

src/mcp_coder/hub/core/assess/pr_cell.py:63 — medium — `merge_ready` can be True when the data is incomplete or not yet computed. (1) `mergeable_state == "unknown"` makes `merge_conflict` False, so it passes as "no conflict" even though GitHub has not computed the merge state. (2) A non-empty `health.lookup_error` is ignored. For example, `"feedback"` in `lookup_error` means a review section was unavailable, so `trusted_feedback` came from partial data. F9 shows its Merge button from this flag. Fix: require `not health.lookup_error` and `mergeable_state != "unknown"`, and add tests for both.
src/mcp_coder/hub/core/labels.py:66 — low — The issue requires that a config which skipped validation never makes the catalogue raise, but it can. A non-string `attention` value (e.g. a list) raises `TypeError` at `value in _ATTENTION_LEVELS`. An entry that has `attention` but no `internal_id` raises `KeyError` in `get_label_attention` (line 97). Fix: check `isinstance(value, str)` and look up the level by entry, with no `internal_id` needed.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/assess/pr_cell.py near line 63, make `merge_ready` False when `health.lookup_error` is non-empty or when `mergeable_state == "unknown"`. Add unit tests for both cases: a lookup_error such as "feedback" with otherwise-ready data gives merge_ready False, and mergeable_state "unknown" with otherwise-ready data gives merge_ready False.
- In src/mcp_coder/hub/core/labels.py around lines 66 and 97, make the attention catalogue never raise on config that skipped validation. Treat any `attention` value that is not a string as no or invalid attention, checking `isinstance(value, str)` before the `_ATTENTION_LEVELS` membership test. In `get_label_attention`, take the level from the matched entry so that an entry with `attention` but no `internal_id` does not raise KeyError. Add tests for a list-valued `attention` and for an entry that has no `internal_id`.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

`src/mcp_coder/hub/core/labels.py:25` — low — The three attention levels are defined in three places: `_ATTENTION_LEVELS` here, `ATTENTION_LEVELS` in `config/label_config.py:18`, and the `LEVELS` keys in `hub/core/assess/attention.py:19`. Since the round-1 fix, the catalogue no longer calls `get_label_attention` (`config/label_config.py:186`), so only tests use that accessor now. The catalogue should import `ATTENTION_LEVELS` from `label_config`, which this module already imports from.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/labels.py around line 25, delete the local `_ATTENTION_LEVELS` definition. Import `ATTENTION_LEVELS` from `mcp_coder.config.label_config` (this module already imports from there) and use it for the attention membership check, so the catalogue validates against the same set as the config. Keep the existing non-string and missing-`internal_id` tolerance, and run the existing label and attention tests to confirm behaviour is unchanged.

**Changes**:

applied
applied

## Round 3 — 2026-12-07

**Findings**:

src/mcp_coder/hub/core/sources/pr_health.py:216 — medium — `pr_cache.save()` / `branch_cache.save()` sit in `finally` with no exception handling. If a save fails with anything other than a rate limit (for example a `prs.json` lock or IO error), the exception escapes `poll`, the whole run is discarded and every PR fact is marked errored. This breaks the acceptance criterion "an exception other than a rate limit in one issue or repo does not fail the source's run". It is also worse while a rate limit is already propagating: the save error replaces the `GitHubRateLimitError`, so the engine never pauses. Fix: wrap each save in `try`/`except Exception`, call `raise_if_rate_limited` and log a warning, so the original exception keeps propagating.
docs/hub/data-model.md:274 — low — The §4.6 table lists `ci_state` as a hub-derived field of `PR_CELL`, but `PrCell` (src/mcp_coder/hub/core/assess/pr_cell.py:31) has no such field. CI state reaches the cell only as flags. Fix: drop the row or describe it as the "CI failing" / "CI running" flags.

**Decisions**:

dismiss

**Changes**:

dismiss
