# Step 1 — Repo resolver returning section name, URL and executor job

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 1), then implement
> `pr_info/steps/step_1.md`: add `RepoSection` and `resolve_repo_section` to
> `src/mcp_coder/utils/repo_config.py` and make `resolve_repo_url` a wrapper
> around it. Write the tests first, then the code. Keep the existing
> `resolve_repo_url` tests unchanged and passing. One commit.

## WHERE

- `src/mcp_coder/utils/repo_config.py`
- `tests/utils/test_repo_config.py` (new class `TestResolveRepoSection`, next to `TestResolveRepoUrl`)

## WHAT

```python
@dataclass(frozen=True)
class RepoSection:
    """A [coordinator.repos.<name>] section, or the cwd repo without one."""
    name: str
    repo_url: str
    executor_job_path: str | None


class RepoSectionNotFoundError(ValueError):
    """No [coordinator.repos.*] section matches a section name or owner/repo."""


def resolve_repo_section(value: str) -> RepoSection:
    """Resolve a section name or ``owner/repo`` to its coordinator section.

    Raises:
        RepoSectionNotFoundError: No section matches; message starts with
            "No coordinator section matches --repo '<value>'" and lists the
            configured sections. A ``ValueError`` subclass, so callers of
            ``resolve_repo_url`` keep working unchanged.
    """


def resolve_repo_url(value: str) -> str:
    return resolve_repo_section(value).repo_url
```

Add `RepoSection`, `RepoSectionNotFoundError` and `resolve_repo_section` to
`__all__`; mention them in the module docstring. Config-load errors from
`load_config()` (unreadable / malformed `config.toml`) stay plain
`ValueError`s, so callers can tell them apart from the no-match case.

## HOW

- Move the body of today's `resolve_repo_url` into `resolve_repo_section`;
  return a `RepoSection` instead of the URL.
- `from dataclasses import dataclass`. No new imports otherwise.

## ALGORITHM

```
repos = load_config().coordinator.repos  (non-dict -> {})
by_full_name = "/" in value
for name, section in repos:
    url = section["repo_url"]; skip unless non-empty str
    if not by_full_name: match iff name == value (exact; URL not parsed)
    else: full_name = RepoIdentifier.from_repo_url(url).full_name (ValueError -> skip);
          match iff full_name.casefold() == value.casefold()
    on match: job = section["executor_job_path"]; return RepoSection(name, url, job if non-blank str else None)
raise RepoSectionNotFoundError(same message as today)
```

## DATA

- `RepoSection.repo_url` is exactly as written in the config.
- `executor_job_path` is `None` when missing, blank or not a string.

## Tests (write first)

`TestResolveRepoSection`, using the existing `_with_repos` / `_LOAD_CONFIG` helpers:

- Section name returns name, URL and job.
- `owner/repo` matches case-insensitively and returns the section name (not
  the `owner/repo` value) and its job.
- `owner/repo` matches an ssh `repo_url`.
- Missing / blank / non-string `executor_job_path` → `None`.
- Section name with an unparseable but non-empty `repo_url` still matches by name.
- Unknown value raises `RepoSectionNotFoundError` (also an instance of
  `ValueError`) starting with `"No coordinator section matches --repo '<value>'"`.
- A `load_config()` error (patched to raise `ValueError("bad toml")`)
  propagates as a plain `ValueError`, not as `RepoSectionNotFoundError`.

Existing `TestResolveRepoUrl` stays as is (it now covers the wrapper).
