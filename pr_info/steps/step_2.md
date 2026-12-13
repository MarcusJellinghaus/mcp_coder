# Step 2 — Footer text and tooltip

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`
(issue #1807). Tests first, then the code. Footer text only: no new "all busy"
state or colour in the footer. One commit.

## WHERE

- `src/mcp_coder/hub/core/footer/jenkins.py` (`render_executors`)
- `tests/hub/core/footer/test_jenkins.py`
- `docs/hub/data-inventory/snapshot-footer.md` (executors-segment bullet)
- `docs/hub/data-model.md` (footer-segments paragraph, `executors` 45 entry)

## Tests first

`tests/hub/core/footer/test_jenkins.py`:
- Replace the constant `EXECUTORS_LINE` with
  `def _server_line(busy: int, total: int) -> str` returning
  `f"Server: {busy}/{total} executors on online nodes, built-in node included."`.
- `test_executors_without_waiting_build_or_queue`: text `"Jenkins: 2 busy · queue 0"`,
  tooltip `_server_line(2, 4)` + queue line.
- `test_executors_with_waiting_build_queue_and_cpu`: text `"Jenkins: 4 busy · queue 3"`,
  first tooltip line `_server_line(4, 4)`, rest unchanged.
- `test_executors_with_capacity`: busy above capacity —
  `_executors(busy=6, total=7, capacity=5)` → text `"Jenkins: 6/5 busy · queue 0"`,
  tooltip `[_server_line(6, 7), _queue_line(0), "Capacity: 5 builds at once (coordinator.executor_capacity in config.toml)."]`.
- New `test_executors_idle_with_capacity`: `_executors(busy=0, total=7, capacity=5)`
  → text `"Jenkins: 0/5 busy · queue 0"`, tooltip starts with `_server_line(0, 7)`.
- Not-configured / unreachable / hidden tests stay unchanged.

## WHAT / HOW

`render_executors(snapshot: HubSnapshot) -> FooterItem | None` — signature unchanged.

- First tooltip line: `f"Server: {summary.busy}/{summary.total} executors on online nodes, built-in node included."`
  (replaces the "Busy / total executors of the whole Jenkins server …" line).
- Remove the `cap = " · capacity N"` suffix; keep the `Capacity: …` tooltip line
  under `if capacity is not None`.
- Docstring `Returns:`: `Jenkins: <busy> busy · queue <n>`, or
  `Jenkins: <busy>/<capacity> busy · queue <n>` with capacity configured; the
  tooltip gives the server's busy / total executors (online nodes, built-in node
  included), the queue, the capacity, the waiting build and the CPU load.

## ALGORITHM

```
count = f"{busy}/{capacity}" if capacity is not None else f"{busy}"
lines = [server_line(busy, total), queue_line(queued)]
if capacity is not None: lines.append(capacity_line)
append waiting-build line, CPU line as today
return FooterItem(f"Jenkins: {count} busy · queue {queued}", "\n".join(lines), NONE)
```

## DATA

`FooterItem(text, tooltip, Attention.NONE)`, e.g.
`FooterItem("Jenkins: 0/5 busy · queue 0", "Server: 0/7 executors on online nodes, built-in node included.\nQueue: 0 items …\nCapacity: 5 builds at once …", Attention.NONE)`.
`busy` may exceed `capacity` (`6/5`); no clamping.

## Docs

- `docs/hub/data-inventory/snapshot-footer.md`, "Executors segment" bullet:
  `Jenkins: <busy> busy · queue <n>`; with `coordinator.executor_capacity`
  configured, `Jenkins: <busy>/<capacity> busy · queue <n>`. `busy` counts the
  whole server (built-in node included), so it can exceed the capacity. Tooltip:
  the server's busy / total executors (online nodes, built-in node included);
  the queue counts only items with build parameters; then the capacity (when
  configured), the waiting build and the CPU load.
- `docs/hub/data-model.md`, footer-segments paragraph: replace
  `` (`Jenkins <busy>/<total> busy · capacity <n> · queue <n>`, the capacity part only when configured) ``
  with
  `` (`Jenkins: <busy> busy · queue <n>`, `Jenkins: <busy>/<capacity> busy · queue <n>` with capacity configured; server busy / total in the tooltip) ``.
