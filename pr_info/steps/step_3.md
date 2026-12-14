# Step 3 — CLI wiring: `--update`, `--dry-run`, refusal on the mcp-coder repo, reminder

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1–2 are done (`_update_skills` exists in `init.py`). Write the tests first, then the
code. Existing hand-built `argparse.Namespace` objects in tests stay unchanged (the new flags
are read with `getattr`). One commit.

## WHERE

- `src/mcp_coder/cli/parsers.py` — `add_init_parser`.
- `src/mcp_coder/cli/main.py` — `main()`, right after `args = parser.parse_args()`.
- `src/mcp_coder/cli/commands/init.py` — `execute_init`, `_GENERIC_REMINDER`.
- `tests/cli/commands/test_init.py`, `tests/cli/test_main.py`.

## WHAT

`parsers.py`:

```python
init_parser.add_argument("--just-skills", action="store_true",
    help="Deploy skills, agents and knowledge base only; skip config creation")
init_parser.add_argument("--update", action="store_true",
    help="Overwrite deployed .claude/ files that differ from the bundled copy; "
         "never deletes; prints one line per file")
init_parser.add_argument("--dry-run", action="store_true",
    help="With --update: print the per-file plan and write nothing")
```

`main.py`:

```python
if args.command == "init" and args.dry_run and not args.update:
    parser.error("--dry-run requires --update")
```

`_GENERIC_REMINDER` second line (worded to hold in every mode, since the reminder is printed
after default, `--update` and `--dry-run` runs alike):

```python
"Default init keeps existing files; refresh them with "
"'mcp-coder init --just-skills --update' (preview with --dry-run).",
```

## HOW / ALGORITHM — `execute_init` step 2

```
update = getattr(args, "update", False); dry_run = getattr(args, "dry_run", False)
source_dir = _find_claude_source_dir()
if _is_mcp_coder_repo(project_dir):
    if update: logger.error("--update refuses to run in the mcp-coder repository: its .claude/ is the bundled source"); return 1
    logger.info("Skipping deploy: running inside mcp-coder source repo")
else:
    python = _is_python_toolkit(project_dir)
    if update: _update_skills(source_dir, project_dir, skip_python=not python, dry_run=dry_run)
    else: added, skipped = _deploy_skills(...); log "Skills: %d added, %d skipped"   # unchanged
    if not python: log _GENERIC_REMINDER
    if dry_run: return 0          # skip gitignore, session logs, .mcp-file-access, config
```

The refusal returns before any write (gitignore, file access, config).

## DATA

Exit codes: refusal → 1; dry run → 0; otherwise unchanged.

## Tests (write first)

`test_init.py`:
- `TestInitParser`: `init` defaults → `update is False`, `dry_run is False`;
  `init --just-skills --update --dry-run` sets all three.
- update via `execute_init` (`Namespace(..., just_skills=True, update=True, dry_run=False)`,
  so the config step never runs): a differing target file is overwritten, return 0.
- dry run via `execute_init` (`update=True, dry_run=True`, `just_skills=False`, patch
  `create_default_config`): return 0, the differing file is unchanged, no `.gitignore` and no
  `.mcp-file-access` created, `create_default_config` not called.
- self-guard: project with `src/mcp_coder/__init__.py`; `update=True` with `dry_run` False and
  True → return 1, error logged, no `.claude/`, `.gitignore` or `.mcp-file-access` created.

`tests/cli/test_main.py`:
- `patch("sys.argv", ["mcp-coder", "init", "--dry-run"])` → `main()` raises `SystemExit` with
  code 2.
