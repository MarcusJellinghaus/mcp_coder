# Step 7 — Global action `security_alerts_dialog` and the dialog rows

## LLM prompt
Read `pr_info/steps/summary.md` (section "Hub", global action) and this file. Implement
step 7 only: the Qt-free global action that builds the Security alerts dialog payload from
the snapshot's `REPO_ALERTS` fact, with pure row building. Register it in `ACTIONS` after
`EXTRA_LABELS_DIALOG`. No UI yet. Tests first. One commit.

## WHERE
- `src/mcp_coder/hub/core/actions/security_alerts.py` (new)
- `src/mcp_coder/hub/core/sources/repo_alerts.py` — add
  `ACTION_ID = "security_alerts_dialog"` (the action id lives here, not in the actions
  module: see "Import direction" below)
- `src/mcp_coder/hub/core/actions/__init__.py` — insert `SECURITY_ALERTS_DIALOG` directly
  after `EXTRA_LABELS_DIALOG` (`test_kept_merged` asserts `ACTIONS[-2] is HISTORY`;
  `test_extra_labels` asserts `EXTRA_LABELS_DIALOG` follows `ADD_FAVOURITE_DIALOG`)
- `tests/hub/core/actions/test_security_alerts.py` (new)

## WHAT
```python
from ..sources.repo_alerts import ACTION_ID, REPO_ALERTS, RepoAlertsEntry
_TAB_PATHS = {"dependabot": "dependabot", "secret_scanning": "secret-scanning",
              "code_scanning": "code-scanning"}

@dataclass(frozen=True)
class AlertRow:
    repo: str          # "<repo> (checked HH:MM)"
    kind: str          # KIND_NAMES value, "" for a repo-level row
    severity: str      # GitHub's string, "" when none
    title: str
    url: str           # "" when no link
    tooltip: str       # includes the URL when set

@dataclass(frozen=True)
class SecurityAlertsPayload:
    rows: tuple[AlertRow, ...]
    refresh_error: str | None     # Fact.error of REPO_ALERTS

def repo_rows(name: str, https_url: str, entry: RepoAlertsEntry) -> list[AlertRow]
def security_alerts_payload(snapshot: HubSnapshot, registry: RepoRegistry) -> SecurityAlertsPayload
def _security_alerts_dialog(ctx: ActionContext, row: RowView | None) -> ActionResult

SECURITY_ALERTS_DIALOG = Action(id=ACTION_ID, label="Security alerts…", order=66,
                                scope="global", applies=_always, run=_security_alerts_dialog)
```

## HOW
- Wired like `actions/extra_labels.py`: `applies=_always` from `.menu`; `order` 66 or
  another unused value between `EXTRA_LABELS_DIALOG` (65) and the next global action.
- Reads only `ctx.snapshot.global_facts.get(REPO_ALERTS)`; no GitHub call. Shown repos =
  `ctx.snapshot.repos` keys (publish lists only repos with `show` on).
- Security-tab base: `RepoIdentifier.from_repo_url(ref.repo_url).https_url` (ref from
  `ctx.registry.by_name`) + `/security/<tab>`.
- `checked HH:MM` from `parse_fetched_at(alerts["fetched_at"])` and `footer.base.hhmm`.
- Works with no alerts and without a fact (empty rows) — the menu entry always opens.
- Import direction: `actions/security_alerts.py` → `sources/repo_alerts.py` (for
  `ACTION_ID`, `REPO_ALERTS`, `RepoAlertsEntry`) and → `footer/base.py` (`hhmm`). The
  `footer` package never imports `actions` (step 8 imports `ACTION_ID` from
  `sources/repo_alerts.py`), so loading `actions` first (as `engine.py` / `app.py` do) cannot
  hit a half-loaded `actions.security_alerts`.

## ALGORITHM
```
repo_rows(name, base, entry):
    if entry.error: row(title=f"refresh failed: {entry.error}")
    if entry.alerts is None: return rows
    for kind in KINDS: k = alerts[kind]
        if k["unavailable"]: row(kind, title=f"not readable: {k['unavailable']}"); continue
        rows += row(kind, item.severity or "", item.title, item.url) for item in k["items"]
        if k["count"] > len(k["items"]): n = count - len(items) (+ "+" if truncated)
            row(kind, title=f"+{n} more", url=f"{base}/security/{_TAB_PATHS[kind]}")
```

## DATA
`ActionResult(ok=True, payload=SecurityAlertsPayload(...))`.

## Tests (write first)
- Kind with 8 alerts, 5 items → 5 item rows + `+3 more` with the Security-tab URL.
- Truncated kind → `+95+ more`.
- Unavailable kind → one `not readable: <reason>` row; no false 0.
- Repo with zero alerts and Dependabot off → `not readable` row only.
- Entry with `error` keeps its alert rows plus a `refresh failed: <error>` row.
- Repo text carries its own `checked HH:MM`; hidden repos (not in `snapshot.repos`) absent.
- No fact → ok result with empty rows; `refresh_error` = `Fact.error`.
- `ACTIONS` order: `SECURITY_ALERTS_DIALOG` right after `EXTRA_LABELS_DIALOG`.
