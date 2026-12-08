# Step 2 — Shim export of `IssueIdentityMismatchError`; fetch part of `history.py`: `HistoryPayload`, `load_history`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) only. Step 1's pure part of
`src/mcp_coder/hub/core/history.py` and its tests in
`tests/hub/core/test_history.py` exist. TDD: first update
`tests/test_mcp_workspace_github_smoke.py` and append the fetch tests to
`tests/hub/core/test_history.py` (fakes, no network), then the shim export and
the code. Update `docs/hub/data-inventory/jenkins.md`. Run pylint, the fast
pytest set (`-n auto`), mypy and lint-imports; all must pass. Format the code
and make exactly one commit.

## Precondition

`IssueManager.get_issue_events` must accept an `event_types` argument (MW3).
Check with `mcp__mcp-tools-py__get_library_source`
(`mcp_workspace.github_operations.issues.events_mixin`). If it does not, write
one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py` (export)
- `tests/test_mcp_workspace_github_smoke.py` (count 51)
- `src/mcp_coder/hub/core/history.py` (append the fetch part)
- `tests/hub/core/test_history.py` (append the fetch tests)
- `docs/hub/data-inventory/jenkins.md`

## Shim

- Add `IssueIdentityMismatchError` to the existing
  `from mcp_workspace.github_operations import (...)` block (alphabetical).
- Add `"IssueIdentityMismatchError"` to `__all__` in the `# Issues` group.

Tests first in `tests/test_mcp_workspace_github_smoke.py`:

- `test_all_exports_defined`: `len(__all__) == 51`.
- New `test_issue_identity_mismatch_error_importable`: import from
  `mcp_coder.mcp_workspace_github`; assert it is in `__all__` and
  `issubclass(IssueIdentityMismatchError, ValueError)`.

It is a `ValueError` subclass, so `_github_part` catches it before any
generic handler.

## HOW (imports added to `history.py`)

- `from mcp_coder.mcp_workspace_github import IssueEventType, IssueIdentityMismatchError, IssueManager`
- `from mcp_coder.jenkins_operations.client import create_jenkins_client`
- `from mcp_coder.workflow_utils.rate_limit import as_rate_limit`
- `from .footer.base import hhmm`
- `from .model import IssueKey, RepoName`
- `from .repos import RepoRef, RepoRegistry`
- `from .sources.jenkins import build_issue`

Call `IssueManager` and `create_jenkins_client` as module attributes so tests
can monkeypatch `history.IssueManager` / `history.create_jenkins_client`.

## WHAT

```python
BUILDS_SEARCHED = 100
HISTORY_EVENT_TYPES = (IssueEventType.LABELED, IssueEventType.UNLABELED,
                       IssueEventType.CLOSED, IssueEventType.REOPENED)

@dataclass(frozen=True)
class HistoryPayload:
    entries: tuple[HistoryEntry, ...]
    github_error: str | None   # reason the GitHub part is greyed; None = ok
    jenkins_error: str | None  # reason the Jenkins part is greyed; None = ok
    jenkins_note: str | None   # "searched the newest 100 builds of <job>" when Jenkins ok

def rate_limit_text(until: datetime | None) -> str: ...
def load_history(registry: RepoRegistry, repo_name: RepoName, key: IssueKey,
                 paused_until: datetime | None) -> HistoryPayload: ...
def _github_part(ref: RepoRef, number: int, paused_until: datetime | None) -> tuple[list[EventData], str | None]: ...
def _jenkins_part(ref: RepoRef, key: IssueKey, registry: RepoRegistry) -> tuple[list[BuildEntry], str | None]: ...
```

## ALGORITHM

`rate_limit_text`: `"rate limited until {hhmm(until)}"`, or
`"rate limited (reset time unknown)"` for `None`.

```
load_history:
  ref = registry.by_name(repo_name)
  if ref is None: reason = f"repo {repo_name} not configured"; return HistoryPayload((), reason, reason, None)
  events, gh_err = _github_part(ref, key[1], paused_until)
  builds, jk_err = _jenkins_part(ref, key, registry)
  note = None if jk_err else f"searched the newest {BUILDS_SEARCHED} builds of {ref.executor_job_path}"
  return HistoryPayload(tuple(build_history(events, builds)), gh_err, jk_err, note)

_github_part:
  if paused_until is not None: return [], rate_limit_text(paused_until)     # no call
  try: return IssueManager(repo_url=ref.repo_url).get_issue_events(number, event_types=list(HISTORY_EVENT_TYPES)), None
  except IssueIdentityMismatchError as exc: return [], str(exc)            # before the broad catch
  except Exception as exc: rl = as_rate_limit(exc); return [], rate_limit_text(rl.reset_at) if rl else str(exc)

_jenkins_part:
  job = ref.executor_job_path
  if not job: return [], f"no executor_job_path for {ref.name}"           # no client created
  try: builds = create_jenkins_client().get_builds_overview([job], BUILDS_SEARCHED)
  except Exception as exc: return [], str(exc)                             # ValueError, JenkinsError, …
  return [BuildEntry(b, m[1]) for b in builds if (m := build_issue(b, registry)) and m[0] == key], None
```

Broad catches get `# pylint: disable=broad-exception-caught` with a comment
that each part must fail on its own.

## DATA

`HistoryPayload` (frozen) is the `ActionResult.payload` of step 3. At most one
`get_issue_events` and one `get_builds_overview` call per `load_history`.

## Tests (appended to `tests/hub/core/test_history.py`)

Fakes: `FakeIssueManager(repo_url=…)` class whose `get_issue_events(number,
event_types=None)` records calls and returns / raises a scripted outcome;
`FakeClient.get_builds_overview(paths, recent_limit)` likewise; registry from
`tests.hub.conftest.make_repo_ref` with
`dataclasses.replace(..., executor_job_path="A/Executor")`.

- Both parts ok: one call each; `event_types` are the four types;
  `paths == ["A/Executor"]`, `recent_limit == 100`; builds of other issues and
  other repos dropped; an unnamed build (`display_name="#7"`) carrying
  `label="repo - #1 - implement"` is kept; note text exact; entries interleaved.
- Engine pause → `IssueManager` never constructed; `github_error ==
  rate_limit_text(paused_until)`; Jenkins part still filled.
- `GitHubRateLimitError("x", reset_at=…)` → "rate limited until HH:MM"
  (`hhmm`); `reset_at=None` → "rate limited (reset time unknown)".
- `IssueIdentityMismatchError("Issue #1 was transferred …")` → its text.
- `IssueManager` constructor raising `ValueError` (token missing) → `str(exc)`.
- No `executor_job_path` → reason; `create_jenkins_client` not called.
- `create_jenkins_client` raising `ValueError`, client raising `JenkinsError`
  → `str(exc)`; `jenkins_note is None`; GitHub entries still present.
- Both parts failing → both reasons, `entries == ()`.
- Repo not in registry → both reasons `"repo other not configured"`, no calls.

## Docs

`data-inventory/jenkins.md` row `issue_builds`: replace the
`get_recent_builds(path, name_pattern=issue_pattern(n, repo))` /
`watch_issues.py` description with: `get_builds_overview([executor job],
recent_limit=100)` + F2's `build_issue` (LABEL, else display name; finds
waiting / unnamed builds); 1 request when the history opens; the view shows
"searched the newest 100 builds of <job>"; status "exists (F10)".
