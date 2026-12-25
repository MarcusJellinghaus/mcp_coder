# Step 2 — Reference lookup returns `owner/repo`; FILE ACCESS returns accepted references

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Update and add the tests first, then the code. FILE ACCESS output must not change. One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify/file_access.py`
- `src/mcp_coder/cli/commands/verify/probes.py` (type of `lookup_reference_projects` only)
- `tests/cli/commands/verify/test_file_access.py`

## WHAT

```python
# file_access.py
AcceptedReference = tuple[str, Path, str | None]  # (final name, path, owner/repo or None)

def _full_name(url: str | None) -> str | None:
    """owner/repo of *url*; None without a URL or when it can't be parsed."""

def _lookup_reference_projects(
    project_dir: Path, mcp_json_path: str | None, env_vars: Mapping[str, str] | None
) -> tuple[list[AcceptedReference], list[tuple[str, str]]]: ...

def _print_file_access_section(
    ..., lookup: Callable[..., tuple[list[AcceptedReference], list[tuple[str, str]]]],
) -> list[AcceptedReference]: ...
```

`probes.py`: `lookup_reference_projects: Callable[..., tuple[list[AcceptedReference], list[tuple[str, str]]]]`
(import `AcceptedReference` from `.file_access`, which probes already imports from).

## HOW

- Import `RepoIdentifier` from `....mcp_workspace_github`.
- `_lookup_reference_projects` builds `[(name, ref.path, _full_name(ref.url)) for name, ref in accepted.items()]`.
- `_print_file_access_section` iterates `for name, path, _full in accepted:`; returns
  `accepted` at the end, `[]` in the `except` branch of the lookup.
- Update the docstrings: the tuple carries `owner/repo`, never the raw URL (credentials).
- `command.py` is unchanged in this step (return value ignored until step 3).

## ALGORITHM

```
def _full_name(url):
    if not url: return None
    try: return RepoIdentifier.from_repo_url(url).full_name
    except ValueError: return None
```

## DATA

Accepted: `list[tuple[str, Path, str | None]]`, argument order. Rejected unchanged.

## TESTS

`tests/cli/commands/verify/test_file_access.py`:
- Existing `TestLookupReferenceProjects` expectations become 3-tuples, `None` as third
  element (no `url=`).
- Existing `TestPrintFileAccessSection` lookup fakes return 3-tuples.
- New lookup tests (plain non-git reference dir from `_ref_dir` plus `url=`; the upstream
  lookup keeps the explicit URL for a non-git dir):
  - `url=https://github.com/Owner/Repo.git` → `"Owner/Repo"`
  - `url=git@github.com:owner/repo.git` → `"owner/repo"`
  - `url=https://user:token@github.com/o/r.git` → `"o/r"` (the raw URL with credentials
    is never returned)
  - unparseable `url=` (e.g. `ssh://host/x`) → accepted, third element `None`, no exception
- New printer tests: returns the accepted list; returns `[]` when the lookup raises.

Slow / integration tests: none.
