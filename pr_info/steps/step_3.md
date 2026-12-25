# Step 3 — COORDINATOR section: probes, module, wiring

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1 and 2 are done. Write the tests first, then the code. Use probes only; do not patch
names in the verify modules (`test_no_patch_targets.py` enforces it). One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify/probes.py`
- `src/mcp_coder/cli/commands/verify/coordinator_section.py` (new)
- `src/mcp_coder/cli/commands/verify/command.py`
- `tests/cli/commands/verify/conftest.py`
- `tests/cli/commands/verify/test_coordinator_section.py` (new)

## WHAT

`probes.py` — three new `VerifyProbes` fields, wired in `real_probes`:

```python
repository_identifier: Callable[[Path], RepoIdentifier | None]  # get_repository_identifier
has_repo_sections: Callable[[], bool]                            # repo_config.has_repo_sections
resolve_repo_section: Callable[[str], RepoSection]               # repo_config.resolve_repo_section
```

`coordinator_section.py`:

```python
def print_coordinator_section(
    project_dir: Path,
    references: list[AcceptedReference],
    probes: VerifyProbes,
    out: SectionBuilder,
) -> None:
    """Print COORDINATOR: this repo, then each reference with a known owner/repo."""
```

## HOW

- `probes.py`: import `get_repository_identifier` from `....mcp_workspace_git`,
  `RepoIdentifier` from `....mcp_workspace_github`, `RepoSection`, `has_repo_sections`,
  `resolve_repo_section` from `....utils.repo_config`.
- `coordinator_section.py`: imports `RepoSectionNotFoundError` from `....utils.repo_config`,
  `Row`, `STATUS_SYMBOLS`, `SectionBuilder` from `....utils.verify_render`, `VerifyProbes`
  from `.probes`, `AcceptedReference` from `.file_access`.
- `command.py`: `references = _print_file_access_section(...)`; call
  `print_coordinator_section(project_dir, references, probes, out)` right before
  `print_jenkins_sections(probes, out)`.
- `conftest.py` `fake_probes` defaults:
  `repository_identifier=MagicMock(return_value=None)`,
  `has_repo_sections=MagicMock(return_value=False)`,
  `resolve_repo_section=MagicMock(side_effect=RepoSectionNotFoundError("no section"))`.

## ALGORITHM

```
try:
    if not probes.has_repo_sections(): return
    ident = probes.repository_identifier(project_dir)
    targets = [("this repo", ident.full_name if ident else None)] + [(n, f) for n, _p, f in references]
    rows = []
    for label, full in targets (skip full is None):
        try: rows.append(Row(label, OK, f"section {probes.resolve_repo_section(full).name}"))
        except RepoSectionNotFoundError:
            rows.append(Row(label, WARN, f"no [coordinator.repos.*] section for {full}: not watched, merged or dispatched", wrap=True))
except ValueError: return          # broken config; subclass is caught first, inside the loop
if rows: out.section("COORDINATOR", rows)
```

## DATA

`Row`s with `STATUS_SYMBOLS["success"]` / `STATUS_SYMBOLS["warning"]`. Never `failure`.

## TESTS

`tests/cli/commands/verify/test_coordinator_section.py` (call `print_coordinator_section`
with `fake_probes(...)` overrides and a `RecordingSectionBuilder`, read `capsys`):
- match → `this repo [OK] section mcp_coder`; `resolve_repo_section` called with `owner/repo`
- no match → `[WARN] no [coordinator.repos.*] section for o/r: not watched, merged or dispatched`
- order: `this repo` first, then references in list order; rows aligned
  (`_assert_section_aligned`)
- every target has a section → no `[WARN]`
- origin `None` → no `this repo` row; reference with `None` owner/repo → no row
- no references → only `this repo`
- parametrized "no section printed": `has_repo_sections` False; no rows (origin `None`,
  no references); `has_repo_sections` raises `ValueError`; `resolve_repo_section` raises a
  plain `ValueError`
- wiring through `run_verify`:
  - lookup fake returns `[("ref", path, "o/r")]` → a `ref` row appears (references reused,
    lookup called once)
  - COORDINATOR header comes before JENKINS (fake `verify_jenkins` returning
    `({"server": {"ok": True, "value": "reachable"}, "overall_ok": True}, {})`)
  - COORDINATOR printed when JENKINS is absent (default `({}, {})`)
  - a `[WARN]` row leaves exit code 0

`tests/cli/commands/verify/test_probes.py` needs no change (checks every real probe is callable).

Slow / integration tests: `tests/integration/test_verify_llm_integration.py` (`llm_integration`)
uses the real probes; not run for this step — the rows cannot fail verify.
