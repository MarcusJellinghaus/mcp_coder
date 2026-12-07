# Step 4 — `PR_CELL` contributor

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Step 3 must be done (`PR` in `hub/core/sources/pr_health.py`); if not,
> write one line to `pr_info/.blocked.txt` and stop. TDD: write
> `tests/hub/core/assess/test_pr_cell.py` first (table-driven). Run pylint,
> mypy, ruff, lint-imports, tach, vulture and the fast pytest run; all must
> pass. Format with `run_format_code`. One commit:
> "feat(hub): add PR cell contributor".

## WHERE

- new `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/assess/__init__.py` (register)
- new `tests/hub/core/assess/test_pr_cell.py`
- `tests/hub/core/assess/test_next_action.py::test_contributor_spec`

## WHAT

```python
@dataclass(frozen=True)
class PrFlag:
    text: str        # "merge conflict"
    source: str      # tooltip: where it comes from

@dataclass(frozen=True)
class PrCell:
    number: int | None = None
    url: str | None = None
    branch: str | None = None
    head_sha: str | None = None
    base_branch: str | None = None
    draft: bool | None = None
    flags: tuple[PrFlag, ...] = ()
    merge_ready: bool = False

PR_CELL: CellKey[PrCell] = CellKey("pr")

def is_held(facts: RowFacts, ctx: AssessContext) -> bool:
    """ignore_reason(issue, ctx.labels.ignore_labels) is not None (check_pr_health's rule)."""

def merge_ready(health: PrHealth, held: bool) -> bool: ...
def health_flags(health: PrHealth, auto_merge: bool) -> list[PrFlag]: ...

class PrCellContributor:
    name = "pr_cell"
    order = 110
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

## HOW

- Reads the resolved status from `draft.status` (never `IssueData.labels`)
  and `facts.get(PR)`; `facts.repo.auto_merge`, `facts.repo.repo_url`.
- URL: `f"{RepoIdentifier.from_repo_url(facts.repo.repo_url).https_url}/pull/{n}"`.
- `is_held` uses `ignore_reason` from `mcp_coder.workflow_utils.issue_helpers`;
  step 5 imports it from here.
- Register: `CONTRIBUTORS = [StatusContributor(), PrCellContributor(), NextActionContributor()]`.
- Runs on context rows too (no `draft.context` check).

Flags, in this order (text — source):

| Flag | Condition | Source text |
|---|---|---|
| merge conflict | `health.merge_conflict` | `GitHub mergeable_state: dirty` |
| CI failing | `health.ci_failed` | `latest CI run: <ci_conclusion>` |
| CI running | `health.ci_running` (PR only) | `latest CI run not completed` |
| code-scanning alerts | `alerts_final and alerts` | `<n> open code-scanning alert(s)` |
| review feedback | `trusted_feedback is True` | `trusted unresolved threads, changes requested or new comments` |
| untrusted feedback | `untrusted_logins` | `from @a, @b — review manually` |
| untrusted PR author | `author_trusted is False` | `@<pr_author>: alerts and review comments not checked` |
| approved | `approved is True` | `approved by a trusted reviewer` |
| auto-merge | `facts.repo.auto_merge` and a PR | `auto_merge in this machine's config.toml` |
| merge failed | status `merge_failed` | `label status-99f:merge-failed` |
| merged | status `merged` | `label status-99:merged` |

## ALGORITHM

```
status_id = draft.status.internal_id if draft.status else None
label_flags = [merge failed / merged flags from status_id]
fact = facts.get(PR); health = fact.value if fact else None
if health is None: set PrCell(flags=label_flags) if label_flags; return
if health.branch_status in ("not_found", "ambiguous"): draft.why.append(f"no PR: branch {health.branch_status}")
if health.pr_number is None: flags = [CI failing] if health.ci_failed else []; set PrCell(branch, flags + label_flags) if any; return
set PrCell(number, url, branch, head_sha, base_branch, draft, health_flags(...) + label_flags, merge_ready(health, is_held(...)))
```

`merge_ready` (data-model §4.6): `ci_status == "completed" and ci_conclusion
== "success" and merge_conflict is False and not draft and mergeable_state
not in ("behind", "blocked") and alerts_final is True and not alerts and
trusted_feedback is False and not held`.

## DATA

- `draft.cells["pr"] = PrCell(...)`; rows outside the PR range without
  merged / merge-failed status get no cell.

## Tests (`tests/hub/core/assess/test_pr_cell.py`)

Build a local catalogue (`catalogue_from_config`) with `pr_created`,
`merge_conflict`, `merged`, `merge_failed`, an ignore label `blocked`; run
`assess_row` with `[StatusContributor(), PrCellContributor()]`.

- Each flag row of the table (parametrised), with its source text.
- All `PrCell` fields set from a full `PrHealth` (number, url
  `https://github.com/owner/repo/pull/518`, branch, head_sha, base_branch, draft).
- No PR, CI failing → cell without number, one "CI failing" flag; no PR, CI
  green → no cell.
- `branch_status` `ambiguous` → why line "no PR: branch ambiguous", no cell.
- `status-99:merged` without PR fact → cell with flag "merged", no number.
- `merge_ready` table: all green → True; each failing condition (conflict,
  CI running, draft, behind, blocked, alerts not final, alerts present,
  trusted feedback, feedback None, held) → False.
- `test_contributor_spec` lists `("pr_cell", 110)` between status and next_action.
