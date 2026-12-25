# review-implementation review log 1

## Round 1 — 2026-12-25

**Findings**:

`src/mcp_coder/hub/core/watch/epic_watch.py:508` — medium — After `nothing-left` has been sent, one step where a watched repo has a read error makes `_nothing_left_confirmed` return False even though nothing is still left. The dedupe then clears the epic key (`_sent[epic] = None`, line 526-528), so the next good read sends `nothing-left` again. Before this change a repo error never touched this event. Now a GitHub hiccup gives a duplicate event, and `/epic_run` stops and asks again. Fix: apply the hold only to the first send, e.g. treat the event as pending when `self._sent.get(self._epic) is not None or self._nothing_left_confirmed(...)`. Add a WC-114 case: nothing-left sent, then a repo read error, then recovery → exactly one `nothing-left`. (I worked this out from the code and did not run it.)

**Decisions**:

tasks

- In src/mcp_coder/hub/core/watch/epic_watch.py (around line 508-528), apply the nothing-left confirmation hold only before the first send. Once `nothing-left` has been sent for the epic, a repo read error must not clear `_sent[epic]`: treat the event as still pending when `self._sent.get(self._epic) is not None or self._nothing_left_confirmed(...)`. Then a transient GitHub error after the event has been sent does not re-emit it on the next good read.
- Add a WC-114 test case: `nothing-left` is sent, the next step has a read error on a watched repo, and the step after that recovers with nothing still left. Assert that exactly one `nothing-left` event is emitted across the sequence.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

`src/mcp_coder/hub/core/watch/epic_watch.py:511` — low — Once one `nothing-left` has gone out, any later `nothing-left`, even one with a different member list, skips the hold. `_nothing_left_since` keeps the first sighting time, so the 2-minute and newer-read checks pass at once. A lagging blocker count at that point can still give `nothing-left`, then `final-round`. Fix: restart `_nothing_left_since` whenever the waiting state changes, and skip the hold only when the state equals `_sent[epic]`.
`docs/hub/watch-contract.md:405` — low — The WC-114 row lists cases (a) to (c) but not the read-error case that `test_wc114_read_error_after_nothing_left_sends_it_once` covers: after `nothing-left` is sent, a read error and then recovery give exactly one `nothing-left`. The contract changes only through rows, so the row should get a (d) case.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/watch/epic_watch.py (around line 511), skip the nothing-left hold only when the new waiting state equals the state already in `_sent[epic]`. Whenever the waiting state (for example the member list) differs from the last one seen, reset `_nothing_left_since` so the 2-minute wait and the newer-read confirmation start again. Add a WC-114 test: `nothing-left` is sent, a `nothing-left` with a different member list follows, and the second one is not emitted until a newer read confirms it.
- In docs/hub/watch-contract.md (WC-114 row, around line 405), add a case (d): after `nothing-left` is sent, a watched repo has a read error and then recovers, and exactly one `nothing-left` is emitted. This matches `test_wc114_read_error_after_nothing_left_sends_it_once`. If the member-list-change case from the other task is added, list it as case (e).

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
