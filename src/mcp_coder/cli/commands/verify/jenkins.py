"""JENKINS and JENKINS JOBS sections of the verify command (rendering only)."""

from ....utils.verify_render import STATUS_SYMBOLS, SectionBuilder
from .formatting import _format_section
from .probes import VerifyProbes


def print_jenkins_sections(probes: VerifyProbes, out: SectionBuilder) -> None:
    """Print JENKINS and JENKINS JOBS; each is omitted when its result is empty.

    Both results are empty when ``[jenkins]`` is not configured.

    Args:
        probes: Supplies ``verify_jenkins``.
        out: Builder the sections are written through.
    """
    jenkins_result, jenkins_jobs_result = probes.verify_jenkins()
    if jenkins_result:
        out.section("JENKINS", _format_section(jenkins_result, STATUS_SYMBOLS))
    if jenkins_jobs_result:
        out.section(
            "JENKINS JOBS", _format_section(jenkins_jobs_result, STATUS_SYMBOLS)
        )
