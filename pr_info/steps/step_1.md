# Step 1 — `check_label_mismatch` rule function + import contract

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/jenkins_operations/label_mismatch.py`
- New: `tests/jenkins_operations/test_label_mismatch.py`
- Modified: `.importlinter` (new forbidden contract)

## WHAT

```python
GRACE_MINUTES = 3

@dataclass(frozen=True)
class StepBuild:
    step: str
    number: int
    start: datetime
    end: datetime | None          # None while running or unknown
    result: str                   # BuildInfo.status
    busy_label: str | None        # next_label of the step; None = unknown step
    waiting: bool = False         # running, no agent yet

@dataclass(frozen=True)
class MismatchFacts:
    status: str                   # resolved status label, never None
    category: str | None          # labels.json category of status
    step: str | None              # step of the status label (dispatch or busy label of it)
    dispatch_label: str | None    # dispatch label of that step
    busy_label: str | None        # busy label of that step
    running: StepBuild | None     # the issue's running build, any step
    queued_steps: frozenset[str]  # steps of queue items naming the issue
    finished: Mapping[str, StepBuild]  # newest finished build per step
    reachable: bool
    executors: ExecutorSummary | None
    status_first_seen_at: datetime
    issue_read_at: datetime | None
    now: datetime

@dataclass(frozen=True)
class MismatchResult:
    kind: Literal["M1", "M2", "M3", "waiting"]
    reason: str

def check_label_mismatch(facts: MismatchFacts) -> MismatchResult | None: ...
```

## HOW

- Imports only stdlib and `.models.ExecutorSummary` (layer: `jenkins_operations` depends on `utils` only).
- Not exported from `jenkins_operations/__init__.py` (callers import the module).
- `.importlinter`: add after the `hub_core_ui_free` contract:

```ini
[importlinter:contract:hub_no_jenkins_tools]
name = Hub Without Jenkins Tools
type = forbidden
source_modules =
    mcp_coder.hub
forbidden_modules =
    mcp_coder.jenkins_tools
```

## ALGORITHM

First match wins (normal > M3 > M2 > M1 > W); `grace = timedelta(minutes=GRACE_MINUTES)`, `read_after(b) = issue_read_at is not None and b.end is not None and issue_read_at > b.end`.

```
if not reachable: return None
active = ({running.step} if running else set()) | queued_steps
if category == "bot_busy" and step in active: return None                       # normal
fin = finished.get(step) if step else None
if fin and read_after(fin) and status in (busy_label, dispatch_label) and status_first_seen_at < fin.end: return M3
if running and running.busy_label and running.busy_label != status and now >= max(status_first_seen_at, running.start) + grace: return M2
if category == "bot_busy" and step not in active and (fin is None or fin.end is None or read_after(fin)) and now >= status_first_seen_at + grace: return M1
if category == "bot_pickup" and running is None and not queued_steps: return waiting(_wait_reason(executors))
return None
```

## DATA — reason texts

- M3: `build #411 ended failure, label still status-06:implementing`
- M2: `build #412 implement still running, label already status-07:code-review`
- M1: `no build running, label is stuck` plus `; last implement build #411 ended failure HH:MM` (local time) when `fin` with `end` exists
- waiting (`_wait_reason`): `waiting: ` + `"; ".join(parts)` with parts `executors busy N/M` when `busy >= total > 0`, `queue: N` when `queued > 0`; `executors unknown` when `executors is None`; `nothing running or queued` when no part applies

## Tests (table-driven, one row per case; build a base `MismatchFacts` and vary it with `dataclasses.replace`)

Use the real `WORKFLOW_MAPPING` values as strings in the table (`status-05:plan-ready` / `status-06:implementing`, step `implement`; `status-07:code-review` is `human_action`).

- normal: busy label + running build of its step; busy label + queued step only
- a running build of another step with a busy label → not normal (M2 after grace)
- M3: implement build ended failure, read after end, label still `status-06`, first seen before end → M3
- re-dispatch after failure: same but first seen after build end → not M3
- M3 beats M2 and M1 (precedence)
- M2: within grace → `None`; after grace counted from `max(first_seen, build start)` (late start delays it) → M2
- M2 with a `bot_pickup` dispatch label left by a rate-limited write → M2 after grace
- M1: busy, nothing running / queued, after grace → M1; within grace → `None`; busy label present at hub start (`first_seen = start`) → `None` before 3 min
- M1 with a finished build of the step but no read after its end → `None`; with a read after → M1 with the "last implement build" suffix
- W: `bot_pickup`, nothing running / queued → `waiting` with executors / queue text; `executors=None` → "executors unknown"
- unreachable: each firing case above with `reachable=False` → `None`
- `human_action` status, nothing running → `None`
- lint-imports passes with the new contract (run `run_lint_imports_check`).
