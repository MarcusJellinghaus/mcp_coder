# Step 2: Look up the node of each job and publish it per repo

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only,
> test first. The status bar does not change in this step.

## WHERE

- New: `src/mcp_coder/hub/core/sources/job_nodes.py`
- `src/mcp_coder/hub/core/sources/jenkins.py`
- New: `tests/hub/core/sources/test_job_nodes.py`
- `tests/hub/core/sources/test_jenkins.py`, `tests/hub/core/test_engine_jenkins.py`
- `docs/hub/data-model.md` (footer `EXECUTORS` table row: add `repo_nodes`)

## WHAT

```python
# job_nodes.py
def parse_nodes(log: str) -> frozenset[str] | None: ...

class JobNodes:
    def update(
        self,
        builds: Sequence[BuildInfo],
        paths: Iterable[str],
        fetch: Callable[[str, int], str],
    ) -> dict[str, frozenset[str]]: ...

# jenkins.py
class JenkinsExecutors:
    repo_nodes: tuple[tuple[RepoName, frozenset[str] | None], ...] = ()

class JenkinsSource:
    def _console_log(self, client: JenkinsClient, job_path: str, number: int) -> str: ...
```

## HOW

- Parse the full console log (`get_console_output`), never `get_console_progress`.
- `_console_log` opens `self._logs` on first use and calls `LogCache.get(..., True,
  client.get_console_output)`. `_read_log` uses it too.
- `JenkinsSource.__init__` creates one `JobNodes`; it is not cleared when the client is rebuilt.
- `_poll_client` calls `update(builds, paths, partial(self._console_log, client))` and fills
  `repo_nodes` from `ctx.repos.refs` (shown and hidden repos).
- `job_nodes.py` imports only `jenkins_operations` and the standard library.

## ALGORITHM

```
_NODE_LINE (MULTILINE): ^(optional timestamp prefix)Running on (.+?) in (/ | X:\ | \\)
parse_nodes: no match -> None; else names minus {"Jenkins", "the built-in node"}

update, per path:
  build = newest by (timestamp, number) with build_end() set and not is_unnamed()
  if build and build.number != remembered number:
      parsed = parse_nodes(fetch(...))   # JenkinsError: log a warning, parsed = None
      remember (build.number, parsed if parsed is not None else previous nodes)
return {path: nodes} for the given paths whose nodes are not None
```

Test `is not None`, not truthiness: an empty set is a known answer (built-in node only).

The timestamp prefix covers `[2026-01-01T10:00:00.000Z] ` and `10:00:00  `.

## DATA

`repo_nodes`: one `(repo name, nodes)` pair per repo with an `executor_job_path`, in registry
order. `nodes` is `known.get(ref.executor_job_path)`: `None` = not known (also for an unpolled
path), `frozenset()` = known, no agent.

## TESTS

- `test_job_nodes.py`:
  - `parse_nodes`: one node, several nodes, both built-in spellings, Windows and Unix paths,
    timestamp prefix, CRLF, no line (freestyle), ` * Running on http://…` ignored.
  - `update`: newest named finished build is chosen (running and unnamed skipped); same number
    is not fetched again; `JenkinsError` and a log without a node line keep the previous nodes
    and are not retried; a newer build replaces them; an unrequested path is absent.
- `test_jenkins.py`: `repo_nodes` for a shown repo, a hidden repo sharing a polled path, a
  hidden repo with its own path (`None`); a second poll downloads nothing; a failed download
  does not fail the poll.
- Add `get_console_output` to both local `FakeClient`s. Every test source that can see a
  finished named build gets a `log_cache_factory` under `tmp_path`, so no test writes to the
  user's log cache. Update expected `JenkinsExecutors` values where repos have job paths.
- Also run `tests/hub/core/watch` and `tests/hub/core/test_app_watch.py`, which use the same
  source.
- Slow / integration: none.
