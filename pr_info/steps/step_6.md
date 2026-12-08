# Step 6 — Repo settings entries (`settings_ui.py`)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only. Write the tests first, then the code. Run pylint, mypy and the fast pytest set, run the formatter, and make exactly one commit.

## WHERE

- `src/mcp_coder/hub/core/settings_ui.py`
- `tests/hub/core/test_settings_ui.py` — update `test_repo_settings_registered`
- New `tests/hub/core/test_settings_ui_repo_extras.py`

## WHAT

```python
RepoSettingKind = Literal["toggle", "readonly", "link", "button", "text", "chores"]

DEFAULT_CHORE_LABEL = "chores"

@dataclass(frozen=True)
class ChoreIssue:
    number: int
    title: str
    status: str   # status-* label, "" when none
    url: str

GITHUB_LINK = RepoSetting(id="github", label="GitHub", order=40, kind="link", key=None,
                          value=_github_value, tooltip="Open the repo on GitHub")
CHORES = RepoSetting(id="chores", label="Chore issues", order=50, kind="chores", key=None,
                     value=_chores_value, tooltip="Open issues with the chore label")
CHORE_LABEL = RepoSetting(id="chore_label", label="Chore label", order=60, kind="text",
                          key="repo_extras.{repo}.chore_label", value=_chore_label_value)
VERIFY = RepoSetting(id="verify_repo", label="Verify", order=70, kind="button", key=None,
                     value=_no_value, tooltip="Run mcp-coder verify in the repo folder",
                     disabled=verify_repo_disabled)
OPEN_REPO_SESSION = RepoSetting(id="open_repo_session", label="Open session", order=80,
                                kind="button", key=None, value=_no_value,
                                tooltip="Open a session without an issue in the repo folder",
                                disabled=open_repo_session_disabled)

REPO_SETTINGS = [SHOW, INTERACTIVE, LAUNCH_BOT, AUTO_MERGE,
                 GITHUB_LINK, CHORES, CHORE_LABEL, VERIFY, OPEN_REPO_SESSION]
```

A `button` setting's `id` equals the action id it triggers. `verify_repo_disabled` / `open_repo_session_disabled` come from `.actions.repo_extras` (step 5).

## ALGORITHM

```
_repo_identifier(repo): url = get_config_values([(f"coordinator.repos.{repo}", "repo_url", None)]) -> RepoIdentifier.from_repo_url(url)

_github_value: try: return _repo_identifier(repo).https_url  except Exception: return None

_chore_label_value: return settings.get(f"repo_extras.{repo}.chore_label", DEFAULT_CHORE_LABEL) or DEFAULT_CHORE_LABEL

_chores_value(repo, settings, snapshot):
  if settings.get(f"repos.{repo}.show") is False: return "–"
  try: full = _repo_identifier(repo).full_name.casefold(); label = _chore_label_value(...).casefold()
       items = [ChoreIssue(n, issue["title"], get_issue_status(issue), issue["url"])
                for (name, n), issue in snapshot.issues.items()
                if name.casefold() == full and issue["state"] == "open"
                and label in (l.casefold() for l in issue["labels"])]
       return tuple(sorted(items, key=number))
  except Exception: return "–"

_no_value: return None
```

The default `"chores"` is passed explicitly: `Settings.get` defaults apply only under `repos.*`.

## DATA

Chores value: `tuple[ChoreIssue, ...]` or the string `"–"` (Show off / error). Link value: `str | None`. Label value: `str`.

## Tests (write first)

Patch `settings_ui.get_config_values` to return `repo_url` `https://github.com/owner/a`; snapshot via `make_snapshot(issues={...})` with `make_issue(..., repo="Owner/A", labels=[...], state=...)`.

- `test_repo_settings_registered` → the new nine-entry list; new entries have orders 40–80 (> 30).
- Link value = `https://github.com/owner/a`; `get_config_values` raising → `None`.
- Chore label value: default `"chores"`; saved `"housekeeping"` → that; saved `""` → `"chores"`.
- Chores value: only open issues of this repo (casefolded) with the label (casefolded), sorted, with status from the `status-*` label; other repo / closed / no label excluded.
- Show off (`Settings({"repos": {"a": {"show": False}}})`) → `"–"`.
- `VERIFY.id == "verify_repo"`, `OPEN_REPO_SESSION.id == "open_repo_session"`, both `kind == "button"` with `disabled` set.
