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
