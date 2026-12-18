# Step 3 — Shim exports and the shared repo-alerts summary

## LLM prompt
Read `pr_info/steps/summary.md` (sections "Shared layer" and "mcp-workspace shim") and
this file. Implement step 3 only: re-export the repo-alerts API through the shim and add
the pure summary module, tests first. One commit.

## Precondition
`mcp_workspace.github_operations.caching.repo_alerts` must exist and `RepoAlertKind` must
have `severity_counts`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/mcp_workspace_github.py` — import from
  `mcp_workspace.github_operations.caching.repo_alerts`: `RepoAlertItem`, `RepoAlertKind`,
  `RepoAlerts`, `get_repo_alerts`; add them to `__all__` (comment: "Caching: repo security
  alerts (caching/__init__.py is import-free)").
- `src/mcp_coder/workflows/pr_health/repo_alerts.py` (new)
- `tests/workflows/pr_health/test_repo_alerts.py` (new)

## WHAT
```python
KINDS: tuple[str, ...] = ("dependabot", "secret_scanning", "code_scanning")
KIND_NAMES: dict[str, str] = {"dependabot": "Dependabot", "secret_scanning": "secret",
                              "code_scanning": "code scanning"}
SEVERITY_ORDER: tuple[str, ...] = ("critical", "high", "medium", "moderate", "low",
                                   "error", "warning", "note", "none")

def severity_rank(severity: str | None) -> int  # index in SEVERITY_ORDER, else len()

@dataclass(frozen=True)
class KindSummary:
    kind: str
    count: int
    truncated: bool
    severity_counts: Mapping[str, int]
    unavailable: str | None
    @property
    def count_text(self) -> str        # "100+" when truncated, else str(count)

@dataclass(frozen=True)
class AlertsSummary:
    kinds: tuple[KindSummary, ...]
    total: int                       # sum of readable counts
    truncated: bool                  # any kind truncated
    red: bool
    worst_rank: int                  # 0 for secret alerts; len(SEVERITY_ORDER) if none
    unreadable: Mapping[str, str]    # kind -> reason
    signature: str
    @property
    def total_text(self) -> str      # f"{total}+" when truncated, else str(total)

def summarize(alerts: RepoAlerts) -> AlertsSummary
def alerts_line(summary: AlertsSummary) -> str
    # "2 Dependabot (1 high), 1 secret"; kinds with count 0 left out
def unreadable_line(summary: AlertsSummary) -> str
    # "not readable: secret (403: ...)"; "" when all readable
def parse_fetched_at(text: str) -> datetime | None   # None on ValueError
```

## HOW
Pure module: no GitHub call, no logging. Imports the types from
`...mcp_workspace_github`. Severity keys are GitHub's strings, unnormalised; only
`severity_counts` is used, never `items`.

## ALGORITHM
```
for kind in KINDS: k = alerts[kind]; KindSummary(kind, k["count"], k["truncated"],
    k.get("severity_counts") or {}, k["unavailable"])
red = any(sc.get("critical") or sc.get("high")) or secret_scanning.count > 0
worst_rank = 0 if secret count > 0 else min(severity_rank(s) for s, n in counts if n > 0)
unreadable = {kind: reason for kinds with unavailable}
signature = json.dumps([[kind, count, truncated, dict(sorted(sc.items())), unavailable is None]
                        for each kind])       # no fetched_at, no items
```

## DATA
Severity text per kind lists `severity_counts` sorted by `severity_rank`, e.g.
`3 code scanning (2 medium, 1 note)`; secret scanning has no severity part. A truncated
kind shows `100+ Dependabot`.

## Tests (write first)
- 6th Dependabot alert `high`, items hold only lower ones → `red`, line has `(1 high)`.
- Only `medium` → not red; code-scanning `note` / `warning` / `error` → not red.
- Secret scanning count 1 → red, worst_rank 0, line `1 secret`.
- Truncated kind → `count_text == "100+"`, `total_text` ends with `+`.
- Unavailable kind → in `unreadable`, count not added, never shown as `0`.
- Signature ignores `fetched_at` and `items`; changes with counts, severity counts,
  truncation and readability.
- `severity_rank` of unknown / `None` sorts last.
