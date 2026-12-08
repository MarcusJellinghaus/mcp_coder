# Step 5 — Bot summary and Jenkins footer texts

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/footer/launch_bot.py`, `footer/jenkins.py`
- Tests: `tests/hub/core/cycles/test_launch_bot.py`, `tests/hub/core/footer/test_launch_bot.py`, `tests/hub/core/footer/test_jenkins.py`, `tests/hub/ui/test_launch_bot_ui.py` (if it asserts texts)
- Docs: `docs/hub/data-inventory/snapshot-footer.md`

## WHAT
```python
BotKind = Literal["dispatched", "lock_held", "rate_limited", "no_repos", "failed"]

@dataclass(frozen=True)
class BotSummary:
    kind: BotKind
    started: int = 0
    failed: bool = False
    stopped: bool = False
    detail: str = ""        # lock owner or exception text

BOT_SUMMARY: PartKey[BotSummary] = PartKey("bot_summary")
def _summary(outcome: DispatchCycleResult) -> BotSummary
def _result(summary: BotSummary, rate_limit=None, issues=None) -> CycleResult
```
- `_log_lock_skip` keeps logging and returns the owner (`str | None`); `run` builds `BotSummary("lock_held", detail=owner)`.
- `footer/launch_bot.py`: `_bot_text(summary: BotSummary, when: str) -> tuple[str, str]` (text, tooltip).
- `footer/jenkins.py`: new executors text and tooltip.

## HOW
- `run` paths: no usable repo → `no_repos`; lock skipped → `lock_held`; normal → `dispatched` (from `_summary`); rate limit → `rate_limited`; handled `JenkinsError` / `DispatchLockError` / `ValueError` → `failed` with `detail=str(exc)`. Unhandled exceptions still propagate (`CycleState.last_error`, rendered `Bot HH:MM · error` as today).
- No string parsing anywhere.

## DATA (texts)
| kind | text after `Bot HH:MM · ` | tooltip |
|---|---|---|
| dispatched | `N builds started` (+ `, failed`, `, stopped`) | "The Launch bot ran its dispatch cycle at HH:MM and started N Jenkins workflow builds. 0 can also mean the executor job was busy: the coordinator then skips the repo while work waits." + a line each for failed / stopped |
| lock_held | `lock held by <owner>` | "Skipped: <owner> holds the dispatch lock." |
| rate_limited | `rate limited` | "Stopped by the GitHub rate limit; dispatch resumes after the pause." |
| no_repos | `no usable repo` | "No repo with Launch bot on has a usable config — see hub.log." |
| failed | `failed: <detail>` | "Dispatch failed: <detail>" |

Executors: text `Jenkins <busy>/<total> busy · queue <n>`; tooltip lines:
- "Busy / total executors of the whole Jenkins server, online nodes only (offline agents are not counted) — not only the nodes the executor job can use."
- "Queue: <n> items with build parameters (other queue items are not counted)."
- the existing waiting-build line and CPU line.

## Tests
One test per `BotSummary` kind (cycle produces it; footer renders text + tooltip); `0 builds started`; executors text and tooltip wording.

## Commit
`feat(hub): structured bot summary, clearer Bot and Jenkins footer texts`
