# Offline Jenkins node in the status bar (#2052)

## Goal

The status bar names each offline Jenkins node, says whether a configured repo needs it,
and shows colour and advice to match. Footer tooltips appear immediately. The issue holds
the wording and the numbered decisions; read it together with this file.

## Steps

| Step | Content |
|------|---------|
| [1](step_1.md) | Footer tooltips show as soon as the mouse enters an item |
| [2](step_2.md) | The `jenkins` source looks up the node of each job and publishes it per repo |
| [3](step_3.md) | Status bar wording, colour, tooltips, Jenkins' reason, docs |

## Architecture / design changes

```
console log ──> JobNodes (new) ──> JenkinsExecutors.repo_nodes ──> render_agents_offline
               job path → nodes     (repo, nodes | unknown)          colour + text
```

- **New helper `hub/core/sources/job_nodes.py`:** parses `Running on <node> in <path>` from a
  console log and remembers, per job path, the newest read build and its nodes. It is the only
  new state. It is a separate module because `sources/jenkins.py` is near the size limit.
- **New published field `JenkinsExecutors.repo_nodes`:** one entry per configured repo with an
  `executor_job_path`: a set of agent node names, or `None` (not known). An empty set means
  "known, no agent" (built-in node only). The renderer only sees the snapshot, so the source
  resolves repos to nodes.
- **Log access:** the existing `LogCache`, shared with the finished-build reading. A build is
  downloaded at most once. `mcp-coder watch` uses the same source and pays the same reads.
- **Renderer:** one small function per offline node implements decisions 1, 3 and 4; the
  segment counts the visible ones and joins their tooltip blocks.
- **Footer widget:** `enterEvent` shows the tooltip. Tables keep Qt's delay.
- No new dependency, setting or layer. Ids such as `agents_offline` stay.

## Design decisions

- **Every `Running on` line counts.** A Pipeline build can run on several nodes; reading only
  the first would advise deleting a node a later stage needs. A stray match in script output
  only matters if it names an offline node, or makes an unknown log look known.
- **Lookup state** is not reset when the Jenkins client is rebuilt: the last known node stays
  until a newer build is read (decision 6).
- **Failed read or no node line:** the previous nodes stay and the build number is remembered,
  so it is not fetched or parsed again.
- Repo names shown are the config.toml section names. Sections with a config error have no
  `RepoRef` and are not counted; the hub already reports those errors.

## Files

Create:

- `src/mcp_coder/hub/core/sources/job_nodes.py`
- `tests/hub/core/sources/test_job_nodes.py`

Modify:

- `src/mcp_coder/hub/ui/footer.py`
- `src/mcp_coder/hub/core/sources/jenkins.py`
- `src/mcp_coder/hub/core/footer/jenkins.py`
- `src/mcp_coder/jenkins_operations/builds.py`
- `src/mcp_coder/jenkins_operations/models.py` (docstring)
- `tests/hub/ui/test_footer.py`
- `tests/hub/core/sources/test_jenkins.py`
- `tests/hub/core/test_engine_jenkins.py`
- `tests/hub/core/footer/test_jenkins.py`
- `tests/jenkins_operations/test_builds.py`
- `tests/jenkins_operations/test_client_executors.py`
- `docs/hub/data-model.md`
- `docs/hub/data-inventory/jenkins.md`
- `docs/hub/data-inventory/snapshot-footer.md`

## Open items for the owner

- The `Running on <node> in <path>` format is the standard Jenkins Pipeline line but has not
  been compared with a console log from the live server. If it differs, nodes stay "not known"
  and the unit tests will not show it. Compare one real log.
