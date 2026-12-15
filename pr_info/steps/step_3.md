# Step 3 — `BUILD_LIST` fact and WX-35 (a waiting build counts as queued)

## LLM prompt

> Read `pr_info/steps/summary.md` (sections "Typed values in `hub/core`" and "File-size limits") and this file, `pr_info/steps/step_3.md`. Implement only this step, test first. Rows WX-35 and WC-31 of `docs/hub/watch-contract.md` describe the behaviour; `src/mcp_coder/jenkins_tools/watch_stuck.py` (`_QUEUE_SENSITIVE`) is the old rule to match. `hub/core/sources/jenkins.py` is at 618 lines: add only what is listed. One commit.

## WHERE

- `src/mcp_coder/hub/core/sources/jenkins.py` (modify)
- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py` (modify)
- `tests/hub/core/sources/test_jenkins.py` (or the existing `JenkinsSource` test file), `tests/hub/core/assess/test_jenkins_mismatch.py` (extend)
- Hub tests whose M1 / `waiting:` expectations change because of WX-35 (update them)

## WHAT

```python
# sources/jenkins.py
@dataclass(frozen=True)
class BuildList:
    """Every build of one poll and the job paths it listed."""
    paths: tuple[str, ...]
    builds: tuple[BuildInfo, ...]   # as returned by get_builds_overview, unfiltered

BUILD_LIST: PartKey[BuildList] = PartKey("build_list")
"""Global fact: the poll's build list (display names, counts, --since, all-builds mode)."""

# assess/jenkins_mismatch.py
def waiting_on_job(ctx: AssessContext, job_path: str) -> bool:
    """Return whether an unnamed running build of ``job_path`` waits for an agent."""
```

## HOW

- `JenkinsSource.poll`: add `BUILD_LIST: Fact(BuildList(tuple(paths), tuple(builds)), now)` to `global_facts` next to `FINISHED_BUILDS`. Not-configured and error paths stay as they are (no `BUILD_LIST` then).
- `waiting_on_job` reads `ctx.global_facts.get(BUILD_LIST)`; a missing or failed fact → `False`. Unnamed = `is_unnamed(build.display_name, build.number)` and `status == "running"`.
- `JenkinsMismatchContributor.contribute`: after the first `check_label_mismatch`, re-check once with the step added to `queued_steps` when the kind is `M1` or `waiting`, the row has a step and `waiting_on_job(ctx, facts.repo.executor_job_path)`. `mismatch_facts` itself is unchanged.

## ALGORITHM

```
result = check_label_mismatch(inputs)
if result and result.kind in ("M1", "waiting") and inputs.step \
        and waiting_on_job(ctx, facts.repo.executor_job_path):
    result = check_label_mismatch(replace(inputs, queued_steps=inputs.queued_steps | {inputs.step}))
if result is None: return
... set MISMATCH cell and the existing why-lines / attention
```

## DATA

- `BUILD_LIST` value: `BuildList(paths, builds)`; `builds` holds every running build and the newest `RECENT_LIMIT` finished builds per path (what `get_builds_overview` returned).

## Tests (write first)

- A poll publishes `BUILD_LIST` with the listed paths and every build of the overview, including unnamed and test builds.
- Mismatch: a `status-06:implementing` row past the 3-min grace with no build fires M1; with an unnamed running build `#9` on the repo's executor job it fires nothing (WC-31's "no stuck"); an unnamed build on another job path does not silence it.
- A `bot_pickup` row with nothing running: `waiting` why-line without a waiting build, none with one.
- An M3 case is unchanged by a waiting build.
