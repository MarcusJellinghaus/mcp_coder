# Step 4 — Row contributor `interactive_session`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/assess/interactive_session.py`
- Modified: `src/mcp_coder/hub/core/assess/__init__.py` (append
  `InteractiveSessionContributor()` to `CONTRIBUTORS`)
- New tests: `tests/hub/core/assess/test_interactive_session.py`
- Modified test: `tests/hub/core/assess/test_next_action.py` (the
  `CONTRIBUTORS` name/order assertion gets `("interactive_session", 310)`)

## WHAT

```python
OpenMode = Literal["workspace", "launch", "intervention"]

@dataclass(frozen=True)
class SessionCell:  # pylint: disable=too-many-instance-attributes
    """What the session row actions read; the decisions are precomputed here."""
    folder: str | None          # the single session's folder
    git: str | None             # its assessment.git_status
    active: bool | None         # its assessment.verdict.active
    to_be_deleted: bool         # any session of the issue is in .to_be_deleted
    session_count: int          # incl. .to_be_deleted ones
    kind: str | None            # StatusRow.kind (SessionAction value or StatusRowKind)
    no_launch: bool
    capacity: LaunchCapacity | None
    open_mode: OpenMode | None
    can_delete: bool

SESSION_CELL: CellKey[SessionCell] = CellKey("interactive_session")

class InteractiveSessionContributor:
    name = "interactive_session"
    order = 310

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...

def _open_mode(...) -> OpenMode | None  # pure helper, table-tested through contribute
```

## HOW

- Reads `SESSIONS`, `SESSIONS_SUMMARY` (`..sources.sessions`), `LAUNCH_OUTCOMES`,
  `LAUNCH_CAPACITY` (`..cycles.interactive_launch`), `ctx.status_rows`,
  `draft.category` (set by `status`/100), `ctx.options.no_launch`.
- "Toggle on for this repo" reuses H1a's
  `cycle_repos("interactive", ctx.repos, ctx.settings, ctx.options)`. That
  already covers `--no-launch`, the global toggle, Show and the per-repo toggle,
  so there is no second copy of the D-28 rule.
- Runs for context rows too: the actions must work in every scope.
- Does not change `next_action` or attention (that is `next_action`/300's job).

## ALGORITHM

```
fact = facts.get(SESSIONS); parts = fact.value or () if fact else (); summary = ctx.global_facts.get(SESSIONS_SUMMARY)
known = summary is not None and summary.error is None and (fact is None or fact.error is None)
tbd = any(p.to_be_deleted for p in parts); single = parts[0] if len(parts) == 1 and not tbd else None
row = ctx.status_rows.get(facts.key); kind = row.kind if row else None; issue_open = facts.issue.value["state"] == "open"
open_mode = None if (no_launch or not known or tbd or len(parts) >= 2) else
            ("workspace" if single.assessment.verdict.active else None) if single else
            None if not issue_open else "launch" if kind in ("create", "create_untrusted") else
            None if draft.category == "bot_busy" else "intervention"
can_delete = not no_launch and known and single is not None and not single.assessment.verdict.active
```

Why-lines (only when `facts.repo.name in cycle_repos(...)`):

- `open_mode == "launch"` and (`capacity is None` or
  `capacity.current < capacity.max_sessions`) → `"launches next cycle"`.
- For each outcome in `facts.get(LAUNCH_OUTCOMES)` with `kind == "skipped"` →
  `f"skipped: {o.reason}"`.

`capacity` = `ctx.global_facts.get(LAUNCH_CAPACITY).value`, or `None` when absent.

## DATA

`draft.set_cell(SESSION_CELL, SessionCell(...))` on every row; `draft.why`
extended as above.

## Tests (write first; table-driven with `make_row_facts`, `make_context`, `make_session`, `make_assessment`)

- No session, `create` / `create_untrusted` status row → `open_mode == "launch"`,
  `can_delete is False`.
- No session, other or no status row, open issue → `"intervention"`; with
  `draft.category = "bot_busy"` → `None`; closed issue → `None`.
- One active session → `"workspace"`, `can_delete False`. One inactive session →
  `open_mode None`, `can_delete True`, `folder` / `git` filled.
- Two sessions, or one `.to_be_deleted` → `open_mode None`, `can_delete False`,
  `session_count` counts both.
- `--no-launch` (`HubOptions(no_launch=True)`) → `None` / `False`,
  `no_launch True`.
- `SESSIONS_SUMMARY` missing or errored, or the row's `SESSIONS` fact errored →
  `None` / `False`.
- "launches next cycle":
  - present with toggles on (settings `launch.interactive`,
    `repos.<name>.interactive` true) and capacity below max or unknown;
  - absent at capacity, with the toggle off (global or repo), and under
    `--no-launch`.
- "skipped: <reason>" from a `LAUNCH_OUTCOMES` part with the toggle on; absent
  after toggle off (stale facts stay, but nothing is shown).
- `CONTRIBUTORS` order: `status` 100, `next_action` 300, `interactive_session` 310.
