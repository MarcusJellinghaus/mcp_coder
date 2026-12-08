# Step 5 — Hub `MERGE` action and docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`
> exactly. TDD: write `tests/hub/core/actions/test_merge.py` first, then the
> code; then the three docs edits under "Docs". Run format, pylint, mypy, pytest
> (fast marker set, `-n auto`), lint-imports and tach; commit once when all
> pass. `order=60` is unused in `ACTIONS` (`RUN_VERIFY` has 50); if another
> action already uses 60, pick the next free value below 100.

## WHERE

- New: `src/mcp_coder/hub/core/actions/merge.py`
- Modify: `src/mcp_coder/hub/core/actions/__init__.py` (import + register `MERGE`
  right after `RUN_VERIFY`, before `OPEN_PR`)
- New tests: `tests/hub/core/actions/test_merge.py`
- Docs: `docs/hub/open-decisions.md` (row D-26), `docs/hub/architecture.md`
  (the "Flags only for …" bullet in the runtime section: `--no-launch` …
  "F1 and F4 honour it"), `docs/hub/data-model.md` (§5.2 "Label writes by hub
  actions", step 3)

## WHAT

```python
MERGE = Action(
    id="merge", label="Merge", order=60, scope="row",
    applies=_applies, run=_run, inline=True, confirm=_confirm,
    busy_label="merging…", long_running=True,
)

def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool
def _confirm(row: RowView | None) -> str | None
def _run(ctx: ActionContext, row: RowView | None) -> ActionResult
def _message(outcome: MergeOutcome) -> str            # fixed text per reason
def _label_names() -> dict[str, str]                 # internal_id -> label name
```

## HOW

Imports: `PR_CELL` (`..assess.pr_cell`), `SESSION_CELL` (`..assess.interactive_session`),
`SOURCE_NAME` (`..sources.pr_health`, = `"pr_health"`), `utc_now` (`..rate_budget`),
`Fact`, `ActionResult`; `run_auto_merge`, `finish_merge_outcome`, `MergeOutcome`
from `mcp_coder.workflow_steps.merge`; `RepoIdentifier`,
`update_issue_labels_in_cache` from `mcp_coder.mcp_workspace_github`;
`build_label_lookups`, `load_labels_config`, `get_labels_config_path` from
`mcp_coder.config.label_config` (`_label_names` returns `["id_to_name"]`).

- `_applies`: `row` not None, `row.status` not None and
  `row.status.internal_id in {"pr_created", "merge_failed"}`; `PR_CELL` present
  with `merge_ready`, `number`, `branch`, `head_sha`; `SOURCE_NAME not in row.stale`;
  `not row.held`; `SESSION_CELL` present and `not cell.no_launch`.
  `repo` / `snapshot` unused. Repo `auto_merge` is not read.
- `_confirm`: `f"Squash-merge PR #{cell.number} into {cell.base_branch or 'its base branch'}?"`.
- `_message` (status-bar text, `ok=False` cases):
  `pr_changed` "PR changed — not merged"; `alerts_open` "open code-scanning alert — not merged";
  `alert_check_failed` "code-scanning alert check failed — not merged";
  `rate_limited` "GitHub rate limit, resets at HH:MM UTC — not merged" or
  "GitHub rate limit, reset unknown — not merged";
  `dirty` "PR has merge conflicts — not merged"; `behind` "PR is behind its base — not merged";
  `merge_failed` / anything else: `f"merge failed: {dict(outcome.comment_fields).get('Error') or 'see log'}"`.
  Exception text: `f"merge error: {exc}"` (prefix used by no outcome text).

## ALGORITHM (`_run`)

```
if ctx.options.no_launch: return ok=False "merge disabled (--no-launch)"
cell, ref, issue = PR_CELL of row, registry.by_full_name(row.key[0]), ctx.snapshot.issues.get(row.key)
if any missing or not _applies(row, None, ctx.snapshot): return ok=False "nothing to merge"
names = _label_names(); old = first label in issue["labels"] equal to names["pr_created"] or names["merge_failed"]
try: outcome = run_auto_merge(ref.repo_url, cell.branch, verified_sha=cell.head_sha)
     if outcome.label_id in ("merged", "merge_failed"):
         _, written = finish_merge_outcome(ref.repo_url, outcome, from_label_id=<id of old, else row.status.internal_id>,
             issue_number=row.key[1], update_issue_labels=ref.update_issue_labels, post_issue_comments=ref.post_issue_comments)
except Exception as exc: log line; return ok=False f"merge error: {exc}", refresh pr_health
log one line: issue, PR, sha, outcome.label_id, outcome.reason
if written and old: update_issue_labels_in_cache(RepoIdentifier.from_full_name(ref.full_name), n, old, names[label_id])
    read_at = utc_now(); issues={key: Fact(issue copy with old→new label, read_at)};
    memory={key: lambda m: dataclasses.replace(m, refreshed_at=read_at)}
return ActionResult(ok=label_id == "merged", message="merged PR #N" or _message(outcome), refresh={"pr_health": False}, issues, memory)
```

## DATA

- Replacement issue: `cast(IssueData, {**issue, "labels": [new if l == old else l for l in issue["labels"]]})`,
  built from the click-time snapshot; `read_at` taken **after** the cache patch.
- `refresh` is `{"pr_health": False}` on every path that called GitHub.
- `pr_created` never writes a label, a comment or the cache.
- Log line (INFO, logger of the module):
  `"Hub merge: issue #%d PR #%d at %s → %s (%s)"`.

## Tests (write first) — `tests/hub/core/actions/test_merge.py`

Fixtures from `tests/hub/conftest.py` (`make_row`, `make_snapshot`,
`make_issue`, `make_registry`). `make_catalogue()` (`tests/hub/catalogue_config.py`)
has no `status-10` / `status-99f`, so the test module builds the real catalogue
once: `REAL = catalogue_from_config(load_labels_config(get_labels_config_path()))`
(`catalogue_from_config` from `mcp_coder.hub.core.labels`; the other two from
`mcp_coder.config.label_config` — the same labels `_label_names()` reads, so
names and ids match). The `StatusInfo` of `pr_created` / `merge_failed` is
looked up in `REAL` by `internal_id`.
A helper builds a row with `status` = that `StatusInfo` of
`status-10:pr-created` (or `status-99f:merge-failed`), `PR_CELL` = `PrCell(number=7, branch="1-x",
head_sha=SHA, base_branch="main", merge_ready=True)`, a `SessionCell` with
`no_launch=False`, and the matching issue labels. Patch `run_auto_merge`,
`finish_merge_outcome`, `update_issue_labels_in_cache` in the action module.

- `applies`: true for `pr_created` and `merge_failed`; false for each of:
  other status, `merge_ready=False`, no `PR_CELL`, `"pr_health"` in `stale`,
  `held=True`, `SESSION_CELL.no_launch=True`, no `SESSION_CELL`. True with
  `auto_merge=True` on the repo (not read).
- `MERGE.inline`, `MERGE.long_running`, `MERGE.busy_label == "merging…"`, `MERGE in ACTIONS`.
- confirm text `"Squash-merge PR #7 into main?"`.
- `run` with `HubOptions(no_launch=True)` → `ok=False`, `run_auto_merge` not called.
- `run_auto_merge` called with `(repo_url, "1-x", verified_sha=SHA)`.
- merged from `status-10` and from `status-99f`: `ok=True`; cache patched with
  the **actual** old label; replacement issue labels swapped; `memory` sets
  `refreshed_at`; `refresh == {"pr_health": False}`.
- `merge_failed` (fields with `Error`): finish core called, `ok=False`, message contains the error.
- each `pr_created` reason (`pr_changed`, `alerts_open`, `alert_check_failed`,
  `rate_limited` with and without reset, `dirty`, `behind`): `ok=False`, message
  as specified, finish core / cache **not** called, no `issues`/`memory`;
  `pr_changed` message contains "PR changed".
- `pr_created` from a `status-99f` row writes nothing.
- `update_issue_labels=False` (repo ref): finish core gets the flag; it returns
  `(0, False)` → no cache patch, no `issues`; `post_issue_comments=False` passed through.
- `run_auto_merge` raises `RuntimeError("boom")` → `ok=False`, message starts
  with `"merge error:"`, finish core not called.
- one log line per merge (caplog).
- Pool: with the engine fixture as in `tests/hub/core/test_engine_actions.py`,
  register `dataclasses.replace(MERGE, run=<Blocking run>)` plus a normal row
  action; while the merge blocks (synchronise with `threading.Event`), the
  normal action completes, and the merge ran on a `hub-action-long-` thread.

## Docs

Text edits only; keep each line's surrounding wording. Search for the quoted
strings first; if one is not found verbatim, edit the sentence that carries
the same meaning.

1. D-26: "honoured by F1 and F4" → "honoured by F1, F4 and F9 (Merge is hidden
   and refused under `--no-launch`)".
2. architecture.md: "F1 and F4 honour it" → "F1, F4 and F9 honour it".
3. data-model.md §5.2 step 3: "Clear the issue's `RowMemory.pending_label`" →
   "Set the issue's `RowMemory.refreshed_at` (clears F2's `pending_label`
   overlay)"; keep the rest of the sentence ("re-read the cache files …").
