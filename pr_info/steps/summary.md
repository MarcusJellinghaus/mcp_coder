# Summary — #2010 fix(watch): no false `nothing-left` during a label change; `--important-only` for `--follow`

Two independent changes to `mcp-coder watch`, found while running epic #1993 with `/epic_run`, plus the skill and doc updates that go with them.

## 1. Hold back `nothing-left` (epic mode)

**Problem:** the epic watcher sends `EVENT: nothing-left` as soon as one GitHub read shows no pending work. Two races give a false event:
- the coordinator removes the old status label before it adds the new one, and a read in between sees a member with no status label;
- a blocker already shows as closed while the waiting issue still has the old blocker count (`nothing-left`, then `final-round`).

`/epic_run` treats `nothing-left` as a stop.

**Change:** `EpicWatch` sends `nothing-left` only after both conditions hold:
- 2 minutes (`NOTHING_LEFT_HOLD`) have passed since it first saw "nothing left";
- every watched repo has a successful read (`last_fetched` set, no `error`) **newer** than that moment, and that read still shows nothing left.

If work appears before then, nothing prints. With a low GitHub budget reads come every 2 to 5 minutes, so the newer-read condition is what holds the event back; 2 minutes alone would be too short.

**Unchanged:**
- `status.md` is written on every step, as today.
- All other events keep their timing.
- If nothing is really left, the event still comes, at least 2 minutes later. That includes the re-send by a newly started watcher.

## 2. `mcp-coder watch --follow FILE --important-only`

**Problem:** the follower passes every timestamped line (`still watching`, label changes, build starts). Each line wakes the Claude session, which then writes a message to the user.

**Change:** a new flag, valid only with `--follow`, that hides the noise:
- `still …` lines: the quiet line and the heartbeat build lines (`EVENT: heartbeat` still passes);
- `running` build lines (build starts);
- `label:` lines, both the GitHub-read form and the log-scan form;
- `waiting:` lines (`EVENT: waiting` still passes).

Everything else the follower passes today still passes:
- `RESULT:`, `EVENT:`, `next:`, `note:`, `watching …`, `PR created`;
- finished build lines, `newest …` lines;
- `Jenkins error:`, `jenkins-down`, `jenkins-back`;
- `GitHub check failed` / `GitHub check works again`.

Hidden lines still advance the cursor, so they reset the 35-minute idle limit. The current code already behaves this way; a test pins it.

`/epic_run` arms its Monitor with the flag, in epic and list mode. `/jenkins_watch`'s "too old" rule also covers `unrecognized arguments: --important-only`.

## Architectural / design changes

- **Hold state lives in `EpicWatch`:** it already keeps state between steps. One new field, `_nothing_left_since: datetime | None`, is set when the plan first reports `waiting` and reset when it stops.
  - The release check compares each watched repo's `last_fetched` with that single timestamp, so no per-repo bookkeeping is needed.
  - A read error counts as "not read", so a GitHub outage holds the event until a successful read.
  - `epic_run.plan` and `status_markdown` are untouched. The existing "send on state change" logic (`_sent`) still dedupes.
- **The filter is a block list, not an allow list:** one extra regex, `NOISE`, in the stdlib-only `utils/watch_follow.py`. A new line format the watcher gains later passes by default rather than being silently hidden.
- **CLI:** `--important-only` is not added to `WATCH_DEFAULTS` (`--follow` rejects every option listed there). `validate_watch` rejects it without `--follow`, and `execute_watch` passes it to `follow(..., important_only=...)`.
- **Contract:**
  - new deliberate difference WX-48 (the hold);
  - new constant row `NOTHING_LEFT_HOLD`;
  - WC-79 updated (its first `nothing-left` no longer prints);
  - new scenario WC-114;
  - the `--follow` row and the follower paragraph name the new flag.

## Files created or modified

| File | Change |
|---|---|
| `src/mcp_coder/hub/core/watch/epic_watch.py` | `NOTHING_LEFT_HOLD`, `_nothing_left_since`, `_nothing_left_confirmed`; hold in `_decision_events`; module docstring |
| `tests/hub/core/watch/test_scenarios_epic_run.py` | New hold tests (label gap, blocker race, slow read) |
| `tests/hub/core/watch/test_scenarios_epic.py` | WC-79 test updated; contract test of `NOISE` against real watcher lines |
| `src/mcp_coder/utils/watch_follow.py` | `NOISE` regex, `follow(..., important_only=False)`, docstring |
| `src/mcp_coder/cli/commands/watch.py` | `--important-only` argument, validation, pass-through to `follow` |
| `tests/utils/test_watch_follow.py` | Filter test, idle-limit-with-hidden-lines test |
| `tests/cli/commands/test_watch.py` | Flag tests; `crash` fake accepts the keyword |
| `docs/hub/watch-contract.md` | WX-48, `NOTHING_LEFT_HOLD`, `nothing-left` row, WC-79, WC-114, `--follow` row and paragraph |
| `docs/cli-reference.md` | `watch` section: `--important-only` |
| `.claude/skills/epic_run/SKILL.md` | Watcher step: Monitor command with `--important-only` |
| `.claude/skills/epic_run/watch_list_mode.md` | List-mode watcher: Monitor command with `--important-only` |
| `.claude/skills/jenkins_watch/SKILL.md` | "Too old" rule covers `unrecognized arguments: --important-only` |

No new modules or folders.

## Steps

1. `step_1.md` — hold back `nothing-left` in `EpicWatch` (code, tests, contract).
2. `step_2.md` — `--follow --important-only` (follower, CLI, tests, contract `--follow` row, CLI reference).
3. `step_3.md` — skills: `/epic_run` uses the flag; `/jenkins_watch` "too old" rule.
