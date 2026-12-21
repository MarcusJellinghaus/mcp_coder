# Step 6 — Decisions and `status.md` rows (`epic_run.py`)

## LLM prompt

> Read `pr_info/steps/summary.md` (design points 5 and 6) and this file
> (`pr_info/steps/step_6.md`); the decision-event table, `status.md` columns and line formats are in
> `docs/hub/watch-contract.md`. Write the tests first, then add `Decision`, `StatusRow`, `Plan`,
> `plan` and `status_markdown` to `src/mcp_coder/hub/core/watch/epic_run.py`. Pure functions only;
> no wiring into `EpicWatch` (step 8). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/epic_run.py`
- `src/mcp_coder/hub/core/watch/epic.py` — rename `_merged` to `is_merged` (public; its callers
  updated) so `epic_run.py` can use it.
- Tests: `tests/hub/core/watch/test_epic_run.py`

## WHAT

```python
@dataclass(frozen=True)
class Decision:
    name: str                    # analyse | final-round | close-blocker | merge | outside-blocker
    key: IssueKey
    detail: str                  # merge: "PR #7 ready"; outside-blocker: "(blocks 43)"; else ""
    state: tuple[object, ...]    # dedupe key: name + label (+ PR number / blockers)

@dataclass(frozen=True)
class StatusRow:
    key: IssueKey
    entry: str
    status: str                  # status labels joined, "closed", or "unknown"
    blockers: str                # open blockers' entries, "" for none
    pr: str                      # "#7 ready" / "#7 not ready (…)" / ""
    rank: str                    # "blocks 2, critical", "cycle", ""
    next: str                    # the row's decision name, ""
    notes: tuple[str, ...]       # added, held, merge-self, outside, outside (pending), declined, reasons

@dataclass(frozen=True)
class Plan:
    decisions: tuple[Decision, ...]              # work order; outside-blocker ones last
    rows: tuple[StatusRow, ...]
    waiting: tuple[tuple[str, ...], tuple[str, ...]] | None
    """nothing-left: (unfinished unheld member entries, declined/unanswered outside entries); None when not."""

def plan(
    epic: IssueKey,
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    prs: Mapping[IssueKey, PrCell],
    run: RunSet,
    config: RunConfig,
    labels: LabelCatalogue,
) -> Plan:

def status_markdown(epic_entry: str, merge: bool | None, rows: Sequence[StatusRow]) -> str:
    """Render ``status.md``: title, ``merge: on | off | config`` line, one table row per StatusRow."""
```

## HOW

- Work order: `work_graph([epic, *cached members], links, issues)` + `rank_work(graph.nodes,
  graph.edges, lambda _: True, unit_weight, graph.extra)` (`hub/core/links_work_order.py`,
  `workflow_utils/work_order.py`). Passing the epic makes it the parent root, so its children
  come in epic order; other-repo children and `added` follow. Members not in the cache go last.
- Status label → `labels.status(name)` and its `internal_id`: `created` (status-01),
  `analysed_awaiting_blocker` (status-01b), `pr_created` (status-10), `merged` (status-99).
  Bot step: `info.category in {"bot_pickup", "bot_busy"}` (as `epic._MEMBER_CATEGORIES`).
  Use `watch.labels.issue_status`; only an issue with exactly one status label decides.
- Finished: closed, or the merged label (reuse `epic._merged`; make it public as `is_merged`).
- PR and readiness from `PR_CELL` (`assess/pr_cell.py`): `cell.number`;
  readiness `"ready"` if `cell.merge_ready`, else `"not ready (<mergeable_state>, <flag texts>)"`,
  `"unknown"` without parts.
- `prs` is built by the caller from `snapshot.rows` (`row.cells.get(PR_CELL)`), keeping `plan` pure.

## ALGORITHM

```
for key in ranked unfinished members, skip held:
    s = status internal id (one label) ; opens = links.open_blockers.get(key, ())
    created            → Decision("analyse", key, "", ("analyse", label))
    awaiting & blocked_by_open == 0 → Decision("final-round", …)
    awaiting & opens & len(opens) >= blocked_by_open & every b in issues and is_merged(b)
                       → Decision("close-blocker", …, ("close-blocker", label, opens))
    pr_created & cell.number → Decision("merge", key, f"PR #{n} {readiness}", ("merge", label, n))
for o in run.outside: if o.direct and o.known and not o.reason and o.key not in added|declined → Decision("outside-blocker", o.key, f"(blocks {entry(o.blocks)})", ("outside-blocker",))
    # o.known False (configured repo, not cached yet): held, no decision; the row note is "outside (pending)"
waiting = None if any unheld unfinished member is at a bot step or status-10, or any member decision exists, or none unfinished
          else (unfinished unheld member entries, entries of direct outside blockers not added)
```

## Tests (write first)

One fixture per rule (cached issues + `LinkIndex` + `RunConfig`):
- status-01 member → `analyse`; held status-01 member → no decision, row note `held`;
- status-01b, `blocked_by_open == 0` → `final-round`; with an open blocker → none;
- status-01b, every open blocker cached at `status-99:merged` → `close-blocker`; one blocker
  not cached (unwatched repo) → none; one blocker at another label → none;
- status-10 with PR cell #7 merge-ready → `merge … PR #7 ready`; readiness change → same `state`;
  PR number change → different `state`; no PR number → no `merge`;
- new direct outside blocker → `outside-blocker X (blocks 43)`; in `added` → it is a member
  (built via `run_set`) and gets member decisions; in `declined` → none, row note `declined`;
  reason set → none; `direct=False` → none;
- uncached configured-repo blocker (mcp-tools-py#323 case of #1945): `owner/repo#9` blocks 43 and
  is not in `issues` → no `outside-blocker`, row note `outside (pending)`; the same fixture with
  `owner/repo#9` cached without an epic label or other parent → exactly
  `outside-blocker owner/repo#9 (blocks 43)`; cached with the `Epic` label → none, reason note;
- order: decisions follow `rank_work` order (a blocked member after its blocker);
- `nothing-left`: members only at human labels (e.g. status-04) → `waiting` with their entries and
  the declined outside blocker; a member at a bot label or status-10, or a pending decision → `None`;
  every member finished → `None`;
- `status_markdown`: header and one row per `StatusRow`, columns in contract order; same input →
  same text (deterministic, no time stamp).

## DATA

`Decision`, `StatusRow`, `Plan` as above; `status_markdown` returns the whole file text.
