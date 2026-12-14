# Step 5 — DEBUG timing per `build_snapshot` run

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`
> (this file) only. Write the test first, then the code, then make the
> project's checks pass. One commit for this step.

## WHERE

- `src/mcp_coder/hub/core/engine_publish.py` (`EnginePublish._publish`)
- `docs/hub/architecture.md` (rule U7)
- Test: `tests/hub/core/test_engine_footer_only.py`

## WHAT

```python
BUILD_MESSAGE = "build_snapshot %.0f ms wall, %.0f ms CPU, %d issues"
"""DEBUG line per full build; the issue count is what its cost scales with."""
```

## HOW

- Time only the `build_snapshot(inputs, self._registries)` call in the
  full-build branch of `_publish` (it runs on the `hub-publish` worker);
  footer-only publishes log nothing.
- CPU is the worker's own (`time.thread_time()`); wall minus CPU shows waiting
  for the GIL.
- Issue count: `len(inputs.state.issues)` — all cached issues, which the build
  cost scales with (issue: ≈ 330 ms at 2,000).
- `import time` at module top; no new helper.

## ALGORITHM

```text
wall, cpu = time.perf_counter(), time.thread_time()
snapshot, first_seen = build_snapshot(inputs, self._registries)
logger.debug(BUILD_MESSAGE, (perf_counter() - wall) * 1000,
             (thread_time() - cpu) * 1000, len(inputs.state.issues))
```

## DATA

One DEBUG record per full build on `mcp_coder.hub.core.engine_publish`.

## Tests (write first)

In `tests/hub/core/test_engine_footer_only.py`, with the existing engine
fixtures:

- With `caplog.at_level(logging.DEBUG, logger="mcp_coder.hub.core.engine_publish")`,
  a full publish with N cached issues logs one record matching
  `build_snapshot \d+ ms wall, \d+ ms CPU, N issues`.
- A footer-only publish logs no `build_snapshot` record.

## Docs

`docs/hub/architecture.md`, rule U7: add "At DEBUG, `EnginePublish._publish`
logs wall and CPU time of every `build_snapshot` run with the cached issue
count."
