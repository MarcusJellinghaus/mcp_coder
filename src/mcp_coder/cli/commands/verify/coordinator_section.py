"""COORDINATOR section of the verify command (rendering only)."""

from pathlib import Path

from ....utils.repo_config import RepoSectionNotFoundError
from ....utils.verify_render import STATUS_SYMBOLS, Row, SectionBuilder
from .file_access import AcceptedReference
from .probes import VerifyProbes


def print_coordinator_section(
    project_dir: Path,
    references: list[AcceptedReference],
    probes: VerifyProbes,
    out: SectionBuilder,
) -> None:
    """Print COORDINATOR: this repo, then each reference with a known owner/repo.

    Each row says whether a ``[coordinator.repos.*]`` section matches the
    repo's ``owner/repo``. A missing section is a warning only: the
    coordinator does not watch, merge or dispatch that repo. No section is
    printed without any ``[coordinator.repos.*]`` section, on a broken
    config, or when no target has a known ``owner/repo``.

    Args:
        project_dir: Workspace directory; its origin remote names this repo.
        references: Accepted ``(name, path, owner/repo or None)`` references.
        probes: Supplies ``has_repo_sections``, ``repository_identifier`` and
            ``resolve_repo_section``.
        out: Builder the section is written through.
    """
    rows: list[Row] = []
    try:
        if not probes.has_repo_sections():
            return
        ident = probes.repository_identifier(project_dir)
        targets: list[tuple[str, str | None]] = [
            ("this repo", ident.full_name if ident else None)
        ]
        targets.extend((name, full) for name, _path, full in references)
        for label, full in targets:
            if full is None:
                continue
            try:
                section = probes.resolve_repo_section(full)
            except RepoSectionNotFoundError:
                rows.append(
                    Row(
                        label,
                        STATUS_SYMBOLS["warning"],
                        f"no [coordinator.repos.*] section for {full}: "
                        "not watched, merged or dispatched",
                        wrap=True,
                    )
                )
                continue
            rows.append(
                Row(label, STATUS_SYMBOLS["success"], f"section {section.name}")
            )
    except ValueError:
        # Broken config: CONFIG reports it; the subclass is caught in the loop
        return
    if rows:
        out.section("COORDINATOR", rows)
