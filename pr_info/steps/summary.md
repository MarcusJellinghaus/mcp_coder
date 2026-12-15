# Summary — #1873 feat(hub): detect stalled builds and offline agents

## Goal

- A running build whose console log stopped growing for 60 min (constructor parameter) raises `DARK_RED` on its row: "no log output for N min (#<build>)". Details… of that row shows the last 20 log lines (scrubbed).
- An offline Jenkins agent (other than the built-in node) shows in the footer: "N agent(s) offline", `RED` when at least one is not temporarily offline; names and reasons in the tooltip.

Paths are relative to the repo root.

## Design (KISS)

- **Naming:** "quiet" / "log growth", never "stall" (taken by the UI-freeze code in `hub/core/stall_text.py`).
- **Offline agents — no extra request.** `EXECUTORS_QUERY` also reads `computer[displayName,offline,temporarilyOffline,offlineCauseReason]`; `ExecutorSummary` gets a defaulted `offline_nodes` field. The built-in node is skipped by its `_class` (`…$MasterComputer`). A new footer segment renders it; no row is linked to an agent.
- **Incremental log reads.** New `JenkinsClient.get_console_progress(job_path, number, start) -> (text, size, more)` on `logText/progressiveText`, through `jenkins_request` (auth, crumb, error wrapping like `download_artifact`). `size` is `X-Text-Size` (bytes, compared only with itself).
- **One read path, no loop.** Each check sends one request per build: `start=0` for a build not yet in the state, else the stored offset. So each log is read from 0 once per hub run. A size change is growth. (If Jenkins caps a response, a huge log counts as growing for one extra check per chunk: a later flag, never a false one.)
- **Helper module `hub/core/sources/log_growth.py`:** `LogGrowth` keeps per build key `(offset, grown_at, tail deque)`; one throttle for all builds (every 5 min, `CHECK_EVERY`); first sight counts as growth (so after a hub restart a quiet build shows no earlier than the threshold); builds no longer running are dropped; each request catches its own `JenkinsError` (offset and tail unchanged, one warning; a build whose last check failed is never quiet). Quiet is judged at the last completed check, not at each 10 s poll. A failed read from offset 0 is retried at most `FIRST_READ_TRIES` (2) times per build per hub run, then the build is skipped.
- **Typed value `LogTail(number, lines, quiet_since)`**, published for every checked running build; `quiet_since` is set only once the threshold is reached, so readers need no threshold. It travels `JenkinsPart.log_tail` → `JenkinsCell.log_tail` (decision 8: #1876 reads it, never display text).
- **Attention and Details:** `JenkinsCellContributor` raises `DARK_RED` when `quiet_since` is set; `row_details_text` adds a "Jenkins log tail" section, each line through `scrub_text`.
- **Which builds:** running builds of the shown repos' job paths that map to an issue (`by_issue` in `poll`), excluding unnamed (waiting) builds.
- **Unchanged:** `JenkinsSource.cost`, `interval`, the error contract (`get_executor_summary` / `get_builds_overview` errors still fail the source; progress errors never do), no duration or `likelyStuck` signals.

## Files

Created:
- `src/mcp_coder/hub/core/sources/log_growth.py`
- `tests/hub/core/sources/test_log_growth.py`
- `tests/hub/core/sources/test_jenkins_log_growth.py`
- `tests/jenkins_operations/test_client_progress.py`

Modified:
- `src/mcp_coder/jenkins_operations/models.py` — `OfflineNode`, `ExecutorSummary.offline_nodes`
- `src/mcp_coder/jenkins_operations/builds.py` — `EXECUTORS_QUERY`, `parse_offline_nodes`
- `src/mcp_coder/jenkins_operations/client.py` — `get_executor_summary`, `get_console_progress`
- `src/mcp_coder/hub/core/footer/jenkins.py`, `src/mcp_coder/hub/core/footer/__init__.py` — `AGENTS_OFFLINE_SEGMENT`
- `src/mcp_coder/hub/core/sources/jenkins.py` — `quiet_after`, `JenkinsPart.log_tail`, wiring
- `src/mcp_coder/hub/core/assess/jenkins_cell.py` — `JenkinsCell.log_tail`, attention
- `src/mcp_coder/hub/core/diagnostics.py` — Details section
- Tests: `tests/jenkins_operations/test_builds.py`, `tests/jenkins_operations/test_client_executors.py`, `tests/hub/core/footer/test_jenkins.py`, `tests/hub/core/footer/test_basic.py`, `tests/hub/core/sources/jenkins_fakes.py`, `tests/hub/core/sources/test_jenkins.py`, `tests/hub/core/test_engine_jenkins.py`, `tests/hub/core/assess/test_jenkins_cell.py`, `tests/hub/core/test_diagnostics.py`
- Docs: `docs/hub/data-model.md`, `docs/hub/data-inventory/jenkins.md`, `docs/hub/data-inventory/snapshot-footer.md`

## Steps

1. Offline agents: data and footer segment.
2. `JenkinsClient.get_console_progress`.
3. `log_growth.py` helper (`LogGrowth`, `LogTail`).
4. Wire `LogGrowth` into `JenkinsSource` (`quiet_after`, `JenkinsPart.log_tail`, all three `FakeClient`s).
5. Jenkins cell, `DARK_RED` attention, Details section.
