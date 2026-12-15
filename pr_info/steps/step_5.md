# Step 5 — `WatchScope`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`)
test-first: write the tests below, then add `WatchScope` to `hub/core/app.py`. No engine
wiring yet (step 6). One commit.

## WHERE

- `src/mcp_coder/hub/core/app.py`
- New: `tests/hub/core/test_watch_scope.py`

## WHAT

```python
class WatchScope:
    """The watched issue keys of a watch engine; the single source of them (thread-safe)."""

    def __init__(self, store: SettingsStore, registry: RegistryProvider) -> None: ...

    def keys(self) -> frozenset[IssueKey]:
        """Return the current watched keys (registry spelling); empty before ``set_keys``."""

    def set_keys(self, keys: Iterable[IssueKey]) -> frozenset[IssueKey]:
        """Set the watched keys; return the keys whose repo is not configured."""
```

## HOW

- Imports: `threading`, `Iterable`, `RegistryProvider` from `.engine`,
  `LOCAL_FAVOURITES_KEY` from `.favourite_entries`, `format_key` from `.rows.favourites`,
  `IssueKey` from `.model`.
- `self._keys: frozenset[IssueKey] | None = None` → the first `set_keys` always writes.
- Writes go through `store.update(path, lambda _old: value)`; after `engine.start()` the
  engine's change handler re-publishes and refreshes the issue cache for newly shown repos.
- Favourites are written only when the canonical set changed: `_prune_local_favourites`
  drops closed keys from the in-memory list on full publishes, and re-adding them would
  loop. `keys()` never reads `favourites.local`.
- Show is written by repo name for every configured repo (`repos.*.show` would have no
  effect: lookups fall back to the built-in defaults).
- Docstring: an empty set is all-builds mode; a non-empty set whose keys are all of
  unconfigured repos keeps the previous state (only the unknown keys are returned); one
  caller at a time (the front end). Known limit: `set_keys` writes `repos.<n>.show` only
  for the repos in the registry at call time; a repo that `RegistryLoader` picks up from
  `config.toml` during a watch keeps the built-in Show default and is not limited to the
  watched set (no re-apply on registry change).

## ALGORITHM

```
registry = self._registry()[0]
keys = list(keys)
canon = {registry.canonical_key(*k) for k in keys} - {None}; unknown = keys whose canonical_key is None
if keys and not canon: return unknown          # all unknown: keep the previous state, never all-builds mode
with self._lock: if canon == self._keys: return unknown; self._keys = frozenset(canon)
shown = {repo for repo, _ in canon} if canon else {r.full_name for r in registry.refs if r.executor_job_path}
store.update(LOCAL_FAVOURITES_KEY, -> sorted(format_key(k) for k in canon))   # [] in all-builds mode
for ref in registry.refs: store.update(f"repos.{ref.name}.show", -> ref.full_name in shown)
return unknown
```

## DATA

- `keys()` → `frozenset[IssueKey]`.
- `set_keys()` → `frozenset[IssueKey]` of the keys of unconfigured repos, as given.

## Tests (`test_watch_scope.py`)

Use `MemorySettingsStore(tmp_path / "hub.json")` and a registry provider returning
`make_registry("a", "b", "c")` (with `dataclasses.replace(ref, executor_job_path=...)`
where needed).

- Canonicalisation: `("OWNER/A", 1)` → `keys() == {("owner/a", 1)}`; `("x/y", 2)` is
  returned as unknown and not in `keys()`.
- Watched mode: `favourites.local == ["owner/a#1", "owner/b#2"]`; Show on for `a`, `b`,
  off for `c` (read with `store.get("repos.c.show")`).
- All keys unknown: after `set_keys([("owner/a", 1)])`, `set_keys([("x/y", 2)])` returns
  `{("x/y", 2)}` and keeps the previous state — `keys()`, `favourites.local` and Show
  unchanged, no write (change callback not called). On a fresh scope it writes nothing
  and `keys()` stays empty.
- All-builds mode (`set_keys([])`): `keys()` empty, `favourites.local == []`, Show on only
  for the repos with an `executor_job_path`.
- Runtime change: a second `set_keys` with another set updates `keys()`, favourites and
  Show; the change callback (`store.set_on_change`) sees the `repos.<n>.show` updates.
- Unchanged set: after removing a key from `favourites.local` by hand (as the prune does),
  `set_keys` with the same keys writes nothing (favourites stay pruned).
