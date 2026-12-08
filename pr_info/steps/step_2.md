# Step 2 — `watch_epic.py`: `Epic`, `candidates()`, `setup_epic()`

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 2 only: tests first, then the
code. `watch_epic.py` is pure: no printing, no clock, never imports `watch` (circular) or `hub`
(`.importlinter`, `tach.toml`). Run mypy, ruff, pytest (`extra_args=["-n", "auto"]`), lint-imports and
tach, format, and make one commit.

## WHERE

- New `src/mcp_coder/jenkins_tools/watch_epic.py` (module docstring: what epic mode is, the
  candidate sources, "pure, never import watch here").
- New `tests/jenkins_tools/test_watch_epic_candidates.py`.

## WHAT

```python
Key = tuple[str, int]  # (lower-cased "owner/repo", issue number)
NEVER = re.compile(r"(?!)")  # a Jenkins name pattern that matches no build

@dataclass(eq=False)
class Epic:
    """The epic of --epic and what the watch knows about its candidates."""
    number: int
    repo: Repo                    # the epic's repo; its read covers the epic and the derived candidates
    prefix: str | None            # the epic repo's section name: display-name prefix of derived entries
    extras: dict[Key, Entry]      # the --issues entries
    known: dict[Key, Entry] = field(default_factory=dict)  # every candidate so far, one Entry per issue
    open: list[Entry] = field(default_factory=list)        # open candidates of the last rebuild
    left: list[Entry] = field(default_factory=list)        # had a your-turn / done event
    noted: bool = False           # the no-candidates note was printed

def candidates(
    cached: Sequence[Mapping[str, Any]], epic_repo: str, epic: int, extra: Iterable[Key]
) -> dict[Key, str | None]:
    """Return the candidates, ref state or None, in source order."""

def setup_epic(
    epic: int, issues: str | None, repo: str | None, job: str | None, cwd: Path
) -> tuple[Epic, WatchList, list[str]]:
    """Build the epic watch: the Epic, an empty WatchList with all repos, and setup_issues' notes."""
```

## ALGORITHM

```
candidates: home = epic_repo.lower(); out = {}
    epic_raw = cached issue with number == epic (or None)
    for ref in (epic_raw.get("sub_issues") or []) if epic_raw: if ref["repo_full_name"].lower() == home: out.setdefault((home, ref["number"]), ref["state"])
    for issue in cached: p = issue.get("parent"); if p and p["repo"].lower() == home and p["number"] == epic: out.setdefault((home, issue["number"]), None)
    for key in extra: out.setdefault((key[0].lower(), key[1]), None)
    out.pop((home, epic), None); return out
setup_epic: if not get_github_token(): raise ValueError("--epic: needs a GitHub token ...")
    watch_list, notes = setup_issues(",".join([str(epic), *([issues] if issues else [])]), repo, job, cwd)
    epic_entry, extras = watch_list.entries[0], watch_list.entries[1:]
    for r in watch_list.repos: r.always = [e.issue for e in r.entries]; r.entries.clear()   # in place
    return Epic(epic, <repo whose always holds epic_entry>, epic_entry.prefix, {(<its repo>.name.lower(), e.issue): e for e in extras}), WatchList([], watch_list.repos), notes
```

Find each entry's repo by scanning `watch_list.repos` before clearing. `setup_issues`' `ValueError`
propagates (the CLI turns it into exit 2).

## DATA

- `candidates` → `{(repo, number): ref_state}`; `ref_state` is the `sub_issues` ref's state, `None` for
  the `parent` fallback and the `--issues` extras. Missing / `None` `sub_issues` = not fetched.
- Other-repo `sub_issues` refs are ignored (they come via `--issues`).

## Tests (first) — `test_watch_epic_candidates.py`

Table test (`pytest.mark.parametrize`) of `candidates()` over plain dicts:
- `sub_issues` missing, `None`, `[]`, refs of the epic's repo;
- other-repo ref ignored; repo name case differs (`Me/MCP_Coder` vs `me/mcp_coder`);
- `parent` fallback (also for a ref already listed: no duplicate; a parent in another repo ignored);
- `--issues` extras added, incl. another repo; the epic itself never a candidate; source order kept.

`setup_epic` (fake config / remote / token as in `test_watch_issues.py`'s `fakes` fixture):
- bare epic resolves like a bare `--issues` entry (`--repo` section, else origin);
- `--issues` other-repo entry → `extras` key with its repo, repos created, all `repo.entries` empty,
  `repo.always` holds the epic / the extras;
- no GitHub token → `ValueError`.
