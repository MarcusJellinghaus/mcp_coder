# Step 10 — List mode (`--issues`)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_10.md`. Implement only this step, test first: write the scenario tests of the contract section "List (issues)" of `docs/hub/watch-contract.md` (WC-63 and WC-70 are already covered by step 8), then extend the watch package. Mode `issues` uses the same code path as mode `issue`; add only the switches it needs. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/step.py`, `labels.py`, `builds.py`, `lines.py` (extend)
- `tests/hub/core/watch/test_scenarios_issues.py` (new)

## WHAT

No new public functions; mode switches inside `Watch`:

```python
def _named(self) -> bool            # new: modes issues / epic: entry prefixes and names in results
# _listed() from step 9 (mode all) is extended to mode issues: "; listed HH:MM:SS" once a Jenkins snapshot ran
```

## HOW

- Info lines start with the entry name (`43 label: …`, `owner/repo#12 next: …`); results name their entries comma-separated as passed; `heartbeat`, `idle`, `jenkins-error` name none; a stuck reason comes before `; listed`.
- The watch ends at the first entry's result; several failing builds of one snapshot give one `RESULT: problem <entries>` with each entry once (WC-50).
- Each entry has its own timers and label state (WC-54); a waiting pickup entry does not hold `idle`, a `status-10` entry does and never times out in this mode (`IDLE_MINUTES` is mode `issue` only; WC-55, WC-60).
- PR results from `WHOSE_TURN.pr_reason`: `your-turn <entry> status-10:pr-created (no open PR)` / `(PR lookup ambiguous)`; a closed issue wins over a PR reason; no PR result while the entry's build runs (WC-52, WC-53).
- Repo errors (`snapshot.repos[name].error`): `GitHub check failed: <section>: <error>; watching the builds only` once; that repo's entries' label results and the not-in-cache check wait for its next successful read; its labels do not hold `idle` (WC-66).
- Not in the issue cache (exit 2) only for a repo whose `last_fetched` is set and `error` is `None` (WC-64, WC-65).
- Builds that map to no entry print nothing (WC-67).

## ALGORITHM

```
results = [r for entry in entries for r in entry_results(entry)]   # same per-entry rules as mode issue
if results: pick the first result name in contract priority (problem > stalled > heartbeat > stuck > label results)
            and name every entry with that result in this step
line = stamped(now, "RESULT: " + result_text(name, entries, detail) + listed(last_listed))
return StepOutput(lines + [line], exit_code=0)
```

## DATA

- `<entries>` in `watching` and `RESULT:` lines: `Entry.name` as passed, comma-separated, in command-line order.

## Tests (write first)

`test_scenarios_issues.py`: WC-49 … WC-62, WC-64 … WC-69 (WC-69: the engine-side lines for the already resolved entries), each asserting the normalised lines and exit code of its contract row.
