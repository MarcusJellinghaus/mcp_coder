# Step 8 — Footer segment `repo_alerts` and the legend's Footer section

## LLM prompt
Read `pr_info/steps/summary.md` (section "Hub") and this file. Implement step 8 only:
the footer segment `🛡 N alerts in M repos` (clickable, action `security_alerts_dialog`)
and the legend's "Footer" section. Tests first. One commit.

## WHERE
- `src/mcp_coder/hub/core/footer/repo_alerts.py` (new)
- `src/mcp_coder/hub/core/footer/__init__.py` — insert `REPO_ALERTS_SEGMENT` after
  `KEPT_MERGED_SEGMENT`
- `src/mcp_coder/hub/ui/legend.py` — `_footer_html(dark)` between the attention / Jenkins
  table and `_statuses_html(dark)`
- `tests/hub/core/footer/test_repo_alerts.py` (new)
- `tests/hub/core/footer/test_basic.py` — `test_segments_registered_in_order`,
  `test_segment_orders_are_distinct_and_zones_as_listed`
- `tests/hub/ui/test_legend.py`
- Docs: `docs/hub/data-inventory/snapshot-footer.md`

## WHAT
```python
MAX_TOOLTIP_REPOS = 10
def render_repo_alerts(snapshot: HubSnapshot) -> FooterItem | None
REPO_ALERTS_SEGMENT = FooterSegment("repo_alerts", 33, render_repo_alerts, "left",
                                    action=ACTION_ID)

# ui/legend.py
FOOTER_HEADING = "<h3>Footer</h3>"
def _footer_html(dark: bool) -> str
```

## HOW
- Uses `summarize`, `alerts_line`, `unreadable_line`, `parse_fetched_at` (step 3),
  `REPO_ALERTS` (step 5), `ACTION_ID` (added to `sources/repo_alerts.py` in step 7),
  `hhmm` (`footer/base.py`).
- Import direction: `footer/repo_alerts.py` → `sources/repo_alerts.py` (`ACTION_ID`,
  `REPO_ALERTS`) only; it never imports from the `actions` package. `actions/security_alerts.py`
  imports `footer/base.py`, so a `footer` → `actions` import would form a cycle (ImportError
  when `actions` loads first, as from `engine.py`).
- Colour and severity text come from `severity_counts` only (via `AlertsSummary`).
- Legend swatches via `_swatch(ATTENTION_LEVELS[...].tint, dark)` and `_row(...)`; the
  Footer section text sits before `SYMBOLS_HEADING`, so the #1822 glyph rules do not
  apply; Statuses → Symbols stays last.

## ALGORITHM
```
fact = snapshot.global_facts.get(REPO_ALERTS); None/empty → return None
repos = [(name, summarize(e.alerts), e.alerts["fetched_at"]) for name, e in fact.value
         if name in snapshot.repos and e.alerts is not None]
with_alerts = [r for r in repos if r.total]; none → return None (even if unreadable)
text = f"🛡 {total}{'+' if any truncated} alerts in {M} repo(s)"; RED if any red else YELLOW
lines = sorted(repos with alerts or unreadable, key=(not red, worst_rank, -total))
        → "name: alerts_line[; unreadable_line]"; first 10, then "+ K more repos"
add f"checked {hhmm(oldest fetched_at)}", "click for the list"
```

## DATA
`FooterItem(text, tooltip, attention)`; `id`, `zone`, `action` are copied by publish.
Text examples: `🛡 3 alerts in 1 repo`, `🛡 100+ alerts in 2 repos`.

## Tests (write first)
- Dependabot alerts with a `high` count → RED, tooltip line `repo: 2 Dependabot (1 high)`.
- Only `medium` → YELLOW; code-scanning `note` only → YELLOW.
- 6th alert `high`, first 5 lower (items) → RED and `(1 high)`.
- Any secret-scanning alert → RED.
- No alerts → `None`; zero alerts plus an unreadable kind → `None`.
- Alerts plus an unreadable kind → tooltip note, colour unchanged by it.
- Truncated kind → `100+` in text total.
- 12 repos with alerts → 10 lines + `+ 2 more repos`; worst repo first.
- `checked HH:MM` uses the oldest `fetched_at`; last line `click for the list`.
- Hidden repo (not in `snapshot.repos`) ignored.
- Segment registered after `kept_merged`, order 33, left zone, action `security_alerts_dialog`.
- Legend: Footer heading appears after the Jenkins rows and before `STATUSES_HEADING`;
  `SYMBOLS_HEADING` stays last; swatches differ for dark.
