# review-implementation review log 1

## Round 1 — 2026-12-18

**Findings**:

src/mcp_coder/hub/ui/security_alerts_dialog.py:126 — medium — When a dialog Refresh ends in `RefreshOutcome.ERROR` and `payload.refresh_error` is empty, the `else` branch clears the status to `""`, so the failure is silent. This happens when the source has never published a fact: `EngineState.mark_error` only sets errors on facts that already exist. A typical case is a rate-limited first read, which the engine reports as ERROR rather than PAUSED. The "refreshing…" label disappears, the table stays empty and no "refresh failed: …" is shown, which goes against issue #1923. Fix: when the outcome is ERROR, show a "refresh failed" status even without a `Fact.error`, and add a test for that path (the current tests cover only PAUSED and a fact that carries an error).

src/mcp_coder/hub/core/actions/security_alerts.py:141 — low — When `REPO_ALERTS` has no fact yet (start not read yet or rate-limited), the payload has no rows and no `refresh_error`. View → Security alerts… then opens an empty table with no note that the alerts have not been read yet. Users cannot tell "no data" from "no alerts".

**Decisions**:

tasks

- In src/mcp_coder/hub/ui/security_alerts_dialog.py (~line 126): when the refresh outcome is RefreshOutcome.ERROR, always show a 'refresh failed' status. Use 'refresh failed: <error>' when payload.refresh_error is set, and plain 'refresh failed' when it is empty. Never clear the status to an empty string on ERROR. Add a test for an ERROR outcome where no fact exists, so refresh_error is empty, and assert that the 'refresh failed' status is shown.
- In src/mcp_coder/hub/core/actions/security_alerts.py (~line 141): when REPO_ALERTS has no fact yet, mark the payload as 'not read yet', for example with a flag or a status note. Make the dialog show a note such as 'alerts not read yet' instead of a bare empty table, so users can tell it apart from 'no alerts'. Add tests for the action payload and for the dialog rendering in this case.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-18

**Findings**:

src/mcp_coder/hub/core/sources/repo_alerts.py:93 — low — A start-up read where every repo fails with a non-rate-limit error (e.g. network down when the hub starts) still sets `_entries`. Plain F5 then never retries, and the footer stays hidden because no alerts are held, so the user sees no sign of it. The issue says F5 should retry "until one read succeeds". The plan chose this behaviour on purpose (KISS decision). A minimal fix would be to treat repos with `alerts is None` as not yet read on non-full polls.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/repo_alerts.py (~line 93): on a poll that is not a full read, also re-read any repo whose entry has alerts set to None (its read failed). This way plain F5 keeps retrying failed repos until one read succeeds, as issue #1923 requires. Add a test: the start-up read fails for every repo with a non-rate-limit error, the next non-full poll retries those repos, and once a read succeeds the alerts are filled in.

**Changes**:

applied
applied

## Round 3 — 2026-12-18

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
