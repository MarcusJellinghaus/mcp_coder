# Summary — #1807 fix(hub): Jenkins footer shows busy(/capacity); "all busy" from capacity

## Problem

`computer/api/json?tree=busyExecutors,totalExecutors` counts every online node of
the Jenkins server, built-in node included (e.g. 7 = master 2 + agents 5). The
built-in node never runs the executor job, so:

- the footer `Jenkins 0/7 busy` is misleading;
- "all busy" (`busy >= total > 0`) is never reached in practice, so the wait
  reason and the launch bot's "started nothing … nothing running or queued"
  warning never see busy executors.

## Goal

- Footer: `Jenkins: <busy> busy · queue <n>`, or `Jenkins: <busy>/<capacity> busy · queue <n>`
  when `coordinator.executor_capacity` is set. The server total moves to the tooltip.
- "All busy": `busy >= capacity` when capacity is set, else unchanged (`busy >= total > 0`).
- Wait reason: `executors busy {busy}/{capacity}` when set, else `{busy}/{total}`.

## Architectural / design changes

- **One limit, one rule.** `_all_busy` in `jenkins_operations/label_mismatch.py`
  stays the single place that decides "all busy". It gains a `capacity` keyword
  and compares against one limit:
  `limit = capacity if capacity is not None else total`; `busy >= limit > 0`.
  Capacity is always > 0 when set (the config reader turns ≤ 0 into `None`), so
  this equals `busy >= capacity` with capacity set and today's rule without.
- **Capacity plumbing, no new types.** `MismatchFacts` gains
  `capacity: int | None = None` (last field, defaulted). `executors_idle` and
  `_wait_reason` take a `capacity=None` keyword. `ExecutorSummary` stays exactly
  what Jenkins reported; nothing rewrites `total`.
- **Callers pass `JenkinsExecutors.capacity`** (already filled by the `jenkins`
  source): `mismatch_facts` (hub row wait reason) and `LaunchBotCycle._waiting_warning`.
  `jenkins_tools/watch_stuck.py` (`executors=None`) is untouched; the default keeps it working.
- **Footer** shows `busy` or `busy/capacity`; the tooltip's first line becomes
  the server total (`Server: <busy>/<total> executors on online nodes, built-in node included.`).
  The footer gets no "all busy" state or colour of its own: it shows the same
  `busy/capacity` the rule compares.
- Known, accepted limits (documented): `busy` counts the whole server, so
  `busy > capacity` (e.g. `6/5`) can show; with agents offline, capacity can exceed
  the online total and "all busy" may be unreachable again.

## Files

Modified — source:
- `src/mcp_coder/jenkins_operations/label_mismatch.py` (step 1)
- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py` (step 1)
- `src/mcp_coder/hub/core/cycles/launch_bot.py` (step 1)
- `src/mcp_coder/hub/core/footer/jenkins.py` (step 2)

Modified — tests:
- `tests/jenkins_operations/test_label_mismatch.py` (step 1)
- `tests/hub/core/assess/test_jenkins_mismatch.py` (step 1)
- `tests/hub/core/cycles/test_launch_bot_warning.py` (step 1)
- `tests/hub/core/footer/test_jenkins.py` (step 2)

Modified — docs:
- `docs/configuration/config.md` (step 1)
- `docs/hub/data-inventory/snapshot-footer.md` (step 1: bot-summary "idle executors" line; step 2: executors segment line)
- `docs/hub/data-model.md` (step 2: footer format at the footer-segments paragraph)

Created: none (besides these plan files).

## Steps

1. "All busy" from capacity: rule, wait-reason text, both callers, config docs.
2. Footer text and tooltip, footer docs.
