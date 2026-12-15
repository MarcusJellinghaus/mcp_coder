# Step 1 — Offline agents: data and footer segment

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only. Write the tests first, then the code. One commit: tests, implementation and docs of this step.

## WHERE

- `src/mcp_coder/jenkins_operations/models.py`
- `src/mcp_coder/jenkins_operations/builds.py`
- `src/mcp_coder/jenkins_operations/client.py`
- `src/mcp_coder/hub/core/footer/jenkins.py`, `src/mcp_coder/hub/core/footer/__init__.py`
- Tests: `tests/jenkins_operations/test_builds.py`, `tests/jenkins_operations/test_client_executors.py`, `tests/hub/core/footer/test_jenkins.py`, `tests/hub/core/footer/test_basic.py`
- Docs: `docs/hub/data-model.md` (§4.7 "Footer:" paragraph and the `EXECUTORS` row of the global facts table), `docs/hub/data-inventory/snapshot-footer.md` (`executors` row: the query and the open "offline agents" question), `docs/hub/data-inventory/jenkins.md` (a row for offline nodes)

## WHAT

```python
# models.py
@dataclass(frozen=True)
class OfflineNode:
    name: str          # displayName
    temporarily: bool  # temporarilyOffline (marked offline by a user)
    reason: str        # offlineCauseReason, "" without one

# ExecutorSummary: new last field
    offline_nodes: tuple[OfflineNode, ...] = ()

# builds.py
EXECUTORS_QUERY = (
    "?tree=busyExecutors,totalExecutors,"
    "computer[displayName,offline,temporarilyOffline,offlineCauseReason]"
)
def parse_offline_nodes(computer: dict[str, Any]) -> tuple[OfflineNode, ...]: ...

# footer/jenkins.py
def render_agents_offline(snapshot: HubSnapshot) -> FooterItem | None: ...
AGENTS_OFFLINE_SEGMENT = FooterSegment("agents_offline", 46, render_agents_offline, "centre")
```

## HOW

- `get_executor_summary` parses the `computer` response once with a lambda returning `(busy, total, offline_nodes)` (`parse_executors` stays unchanged) and passes `offline_nodes=` to `ExecutorSummary`. Still two requests.
- Register `AGENTS_OFFLINE_SEGMENT` in `footer/__init__.py` right after `EXECUTORS_SEGMENT`; update the three segment-list assertions in `tests/hub/core/footer/test_basic.py`: the two in `test_segments_registered_in_order` (segments and ids) and the `(id, order, zone)` tuples in `test_segment_orders_are_distinct_and_zones_as_listed`, which need `("agents_offline", 46, "centre")`.

## ALGORITHM

```
parse_offline_nodes(computer):
    for node in computer.get("computer") or []:
        skip unless node.get("offline"); skip str(node.get("_class", "")).endswith("$MasterComputer")
        yield OfflineNode(str(displayName or ""), bool(temporarilyOffline), str(offlineCauseReason or ""))

render_agents_offline(snapshot):
    fact = EXECUTORS global fact; None if missing, errored, value None, or no offline_nodes
    text = "1 agent offline" / f"{n} agents offline"
    tooltip = one line per node: "<name>: <reason or 'no reason given'>" + " (temporarily offline)" when temporarily
    attention = RED if any(not node.temporarily) else NONE
```

## DATA

- `ExecutorSummary.offline_nodes`: offline nodes other than the built-in node, in Jenkins order.
- `FooterItem(text, tooltip, attention)`; `None` hides the segment.

## Tests

- `parse_offline_nodes`: online nodes skipped; built-in node (`_class` `hudson.model.Hudson$MasterComputer`) skipped even when offline; missing fields default; `{}` → `()`.
- `get_executor_summary`: a `computer` response with nodes fills `offline_nodes`; the request uses the new `EXECUTORS_QUERY`.
- Footer: no fact / not configured / no offline node → `None`; only temporarily offline → `Attention.NONE`; one offline (not temporary) → `RED`, tooltip names and reasons; singular / plural text.
