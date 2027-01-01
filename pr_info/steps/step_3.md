# Step 3: Status bar wording, colour, tooltips and Jenkins' reason

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only,
> test first. It uses `JenkinsExecutors.repo_nodes` from step 2.

## WHERE

- `src/mcp_coder/hub/core/footer/jenkins.py`
- `src/mcp_coder/jenkins_operations/builds.py`, `models.py` (`OfflineNode` docstring:
  `temporarily` = marked offline in Jenkins, by a person or a node monitor; `reason` sources)
- `tests/hub/core/footer/test_jenkins.py`, `tests/jenkins_operations/test_builds.py`,
  `tests/jenkins_operations/test_client_executors.py`
- `docs/hub/data-model.md`, `docs/hub/data-inventory/jenkins.md` (`offline_nodes` row),
  `docs/hub/data-inventory/snapshot-footer.md` (`executors` row)

## WHAT

```python
# footer/jenkins.py
def _offline_node(
    node: OfflineNode,
    repo_nodes: Sequence[tuple[RepoName, frozenset[str] | None]],
) -> tuple[bool, bool, str] | None:  # (needed, red, tooltip block); None = hidden

def render_agents_offline(snapshot: HubSnapshot) -> FooterItem | None:  # signature unchanged
```

## HOW

- `EXECUTORS_QUERY`: `computer[displayName,offline,temporarilyOffline,offlineCauseReason,offlineCause[description]]`.
- `parse_offline_nodes`: `reason = offlineCauseReason or offlineCause.description or ""`
  (`offlineCause` may be missing or `null`).
- The executors tooltip "waiting for an agent" stays.

## ALGORITHM

```
needed  = repos whose nodes contain node.name
unknown = repos whose nodes are None
if not needed and not unknown and node.temporarily: return None
red = bool(needed) or (bool(unknown) and not node.temporarily)
block = first line + reason line + needed | unknown | unused lines
segment: drop None; needed first (stable sort); join with "\n\n"; RED if any red
```

## DATA

Text: `Jenkins node <name> offline`, or `<n> Jenkins nodes offline` (visible nodes only).
No visible node: `None`.

Tooltip block lines:

| Line | When | Text |
|------|------|------|
| first | marked offline | `<name> was taken offline in Jenkins.` |
| first | otherwise | `<name> is not connected to Jenkins.` |
| second | reason given | `Jenkins says: <reason>` |
| needed | one repo | `1 repo needs it: a` |
| needed | several | `3 repos need it: a, b, c` (never cut) |
| needed, advice | marked offline | `Bring it back online in Jenkins: Manage Jenkins → Nodes.` |
| needed, advice | otherwise | `Start the agent program on that machine.` |
| unknown | not needed | `Not known which node these repos use: a, b.` |
| unused | none needed, none unknown | `No repo in config.toml uses it.` then `Not needed? Delete it in Jenkins: Manage Jenkins → Nodes.` |

## Docs

Describe the new text, the colour and hiding rule, the `offlineCause[description]` field, and
that a job's node is read from the console log of its newest finished named build (replaces
"a build does not name its agent"; there is still no link from a node to a row).

## TESTS

- `footer/test_jenkins.py`: replace the `test_agents_offline_*` expectations. Parameterize over
  needed / unknown / unused × marked offline or not (colour, visibility, tooltip); singular and
  plural text; hidden nodes not counted; needed block first with a blank line between blocks;
  reason line; all repo names listed.
- `test_builds.py`: `offlineCause.description` used when `offlineCauseReason` is empty;
  `offlineCauseReason` wins; `offlineCause: null`.
- `test_client_executors.py`: expected query suffix.
- Slow / integration: none.
