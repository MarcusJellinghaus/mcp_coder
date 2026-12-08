# Step 3 — `watch_epic.py`: `rebuild()`, `join_builds()`, `fresh()`

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 3 only: tests first, then the
code. All three functions are pure (no printing, no I/O; `now` is passed in). Run mypy, ruff and
pytest (`extra_args=["-n", "auto"]`), format, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch_epic.py`
- `src/mcp_coder/jenkins_tools/watch_issues.py` (`Entry.reported`)
- `tests/jenkins_tools/test_watch_epic.py`

## WHAT

`watch_issues.Entry` gets:

```python
    # Epic mode: keys of the events already printed for this issue (see watch_epic.fresh).
    reported: set[tuple[object, ...]] = field(default_factory=set)
```

`watch_epic.py`:

```python
LEAVING = frozenset({"your-turn", "done"})  # events after which an entry leaves the watched set

class Rebuilt(NamedTuple):
    joined: list[Entry]          # joined by this rebuild (the caller runs check_labels on them)
    pattern: re.Pattern[str]     # combined_pattern(epic.open) or NEVER
    end: bool                    # RESULT: done <epic>
    note: str | None             # the one-time no-candidates note

def rebuild(epic: Epic, entries: list[Entry], repos: list[Repo], labels: Labels, now: float) -> Rebuilt: ...
def join_builds(epic: Epic, entries: list[Entry], repos: list[Repo], builds: list[BuildInfo], now: float) -> list[Entry]: ...
def fresh(entry: Entry, key: tuple[object, ...]) -> bool:
    """Return whether the event key is new for the entry, and remember it."""
```

## ALGORITHM

```
rebuild: last = epic.repo.last; found = candidates(last.cached if last else [], epic.repo.name, epic.number, epic.extras)
    key_of = {e: k for k, e in epic.known.items()} | {e: k for k, e in epic.extras.items()}
    drop epic.left and every entry whose key is not in found from entries and its repo's entries (non-candidates: shown = None); epic.left.clear()
    for key, ref_state in found: entry = epic.known.setdefault(key, epic.extras.get(key) or Entry(str(key[1]), key[1], prefix=epic.prefix))
        raw = cached issue `key[1]` of the repo named key[0] (its repo.last); closed = (raw state if raw else ref_state) == "closed"; finished.append(closed or merged label in raw)
        if not closed: open.append(entry); if not watched and raw: read = issue_read(raw, repo.last.read_at) (skip on KeyError/ValueError/TypeError)
            status = current_status(entry.log_label, entry.log_end, read); join if status != entry.shown and one status label whose category is in KEEP_WATCHING or which has bots_follow_up
    gone = [k for k in epic.known if k not in found and k not in epic.extras and no cached issue of its repo has number k[1]]
        # a known candidate that left the cache (a full refresh lists only open issues): closed, counts as finished
    epic.open = open; end = last is not None and (epic raw closed or ((found or gone) and all(finished)))   # finished: only found's
    note once when last is not None and not found and not gone
```

On join: `entry.last_read = read`, `entry.missing = False`, `entry.last_active = now`, append to
`entries` and to its repo's `entries`. "Merged label": `labels.workflow[name]["internal_id"] == "merged"`.
The repo of a key is the `Repo` whose `name.lower()` equals `key[0]`.

```
join_builds: for build in builds: entry = entry_of(build, epic.open); if entry and entry not in entries: join as above (no read) → joined
fresh: if key in entry.reported: return False; entry.reported.add(key); return True
```

## DATA

- Note text: `note: epic #<N>: no sub-issues found; watching on` and, when no cached issue of the epic
  repo has a `sub_issues` or `parent` key, `; the issue cache has no sub_issues / parent fields
  (mcp-workspace older than #453?)`.
- `pattern` is never `None`.

## Tests (first) — `test_watch_epic.py`

Build `Epic` / `Repo` / `Entry` directly; set `repo.last = IssueReads(..., cached=[plain dicts], read_at=...)`.
- join at a bot label, at `status-10`; no join at a human label, when closed, or with several
  status labels;
- no rejoin at the label it left at (`left` + same `shown`); rejoin once the label differs;
- non-candidate leaves silently and gets `shown = None`; entries removed from both lists;
- a read lagging behind the log label (`log_end` newer than `updated_at`) does not rejoin;
- cached state wins over the ref's state;
- pattern over open candidates with a prefix; none → `NEVER` (matches no build name);
- `end`: epic closed; all candidates closed or at `status-99:merged`; not with zero candidates;
  `parent`-fallback-only children (no `sub_issues` key) seen on one rebuild, then all gone from the cache
  on the next (closed, dropped by a full refresh) → `end` and no no-candidates note; a known child still
  cached but no longer linked to the epic is not `gone` (no `end` from it alone);
- note once, with the "no sub_issues / parent fields" variant;
- `join_builds`: a build of an open candidate joins it; of an entry or a non-candidate does nothing;
- `fresh`: first call True, repeat False, other key True.
