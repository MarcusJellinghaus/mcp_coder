# Step 6 — Handled watermark in `hub.json`, read by `pr_health`, pruned after a full publish

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- `src/mcp_coder/hub/core/sources/open_prs.py` — storage helpers
- `src/mcp_coder/hub/core/sources/pr_health_rules.py` — `watermark_changed`,
  plus `_since` moved here as `unchanged_since`
- `src/mcp_coder/hub/core/sources/pr_health.py` — read and pass the watermark
- `src/mcp_coder/hub/core/settings.py` — default
- `src/mcp_coder/hub/core/engine_publish.py` — prune after a full publish
- Tests (new): `tests/hub/core/sources/test_open_prs_comments_handled.py`,
  `tests/hub/core/sources/test_pr_health_comments_handled.py`,
  `tests/hub/core/test_publish_comments_handled.py`
  (`test_pr_health_open_prs.py` is at the file-size limit: add nothing there)

## WHAT

```python
# open_prs.py
COMMENTS_HANDLED_KEY = "prs.comments_handled"

def clean_comments_handled(raw: object) -> dict[str, str]:
    """Return the str→str entries whose key parses as owner/repo#N (parse_stored); non-dict → {}."""

def comments_handled_at(settings: Settings, key: IssueKey) -> str | None:
    """Return the stored watermark of PR ``key`` (casefolded lookup); None = none."""

def mark_comments_handled(old: object, key: IssueKey, now: datetime) -> dict[str, str]:
    """Return the cleaned map with ``key`` set to ``now`` as UTC ISO, seconds precision."""

def prune_comments_handled(
    stored: Mapping[str, str], open_prs: Mapping[str, frozenset[int]]
) -> dict[str, str]:
    """Drop an entry only when its repo's open-PR list was fetched and lacks the number."""

# pr_health_rules.py
def watermark_changed(health: PrHealth | None, handled_at: str | None) -> bool:
    """True when ``health`` was computed with another handled watermark.

    False when ``health`` is None (the first assessment failed): the entry
    waits for its normal ``RECHECK`` instead of re-running every poll.
    """

def unchanged_since(old, old_since, new, now) -> datetime | None:  # moved from pr_health._since
```

## HOW

- **File size first:** `pr_health.py` is at 749 lines (limit 750). Move
  `_since` to `pr_health_rules.py` as `unchanged_since` (move/rename tools),
  then make the changes below; `pr_health.py` must end ≤ 750 lines.
- Stored key = `f"{key[0]}#{key[1]}".casefold()`; value =
  `now.astimezone(UTC).isoformat(timespec="seconds")` (e.g.
  `2026-12-18T10:00:00+00:00`, the form of GitHub's `created_at`).
- `open_prs.py` imports `parse_stored` from `..favourite_entries` (no runtime
  hub imports) and `Settings` for typing.
- `PrHealthSource._pr_health`:
  - `handled = comments_handled_at(run.ctx.settings, key)`;
  - serve from memory only when the existing conditions hold **and**
    `not watermark_changed(entry.row.health, handled)`;
  - `assess_open_pr(..., handled_at=handled, ...)`.
- `settings.DEFAULTS["prs"]` gains `"comments_handled": {}`.
- `EnginePublish`: new `_prune_comments_handled(snapshot)`, called in the
  `full` branch next to `_prune_local_favourites`, in its own `try` / `except`
  with `logger.exception`. Same write pattern: write only when changed,
  `notify=False`, remove only the dropped keys from the current value.
- Update the `pr_health.py` module docstring (one sentence: PR rows get the
  handled watermark of `prs.comments_handled`; a changed watermark makes the
  PR due).

## ALGORITHM

```
def watermark_changed(health, handled_at):
    return health is not None and health.review_watermark != handled_at

def prune_comments_handled(stored, open_prs):
    kept = {}
    for k, v in stored.items():
        parsed = parse_stored(k)
        numbers = open_prs.get(parsed[0].casefold()) if parsed else None
        if numbers is None or parsed[1] in numbers: kept[k] = v
    return kept
```

## DATA

- `hub.json`: `{"prs": {"comments_handled": {"owner/repo#12": "2026-12-18T10:00:00+00:00"}}}`.
- No new `_PrEntry` field: `entry.row.health.review_watermark` records the
  watermark the health was computed with (step 1).

## Tests (write first)

- helpers: clean drops non-str values / malformed keys / non-dict; lookup is
  case-insensitive; mark stores seconds-precision UTC from an aware datetime
  with microseconds and a non-UTC offset; prune keeps entries of repos without
  a list and of open PRs, drops a missing number.
- `watermark_changed` (parametrized): equal → False; different (also
  `None` vs set) → True; `health is None` with a stored watermark → False.
- source: a PR entry whose first assessment failed (`row.health is None`,
  `next_due = now + RECHECK`) with a stored watermark is served from memory
  before `next_due` (`assess_open_pr` not called) and re-assessed after it.
- source (follow the setup of `test_pr_health_unknown_recheck.py`):
  `assess_open_pr` receives `handled_at` from the settings; a not-yet-due
  entry is re-assessed when the stored watermark differs from its health's
  `review_watermark`, and served from memory when equal.
- publish: a full publish drops the entry of a closed PR, keeps others, and
  does not write when nothing changed (mirror `test_publish_favourites.py`).
