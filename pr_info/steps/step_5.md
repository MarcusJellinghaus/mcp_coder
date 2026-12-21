# Step 5 — `waiting:` line: cause, wait start, `waiting since`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` with TDD: tests first, then code. Contract rows: WX-41, WC-75, WC-76, WC-98 and every WC row with a `waiting:` line. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/labels.py` — `waiting_cause()`, `waiting_line()` (next to `waiting_text`)
- `src/mcp_coder/hub/core/watch/state.py` — `wait_start()`; new field `EntryState.wait_from`; `EntryState.waiting` docstring
- `src/mcp_coder/hub/core/watch/checks.py` — new `WatchChecks._waiting()`; `_row_checks` uses it
- `src/mcp_coder/hub/core/watch/epic_watch.py` — `_entry_events` passes builds to `_row_event`; `_row_event` uses `_waiting` and `wait_start`
- Tests: `tests/hub/core/watch/test_scenarios_epic.py`, `test_scenarios_issue.py`, `test_scenarios_issues.py`

## WHAT

```python
# labels.py
def waiting_cause(text: str) -> str:
    """Return the ``waiting:`` text without numbers: a count change alone is no new cause."""
    return re.sub(r"\d+", "", text)

def waiting_line(text: str, since: datetime | None) -> str:
    """Return ``<text>; waiting since HH:MM`` (local time); ``text`` without a start."""

# state.py
def wait_start(
    previous: datetime | None, first_seen: datetime | None, builds: Iterable[BuildInfo]
) -> datetime | None:
    """Return the latest of the previous wait start, the label's first sighting and
    the newest end of a finished build.

    ``previous`` keeps the start from moving back when the entry's last build
    drops out of the build list (``RECENT_LIMIT`` newest builds per job path).
    """

# EntryState (state.py)
wait_from: datetime | None = None
"""Wait start of the last ``waiting:`` check; only ever raised (``wait_start``)."""

# checks.py (WatchChecks)
def _waiting(self, out: Out, snapshot: HubSnapshot, entry: Entry, row: RowView,
             mismatch: MismatchResult | None, since: datetime | None) -> str | None:
    """Print ``waiting:`` when its cause changed; remember the cause.

    Returns:
        The waiting text (``EVENT: waiting`` detail); ``None`` when not waiting.
    """
```

`EntryState.waiting` docstring: "Cause (`waiting_cause`) of the last `waiting:` line while the rule still fires."

## ALGORITHM

`wait_start`:

```
ends = [build_end(b) for b in builds]          # jenkins_operations.builds.build_end; None without a duration
return max((t for t in (previous, first_seen, *ends) if t is not None), default=None)
```

`build_end` returns `None` for a running build or one without a duration; the `is not None` filter drops those. A new label sighting sets `first_seen` to now, later than any stored start, so the start never needs a reset.

Both callers store the result: `since = es.wait_from = wait_start(es.wait_from, es.first_seen, own)`. The `EVENT: waiting` `_fresh` key and the `waiting since` text then never move back.

`_waiting`:

```
es = state.entries[entry.key]
if mismatch is None: es.waiting = None; return None
text = waiting_text(mismatch, row.repo_name in snapshot.launch_repos.get("bot", ()))
if waiting_cause(text) != es.waiting: out.say(entry_prefix(entry) + waiting_line(text, since))
es.waiting = waiting_cause(text); return text
```

`_row_checks` (list mode): replace the `text = None … es.waiting = text` block with `es.wait_from = wait_start(es.wait_from, es.first_seen, builds.get(entry.key, ()))`, then `self._waiting(out, snapshot, entry, row, mismatch, es.wait_from)`.

`EpicWatch._row_event(out, snapshot, entry, state_key, own)` (new `own: Sequence[BuildInfo]` param, passed from `_entry_events` as `builds.get(entry.key, ())`):

```
since = es.wait_from = wait_start(es.wait_from, es.first_seen, own)
text = self._waiting(out, snapshot, entry, row, mismatch, since)
if text is None or since is None or out.now - since < self.options.idle: return
if self._fresh(("waiting", entry.key, es.printed, since)): self._event(out, "waiting", entry, f"{label} ({text})")
```

`_holds` and `_follow_up_timer` stay unchanged.

## Tests (write first)

- Every expected `waiting:` line (epic, issue, issues tests; e.g. `WAITING_IDLE` uses) ends with `; waiting since HH:MM` — compute it from the harness clock with `astimezone()` like the code, or add a small test helper `since(dt)`.
- WC-76 extension: after the first `waiting: executors busy 2/2; queue: 1` line, change the queue depth (`harness.jenkins.summary`) → no new `waiting:` line.
- `test_wc98_no_waiting_event_right_after_a_long_build` (epic, `--idle` e.g. 5 min): 43's build runs long; the read turns 43 to a pickup label during it, longer than `--idle` before the build ends; the build ends `success` → no `EVENT: waiting` within `--idle` of the end, one after it. If the hub fires M2 `stuck` for the running build at that label, use a build step without a busy label or assert only on the `EVENT: waiting` lines.
- `test_wc98_build_leaving_the_list_gives_no_second_waiting_event` (epic, same setup): after the `EVENT: waiting` that follows the build's end, the entry's build drops out of `BUILD_LIST` (`harness.jenkins` no longer lists it) → still exactly one `EVENT: waiting` for 43, and no new `waiting:` line, after running on for longer than `--idle`.

## DATA

`waiting_cause -> str`, `waiting_line -> str`, `wait_start -> datetime | None`, `_waiting -> str | None`. `EntryState.waiting` holds the cause. New `EntryState.wait_from: datetime | None` (only ever raised).
