# Step 5 — Run set and outside blockers (`epic_run.py`)

## LLM prompt

> Read `pr_info/steps/summary.md` (design point 5) and this file (`pr_info/steps/step_5.md`); the
> member and outside-blocker rules are in `docs/hub/watch-contract.md` (WX-45) and the issue's
> Step 3. Write the tests first, then create `src/mcp_coder/hub/core/watch/epic_run.py` with the
> pure functions below and change `epic.candidates` to take `issues` and `links`. No wiring into
> `EpicWatch` beyond the changed `candidates` call (step 7). One commit.

## WHERE

- New: `src/mcp_coder/hub/core/watch/epic_run.py` (module docstring: "The epic run's rules, pure:
  run set, outside blockers, decisions, status rows. Contract: `docs/hub/watch-contract.md`").
- Modified: `src/mcp_coder/hub/core/watch/epic.py` — `candidates(issues, links, epic, registry)`;
  its one caller `EpicWatch._prepare` passes `snapshot.issues, snapshot.links`.
- Tests: new `tests/hub/core/watch/test_epic_run.py`; existing epic scenarios stay green.

## WHAT

```python
CHILDREN_HEADING = "## Children in other repos"

def body_children(body: str) -> list[tuple[str, int]]:
    """Return the ``owner/repo#N`` refs under the ``## Children in other repos`` heading,
    up to the next heading line; refs elsewhere (e.g. ``## Related``) are ignored."""

@dataclass(frozen=True)
class Outside:
    key: IssueKey
    blocks: IssueKey     # the member or watched-only issue it blocks (first found)
    reason: str          # "" may be offered; "an epic"; "sub-issue of <entry>";
                         # "repo without a [coordinator.repos.*] section"
    direct: bool         # blocks a member (only direct ones may raise outside-blocker)
    known: bool          # reason is settled: the issue is cached, or its repo has no section;
                         # False = configured repo, not cached yet (labels / parent unknown)

@dataclass(frozen=True)
class RunSet:
    members: tuple[IssueKey, ...]            # sub-issues (link order), body children, added; no epic
    outside: tuple[Outside, ...]             # discovery order
    unwatched_children: tuple[IssueKey, ...] # body children in repos without a section

    def scope(self, registry: RepoRegistry) -> frozenset[IssueKey]:
        """Members and outside blockers of configured repos (the watch-scope keys, epic not included)."""

def run_set(
    epic: IssueKey,
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    added: Sequence[IssueKey],
    registry: RepoRegistry,
    labels: LabelCatalogue,
) -> RunSet:
```

## HOW

- Sub-issues: `epic.candidates(issues, links, epic, registry)` (unchanged rule, new signature).
- Body refs and `added` keys go through `registry.canonical_key(repo, n)` (registry spelling);
  `None` → repo without a section.
- Open blockers: `links.open_blockers.get(key, ())` (resolved, cached or not; built by `links.py`).
- Epic check: an issue label whose `labels.ignore_specs.get(label.lower())` has `epic=True`
  (same data as `get_epic_label_names`).
- Other epic: cached `issue.get("parent")` names a parent other than `epic`
  (`(parent["repo"], parent["number"])`, canonicalised).
- Transitive: blockers of a watched-only issue in a configured repo are followed with
  `direct=False`; blockers in unconfigured repos are not followed (not cached).
- Not cached yet: a blocker in a configured repo that is not in `issues` (it joins the scope on
  this step; its repo is read within a cache cycle) gets `known=False`, `reason=""`. Its labels
  and parent are unknown, so it must not be offered yet (step 6 holds its `outside-blocker`); once
  cached, the next `run_set` call settles `known=True` and the reason. Its own blockers are
  followed once it is cached.
- Entry names for reasons: `epic.entry_name(key, epic)`.

## ALGORITHM

```
members = dedupe([*candidates(...), *configured(body_children(epic body)), *canonical(added)]) - {epic}
unwatched_children = body refs whose repo has no section
queue, seen, outside = list(members), set(members) | {epic}, []
for key in queue:
    for b in links.open_blockers.get(key, ()):
        if b in seen: continue; seen.add(b)
        known = b's repo has no section or b in issues
        reason = section-less → "repo without …" | not known → "" | epic label → "an epic" | other parent → f"sub-issue of {name}" | ""
        outside.append(Outside(b, key, reason, direct=key in members, known=known)); if b's repo configured and b in issues: queue.append(b)
```

## Tests (write first)

Pure, with `tests.hub.builders.make_issue` dicts, a hand-built `LinkIndex` and the harness
`REGISTRY` (`me/mcp_coder`, `owner/repo`) and `load_label_catalogue()`:
- `body_children`: refs under the heading only; `## Related` refs ignored; heading as the last
  section; no heading → `[]`; bare `#12` ignored.
- sub-issues + body child `owner/repo#12` + `added` → members in that order, no duplicates, epic excluded;
- body child in an unconfigured repo (`nobody/else#3`) → `unwatched_children`, not a member;
- open blocker of a member that is no member → `Outside(direct=True, reason="", known=True)`;
- blocker in a configured repo not in `issues` (the mcp-tools-py#323 case of #1945: `owner/repo#9`
  blocks 43, not cached) → `known=False`, `reason=""`; the same blocker once cached with the
  `Epic` label → `known=True`, `reason="an epic"`; cached without → `known=True`, `reason=""`;
  section-less blocker → `known=True` with the section reason;
- blocker already a member (or `added`) → not outside;
- blocker with the `Epic` label → reason `"an epic"`; blocker whose `parent` is another epic →
  `"sub-issue of …"`; blocker in an unconfigured repo → section reason, not followed;
- transitive: blocker of an outside blocker → `direct=False`;
- `added` issue whose blocker link is gone stays a member;
- `scope()` holds members and configured outside blockers only.

## DATA

`RunSet` and `Outside` as above (frozen dataclasses).
