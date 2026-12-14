# Step 3 — `timeline.py` part 2: `build_timeline` (periods, roles, durations, builds)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
> Write the tests first, then the code. Make one commit with tests + code, all checks passing.

## WHERE

- `src/mcp_coder/services/issue_timeline/timeline.py`: add the functions below.
- `tests/services/issue_timeline/test_timeline.py`: add the `build_timeline` tests (file created
  in step 2).

## WHAT

```python
Role = Literal["coordinator", "bot", "human"]

@dataclass(frozen=True)
class Period:
    """One row with Phase and Who: a status period, a reopen, or a change without duration."""
    start: datetime                    # aware UTC
    label: str | None                  # status label of the period; None after a one-sided removal
    from_label: str | None
    role: Role
    actor: str | None
    duration: timedelta | None         # None: change while closed, or one-sided removal
    current: bool = False              # runs until the load time (`now`)
    reopened: bool = False             # started by a reopen, not by a status change
    builds: tuple[BuildEntry, ...] = ()
    bot_build: BuildEntry | None = None  # names a bot transition: newest build of the busy period it ends

TimelineRow = Period | StateChange | BuildEntry

BUILD_START_TOLERANCE = timedelta(minutes=2)
"""Dispatch starts the build before it writes the bot_busy label (coordinator dispatch_workflow)."""

@functools.cache
def _categories() -> dict[str, str]:
    """Status label name -> category, from the bundled labels.json."""

def label_category(label: str | None) -> str | None

def build_timeline(
    changes: Sequence[StatusChange | StateChange],   # as returned by changes_from_events
    builds: Sequence[BuildEntry],
    now: datetime,
) -> tuple[TimelineRow, ...]
```

`_categories` reads
`load_labels_config(get_labels_config_path())["workflow_labels"]` → `{item["name"]: item["category"]}`
for the items that have a category (`mcp_coder.config.label_config`).

Role rule (private helper `_role(from_label, to_label) -> Role`):

- `label_category(from) == "bot_pickup"` and `label_category(to) == "bot_busy"` → `"coordinator"`
- `label_category(from) == "bot_busy"` → `"bot"`
- otherwise → `"human"`

## ALGORITHM

Periods (one pass over `changes`, which are already sorted):

```
open_, label, running = True, None, None      # running = index of the period that has no end yet
for c in changes:
  closed       -> end(running, c.at); running=None; open_=False; rows += [c]
  reopened     -> end(running, c.at); open_=True; rows += [Period(c.at, label, label, "human", c.actor, reopened=True)]; running=that
  StatusChange -> frm = c.from_label or label; label = c.to_label   # last known status label
                  if not open_: rows += [Period(c.at, c.to_label, frm, _role(frm, c.to_label), c.actor, duration=None)]
                  else: end(running, c.at); new = Period(...); running = new if c.to_label else None (duration=None)
end(running, now) with current=True     # end(i, t) sets rows[i].duration = t - rows[i].start
```

Keep, for each period started by a transition out of a running period, the index of the period it
ended (for `bot_build`).

Builds:

```
busy = [p for p in periods if label_category(p.label) == "bot_busy" and p.duration is not None]
for b in builds:
  hits = [p for p in busy if p.start - TOL <= b.build.timestamp < p.start + p.duration]
  best = max(hits, key=(p.label == BUSY_OF_STEP.get(b.step), p.start)) -> append b to best.builds
  no hit -> b is a top-level row
bot period whose ended period has builds -> bot_build = newest of them (timestamp, number)
```

Return the rows sorted by `(time, isinstance(row, BuildEntry))`, where time is `Period.start`,
`StateChange.at` or `build.timestamp`. Each period's `builds` are sorted by
`(timestamp, number)`. Use `dataclasses.replace` to fill in `duration`, `current`, `builds` and
`bot_build` on the frozen periods.

## DATA

- A tuple of `Period | StateChange | BuildEntry`, all times aware UTC.
- `StateChange` rows are "closed" only, because a reopen becomes a `Period` with `reopened=True`.

## Tests (write first): `test_timeline.py` (added to the step 2 file)

Use real label names from `labels.json`, so the cached categories apply:

- `status-05:plan-ready` is `bot_pickup`.
- `status-06:implementing` is `bot_busy`.
- `status-07:code-review` is `human_action`.

Cases:

- **Periods and durations:** consecutive changes give `duration = next.start − start`; the last
  period has `duration = now − start` and `current=True`.
- **Close stops the clock:** the period ends at the close; a `StateChange("closed")` row follows;
  no current period.
- **Change while closed** (`status-99:merged` after close): a period with `duration=None`.
- **Reopen:** a `Period(reopened=True)` with the last known label (also one set while closed),
  role human; it runs until `now`.
- **One-sided events:** a labeled without a partner starts a period, with the role taken from the
  running period's label. An unlabeled without a partner ends the running period, gives a row with
  `label=None` and `duration=None`, and leaves no current period.
- **Roles:** 05→06 is coordinator; 06→07 is bot; 04→05 is human (with actor);
  `label_category("status-xx:unknown")` is `None`.
- **Builds:**
  - Inside a busy period → child.
  - Starts within the tolerance before the period → child.
  - Outside every busy period → top-level row.
  - Two overlapping candidates → the one labelled `BUSY_OF_STEP[step]` wins.
- **Naming:** with two builds in the busy period, the following bot period's `bot_build` is the
  newer one.
- **Order:** rows are sorted by time; a period sorts before a build at the same time.
