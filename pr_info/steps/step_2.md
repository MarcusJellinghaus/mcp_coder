# Step 2 — `normalize_line_endings` shim and `_update_skills`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 is done (`_source_files`, `MCP_CODER_ONLY`, `_is_mcp_coder_repo` exist in `init.py`).
Write the tests first, then the code. Do not wire any CLI flag yet. One commit.

## WHERE

- `src/mcp_coder/utils/fs.py` — add `normalize_line_endings` to the import and `__all__`.
- `tests/utils/test_fs_shim.py` — expected sorted `__all__`:
  `["check_path_within", "dominant_newline", "normalize_line_endings", "write_text"]`.
- `.claude/CLAUDE.md` — shim table row `mcp_coder.utils.fs`: add `normalize_line_endings`.
- `src/mcp_coder/cli/commands/init.py` — `_update_skills`.
- `tests/cli/commands/test_init_deploy_skills.py` — new class `TestUpdateSkills`.

## WHAT

```python
from ... import __version__
from ...utils.fs import normalize_line_endings
from ...utils.text_io import write_repo_text

def _update_skills(
    source_dir: Path, project_dir: Path, skip_python: bool, dry_run: bool
) -> dict[str, str]:
    """Refresh the deployed files from source_dir, overwriting files that differ.

    Never deletes. Logs one OUTPUT line per file and a summary line.

    Returns:
        Posix relative path -> outcome: "added", "overwritten", "unchanged",
        or "not in source".
    """
```

Small private helper is fine: `_read_text(path: Path) -> str` =
`normalize_line_endings(path.read_bytes().decode("utf-8"))`.

## HOW

- `__version__` via `from ... import __version__` (same as `cli/commands/help.py`).
- Overwrites: `write_repo_text(dest, source_text)` — keeps the target's dominant ending, else LF.
- Added: `dest.parent.mkdir(parents=True, exist_ok=True)` + `shutil.copy2`.
- No writes at all when `dry_run`.

## ALGORITHM

```
target = project_dir / ".claude"; wanted = _source_files(source_dir, skip_python); out = {}
for rel in wanted:
    src, dest = source_dir/rel, target/rel
    if not dest.exists(): out = "added"; copy unless dry_run
    elif _read_text(src) == _read_text(dest): out = "unchanged"
    else: out = "overwritten"; write_repo_text(dest, _read_text(src)) unless dry_run
for sub in DEPLOY_SUBDIRS: for each file f under target/sub (if dir exists):
    rel = f.relative_to(target); skip if rel in wanted or (skip_python and rel == PYTHON_ONLY_FILE)
    out[rel.as_posix()] = "not in source"
log each "<outcome>: <path>" (sorted by path); log summary; return out
```

## DATA

Per-file line: `logger.log(OUTPUT, "%s: %s", outcome, path)`.

Summary line (counts in fixed order, zero counts included):

```
Skills update: 2 added, 1 overwritten, 40 unchanged, 1 not in source (source: <source_dir>, mcp-coder <__version__>)
```

With `dry_run`, append ` — dry run, nothing written`.

## Tests (write first) — `TestUpdateSkills`

Source built in `tmp_path` like `_make_source`; write files with `write_bytes` where line
endings matter.
- added: missing target file is created with the source content.
- overwritten: differing target file gets the source content.
- unchanged: identical file → "unchanged", file bytes untouched.
- CRLF source vs LF target with the same text → "unchanged", target bytes untouched.
- overwrite keeps the target's line ending: CRLF target, LF source with different text → after
  update the target has the new text with CRLF.
- not in source: extra target file `skills/old/SKILL.md` → "not in source" and still exists.
- excluded: target has `skills/epic_run/SKILL.md` and source has it too → "not in source",
  target file content unchanged.
- skip_python: source and target both have `knowledge_base/python.md` (different content) →
  not in the result, target untouched.
- dry run: added / overwritten files reported but nothing created or changed; summary contains
  "dry run".
- summary line contains the source path and `__version__`.
