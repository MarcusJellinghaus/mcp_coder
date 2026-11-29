# Step 18: Coordinator — skipped issues and PR-health untrusted lines at WARNING

## LLM prompt

Read `pr_info/steps/summary.md` (section "WARNING means an operator should
act"), then implement `pr_info/steps/step_18.md`. Tests first, then the code.
Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/commands.py` (`finally` block of the dispatch loop)
- `src/mcp_coder/workflows/pr_health/checks.py` (`_check_review_comments`, `check_pr_health` docstring)
- Tests: `tests/cli/commands/coordinator/test_commands_trust_gate.py`,
  `tests/workflows/pr_health/` (existing modules or a new `test_output_lines.py`)

## HOW

Skipped issues: keep `skipped: dict[str, list[tuple[int, BodyTrustResult]]]`;
in the `finally` block log one WARNING per repo and non-trusted status (still
in the `finally`, so also on fail-fast and rate-limit exits):

- `BodyTrust.UNTRUSTED`:
  `"Skipped %d issue(s) in %s with untrusted body (review the body, then edit it as the token user, allowlist the author or remove the label): %s"`
- `BodyTrust.LOOKUP_FAILED`:
  `"Skipped %d issue(s) in %s: body trust lookup failed (check the token and GitHub, or edit the body as the token user): %s"`

Each lists `#<number> (<reason>)` joined by `", "`.

PR-health `_check_review_comments`: both `logger.log(OUTPUT, …)` lines →
`logger.warning(…)`, same text (`untrusted PR author @X — review comments and
alerts not checked`, `untrusted PR feedback from @a, @b — review manually`).
Docstring: "produce at most one OUTPUT line" → "at most one WARNING line".
`check_pr_health` docstring: `repo_name: … used only in the OUTPUT line` →
"used only in the log lines". Other PR-health lines unchanged.

## ALGORITHM

```
for repo_name, items in skipped.items():
    for status, template in ((UNTRUSTED, T_UNTRUSTED), (LOOKUP_FAILED, T_LOOKUP)):
        hits = [(n, t) for n, t in items if t.status is status]
        if hits: logger.warning(template, len(hits), repo_name, ", ".join(f"#{n} ({t.reason})" for n, t in hits))
```

## DATA

None.

## Tests

- One repo with one UNTRUSTED and one LOOKUP_FAILED issue → two WARNING records
  with their own wording; the LOOKUP_FAILED one carries its reason
  (e.g. `GraphQL error`).
- A second run with the same issues logs the same WARNINGs again.
- A fail-fast exit after a skip still logs the WARNING.
- PR-health: untrusted author → WARNING; untrusted feedback only → WARNING.

Update existing tests asserting the old INFO `Skipped … untrusted body` line or
the OUTPUT PR-health lines.
