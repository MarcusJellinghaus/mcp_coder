# Step 1 — Shared source filter, mcp-coder-only exclusions, repo marker, default-mode self-guard

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the code. Default-mode output must stay unchanged. One commit.

## WHERE

- `src/mcp_coder/cli/commands/init.py`
- `tests/cli/commands/test_init_deploy_skills.py`
- `tests/cli/commands/test_init.py`

## WHAT

```python
# next to DEPLOY_SUBDIRS; posix prefixes relative to the source dir
MCP_CODER_ONLY = ("agents/epic-run-operator.md", "skills/epic_run/")

def _is_mcp_coder_repo(path: Path) -> bool:
    """True if path holds src/mcp_coder/__init__.py (the mcp-coder repo marker)."""

def _source_files(source_dir: Path, skip_python: bool) -> list[Path]:
    """Relative paths of the files to deploy, sorted."""
```

Comment on `MCP_CODER_ONLY` (why): `epic-run-operator`'s hook script exists only in
mcp_coder's `tools/hooks/`, and `epic_run` routes every merge / branch / status write through
that operator.

## HOW

- `_find_claude_source_dir`: replace the inline `marker = ancestor / "src" / "mcp_coder" /
  "__init__.py"` + `marker.is_file()` with `_is_mcp_coder_repo(ancestor)`.
- `_deploy_skills`: iterate `_source_files(source_dir, skip_python)` instead of its own
  `rglob` loop; keep "Skipped (exists)" warnings and the `(added, skipped)` return.
- `execute_init`: replace `if source_dir.resolve() == target_base.resolve():` with
  `if _is_mcp_coder_repo(project_dir):`; keep the existing info message
  `"Skipping deploy: running inside mcp-coder source repo"`. Drop the now unused
  `target_base` local if nothing else uses it.

## ALGORITHM

```
_source_files:
  result = []
  for sub in DEPLOY_SUBDIRS: skip if not (source_dir/sub).is_dir()
      for f in (source_dir/sub).rglob("*") if f.is_file():
          rel = f.relative_to(source_dir)
          if skip_python and rel == PYTHON_ONLY_FILE: continue
          if rel.as_posix().startswith(MCP_CODER_ONLY): continue   # str.startswith accepts a tuple
          result.append(rel)
  return sorted(result)
```

## DATA

- `_source_files` → `list[Path]` (relative, sorted).
- `_deploy_skills` → `tuple[int, int]` unchanged; excluded files count as neither added nor
  skipped.

## Tests (write first)

`test_init_deploy_skills.py`:
- `_deploy_skills` never deploys `agents/epic-run-operator.md` nor any file under
  `skills/epic_run/` (`SKILL.md`, `watch_list_mode.md`); `agents/other.md` and
  `skills/epic_runner/SKILL.md` next to them are deployed (folder prefix ends in `/`).
- Excluded files do not count in `(added, skipped)`.
- `_is_mcp_coder_repo`: True with `src/mcp_coder/__init__.py`, False without.
- Existing `test_never_overwrites_existing_files` and the other `_deploy_skills` tests keep
  passing unchanged.

`test_init.py`:
- Update `test_self_deploy_is_skipped`: create `project/src/mcp_coder/__init__.py` and use a
  source dir outside the project (e.g. `tmp_path / "source"`) — the deploy is skipped and the
  "Skipping deploy" message is logged, `_deploy_skills` not called.
