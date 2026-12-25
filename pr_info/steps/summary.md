# Summary — #1953 verify: COORDINATOR section warns about repos without a coordinator section

## Goal

`mcp-coder verify` gets a new report section, `COORDINATOR`, printed just before `JENKINS`.
One row for the repo verify runs in (`this repo`), then one per reference project of the
mcp-workspace server in `.mcp.json`:

```
=== COORDINATOR ===
  this repo       [OK]   section mcp_coder
  mcp-workspace   [OK]   section mcp-workspace
  AutoRunner      [WARN] no [coordinator.repos.*] section for MarcusJellinghaus/AutoRunner: not watched, merged or dispatched
```

A `[WARN]` row never changes the exit code. Field checks of the sections stay in CONFIG,
Jenkins job checks in JENKINS JOBS.

## Architectural / design changes

- **New config reader** `has_repo_sections()` in `src/mcp_coder/utils/repo_config.py`
  (same pattern as `configured_executor_jobs`). Tells "no sections at all" apart from
  "no matching section", without parsing the `RepoSectionNotFoundError` message (that
  message is a contract for `/epic_run`). Any entry under `[coordinator.repos]` counts.
- **Reference lookup carries `owner/repo`.** `_lookup_reference_projects`
  (`verify/file_access.py`) returns accepted references as 3-tuples
  `(name, path, owner/repo | None)`. `owner/repo` comes from
  `RepoIdentifier.from_repo_url(ref.url).full_name`; `None` without a URL or when parsing
  raises `ValueError` (caught inside the lookup). The raw URL — which can contain
  credentials — never leaves the lookup.
- **One lookup per run.** `_print_file_access_section` now returns the accepted references
  (`[]` when the lookup raised); `_run_verify` passes them on to COORDINATOR.
- **Three new `VerifyProbes` fields** (domain calls stay injectable, tests never read the
  real config or git checkout):
  - `repository_identifier` → `get_repository_identifier` (origin remote of the project dir)
  - `has_repo_sections` → `has_repo_sections`
  - `resolve_repo_section` → `resolve_repo_section` (same matching as `watch`:
    `owner/repo`, case-insensitive, HTTPS and `git@host:owner/repo`; host ignored)
- **New rendering module** `verify/coordinator_section.py` with
  `print_coordinator_section`. One list of `(label, owner/repo)` targets, one loop,
  one `try`:
  - `has_repo_sections()` false → no section;
  - plain `ValueError` (broken config) → no section;
  - `RepoSectionNotFoundError` → `[WARN]` row; match → `[OK] section <name>`;
  - targets without `owner/repo` get no row; no rows → no section.
  Independent of `[jenkins]`.

No change to how CONFIG, FILE ACCESS or JENKINS render. No new dependency.

## Files

Created:
- `src/mcp_coder/cli/commands/verify/coordinator_section.py`
- `tests/cli/commands/verify/test_coordinator_section.py`

Modified:
- `src/mcp_coder/utils/repo_config.py` — `has_repo_sections`
- `src/mcp_coder/cli/commands/verify/file_access.py` — 3-tuple lookup, returned references
- `src/mcp_coder/cli/commands/verify/probes.py` — three new fields, lookup type
- `src/mcp_coder/cli/commands/verify/command.py` — wiring before `print_jenkins_sections`
- `tests/utils/test_repo_config.py` — `has_repo_sections` tests
- `tests/cli/commands/verify/test_file_access.py` — 3-tuples, URL cases, return value
- `tests/cli/commands/verify/conftest.py` — defaults for the new probes
- `docs/cli-details.md` — verify: COORDINATOR section and its warning
- `docs/configuration/config.md` — `[coordinator.repos.*]`: what the sections are used for

## Steps

1. `has_repo_sections()` reader (+ tests)
2. Reference lookup returns `owner/repo`; FILE ACCESS returns accepted references (+ tests)
3. COORDINATOR section: probes, module, wiring (+ tests)
4. Docs
