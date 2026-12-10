# Step 2 — Engine: `set_local_favourite` and pruning after a full publish

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 2** as described in
> `pr_info/steps/step_2.md`. Step 1 is done (`rows/favourites.py` has the key helpers).
> Write the tests first, then the code. Run mypy, ruff and the tests of the changed modules
> (unit filter from the summary). One commit.

## Goal

The engine is the one writer of `favourites.local`: `set_local_favourite(key, on)` stores the
key and re-publishes; after every full publish it removes keys whose issue is closed or gone,
only where the repo's data can be trusted.

## WHERE

- `src/mcp_coder/hub/core/rows/favourites.py` — `prune_local_favourites` (pure)
- `src/mcp_coder/hub/core/engine.py` — `set_local_favourite`, `_prune_local_favourites`, call in `_publish`
- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike.set_local_favourite`
- `tests/hub/conftest.py` — `FakeEngine.set_local_favourite`
- Tests: `tests/hub/core/rows/test_favourites.py` (prune), new `tests/hub/core/test_engine_local_favourites.py`,
  `tests/hub/test_fixtures.py` (fake writes the store)

## WHAT

```python
# rows/favourites.py
def prune_local_favourites(
    stored: Sequence[str], snapshot: HubSnapshot, registry: RepoRegistry
) -> list[str]

# engine.py (HubEngine)
def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]
def _prune_local_favourites(self, snapshot: HubSnapshot, registry: RepoRegistry) -> None

# ui/base.py (HubEngineLike)
def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]:
    """Add or remove a local favourite and re-publish without a poll."""

# tests/hub/conftest.py (FakeEngine)
self.local_favourites_set: list[tuple[IssueKey, bool]] = []
def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]
```

## HOW

- `set_local_favourite`, modelled on `set_filters`:
  `self._store.update(LOCAL_FAVOURITES_KEY, lambda old: toggle_local_favourite(old, key, on), notify=False)`,
  then `return self._publish_workers.submit(self._publish)`. `notify=False` because the change
  callback may refresh `issue_cache` and stop cycles.
- `FakeEngine.set_local_favourite` writes the same way and records `(key, on)`. Then, in this
  order: if a scripted snapshot is pending, it emits it (`self.emit_next()`; in the dialog test
  that is the snapshot holding the newly added row), and only after that returns
  `_resolved_none()`. With nothing pending it emits nothing. This mirrors the real engine, whose
  publish hands the snapshot to `on_snapshot` before the returned future resolves.
- In `_publish`, inside the existing `if full:` branch after `_request_changed`, call
  `self._prune_local_favourites(snapshot, registry)` in its own `try/except Exception` with
  `logger.exception("Hub local favourites prune failed")`. No publish after it: a pruned key
  is not a row (closed or missing), and full builds run at least every 30 s.
- `prune_local_favourites` reads `snapshot.repos` (shown repos only, keyed by section name,
  with `last_fetched` / `error`) and `snapshot.issues`.

## ALGORITHM

```text
prune_local_favourites(stored, snapshot, registry): kept = []
  for entry in stored: parsed = parse_stored(entry); ref = registry.by_full_name(parsed[0]) if parsed else None
    state = snapshot.repos.get(ref.name) if ref else None
    if parsed is None or state is None or state.last_fetched is None or state.error: kept.append(entry); continue
    issue = snapshot.issues.get((ref.full_name, parsed[1]))
    if issue is not None and issue["state"] == "open": kept.append(entry)
  return kept
_prune_local_favourites: current = clean(store.get(KEY, [])); kept = prune(current, snapshot, registry)
  if kept == current: return                      # write only when the list changed
  dropped = set(current) - set(kept)
  store.update(KEY, lambda old: [e for e in clean(old) if e not in dropped], notify=False)   # a concurrent Add survives
```

## DATA

- `prune_local_favourites` returns the entries to keep, order preserved.
- Kept unconditionally: entries of hidden or unconfigured repos (no `RepoState`), repos without
  `last_fetched` (first snapshots after start), repos with an `error` (registry or fetch error).

## Tests (write first)

`tests/hub/core/rows/test_favourites.py` — `prune_local_favourites`:
- open issue → kept; closed → removed; missing from `snapshot.issues` → removed.
- hidden repo (no entry in `snapshot.repos`) → kept; unconfigured repo → kept.
- `RepoState(last_fetched=None)` → kept; `RepoState(last_fetched=NOW, error="x")` → kept.
- order preserved.

`tests/hub/core/test_engine_local_favourites.py` (pattern of `test_engine_column_filters.py`,
`FakeSource` with `repo_fetched` set so pruning can run):
- `set_local_favourite(key, True)` → stored in `hub.json` as `"owner/a#1"`, row has
  `"local_favourites"` in `selected_by` and is in the Favourites group; no extra poll.
- `set_local_favourite(key, False)` → entry removed.
- prune: a stored key of a closed / missing issue in a fetched repo is removed after a publish;
  a key of a hidden repo stays; nothing is written when nothing changed (file mtime / content unchanged).
- restart: a second engine on the same `hub.json` lists the favourite.

`tests/hub/test_fixtures.py`: `FakeEngine.set_local_favourite` writes the store and records the call;
with a pending scripted snapshot it is emitted to `on_snapshot` before the call returns; with none
pending nothing is emitted.
`tests/hub/ui/test_engine_protocol.py` already checks both engines satisfy `HubEngineLike`; it must still pass.
