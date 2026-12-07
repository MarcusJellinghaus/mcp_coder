# Step 8 — Mismatch contributor

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/assess/jenkins_mismatch.py`
- New: `tests/hub/core/assess/test_jenkins_mismatch.py`
- Modified: `src/mcp_coder/hub/core/assess/__init__.py` (insert `JenkinsMismatchContributor()`)
- Modified: `tests/hub/core/assess/test_next_action.py::test_contributor_spec` (add `("jenkins_mismatch", 200)`)

## WHAT

```python
STEP_OF_LABEL: dict[str, str]     # dispatch label and busy label -> workflow (step)
DISPATCH_OF_STEP: dict[str, str]  # step -> dispatch label
BUSY_OF_STEP: dict[str, str]      # step -> busy label (next_label)
LAUNCH_BOT_OFF = "Launch bot off: dispatch only by the scheduled job"

def mismatch_facts(facts: RowFacts, ctx: AssessContext, status: str,
                   category: str | None) -> MismatchFacts | None:
    """Rule inputs of one row; None when the rules do not apply."""

class JenkinsMismatchContributor:
    name = "jenkins_mismatch"
    order = 200                  # after status (100), before next_action (300)
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

## HOW

- The three dicts are built once at import from `mcp_coder.workflows.coordinator.workflow_constants.WORKFLOW_MAPPING` (`key` = dispatch label, `workflow` = step, `next_label` = busy label).
- Reads `draft.status` (resolved by `status`), `ctx.memory`, `ctx.global_facts[EXECUTORS]`, `facts.get(JENKINS)`.
- Calls `check_label_mismatch` from `mcp_coder.jenkins_operations.label_mismatch`.
- `cycle_repos("bot", ctx.repos, ctx.settings, ctx.options)` from `..cycles.base` for the Launch bot line.
- `BuildInfo` → `StepBuild`: step from `parse_build_name(label or display_name)` (unparsable → skipped), `end=build_end(b)`, `busy_label=BUSY_OF_STEP.get(step)`, `waiting=is_unnamed(...)` for running builds.

## ALGORITHM

```
if draft.status is None: return
inputs = mismatch_facts(facts, ctx, draft.status.name, draft.category); if inputs is None: return
  # None when repo has no executor_job_path, or EXECUTORS missing / error / value None
result = check_label_mismatch(inputs)
if result is None: return
if result.kind == "waiting": draft.why.append(result.reason); add LAUNCH_BOT_OFF when facts.repo.name not in cycle_repos(...)
else: draft.raise_attention(Attention.DARK_RED, result.reason)
```

`mismatch_facts` details:

```
memory = ctx.memory.get(key); pair = memory.status_first_seen_at if memory else None
first_seen = pair[1] if pair and pair[0] == status else ctx.now
read_at = max of (memory.refreshed_at, facts.issue.fetched_at) that are not None
part = jenkins fact value unless missing / error; running = StepBuild of part.newest if status "running"
finished = {step: StepBuild(b)} from part.finished_by_step; queued_steps = part.queued
reachable = True (unreachable already returned None); executors = EXECUTORS value.summary
```

## DATA

- M1–M3 → `RowView.attention == Attention.DARK_RED`, reason in `attention_reasons` (Next Action tooltip shows it).
- waiting → why-line(s) only, no attention.

## Tests (use `load_label_catalogue()` for real statuses and `make_context`, `make_row_facts` from `tests/hub/conftest.py`; repo with `executor_job_path` via `dataclasses.replace(make_repo_ref("repo"), executor_job_path="A/Executor")`)

- M1, M2, M3 each → `DARK_RED` + reason
- `bot_pickup` row without builds → wait line, no attention; Launch bot off adds `LAUNCH_BOT_OFF`; Launch bot on (`launch.bot` and `repos.repo.bot` true) does not
- no `EXECUTORS` fact / fact with error / `Fact(None)` → nothing
- repo without `executor_job_path` → nothing
- no resolved status → nothing
- first-seen pair of another status → grace starts at `ctx.now` (no M1)
- `refreshed_at` newer than the build end counts as an issue read (M3 fires)
