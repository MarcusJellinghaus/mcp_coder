# Step 1 — `resolve_repo_url` helper

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
TDD: write the tests first, then the function. Run mypy, ruff and the targeted pytest
(`tests/utils/test_repo_config.py`, unit marker filter from CLAUDE.md). One commit.

## WHERE

- `src/mcp_coder/utils/repo_config.py`
- `tests/utils/test_repo_config.py`

## WHAT

```python
def resolve_repo_url(value: str) -> str:
    """Resolve a coordinator section name or ``owner/repo`` to the section's repo_url.

    Raises:
        ValueError: No section matches; the message lists the configured sections.
    """
```

## HOW

- Import `RepoIdentifier` from `mcp_coder.mcp_workspace_github` (allowed: `utils` sits above
  the shim layer; `utils/__init__.py` already imports from it).
- Reads `load_config()` (already imported). No `validate_repo_config`, no `get_config_values`.
- Add `"resolve_repo_url"` to `__all__`; mention it in the module docstring.

## ALGORITHM

```
repos = load_config().get("coordinator", {}).get("repos", {}); not a dict -> {}
for name, section in repos.items():
    url = section.get("repo_url") if dict; skip if not a non-empty str
    if "/" not in value: return url if name == value   (exact, case-sensitive)
    else: full = RepoIdentifier.from_repo_url(url).full_name (ValueError -> skip)
          return url if full.casefold() == value.casefold()
raise ValueError(f"No coordinator section matches --repo '{value}' (configured sections: {', '.join(repos) or 'none'})")
```

## DATA

- Returns the section's `repo_url` exactly as written in `config.toml` (callers normalise
  through `manager_kwargs`).
- Error message: exact text above, kept stable — `/epic_run` matches the substring
  `No coordinator section matches --repo` (the logged line carries a formatter prefix).

## Tests (patch `mcp_coder.utils.repo_config.load_config`, existing `_LOAD_CONFIG` constant)

- Section name hit → its `repo_url`.
- Section name in different case → `ValueError` (exact match).
- `owner/repo` hit, different case (`Owner/Repo` vs `https://github.com/owner/repo.git`).
- `owner/repo` hit with an SSH `repo_url` (`git@github.com:owner/repo.git`).
- Unknown value → `ValueError`; message starts with `No coordinator section matches --repo 'x'`
  and lists all section names.
- Section without `repo_url` and section with an unparseable `repo_url` are skipped
  (a later valid section still matches).
- No `coordinator` table → `ValueError` with `configured sections: none`.
