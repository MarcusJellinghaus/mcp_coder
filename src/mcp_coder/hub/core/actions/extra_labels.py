"""Label groups… (View menu): the dialog's input.

``extra_labels_dialog`` is global, like ``add_favourite_dialog``: it hands
the dialog the labels to offer and the saved choice; the dialog does the
write through ``engine.set_extra_labels``. Nothing is written to GitHub.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from mcp_coder.config.label_config import non_status_labels
from mcp_coder.mcp_workspace_github import IssueData

from ..model import RowView
from ..results import ActionResult
from ..rows.extra_labels import EXTRA_LABELS_KEY, clean_extra_labels
from .base import Action, ActionContext
from .menu import _always


@dataclass(frozen=True)
class ExtraLabelsPayload:
    """What the Label groups… dialog offers: the checklist and the saved choice."""

    labels: tuple[str, ...]
    """Checklist, sorted casefolded."""
    chosen: tuple[str, ...]
    """Saved ``view.extra_labels``, cleaned."""


def label_choices(issues: Iterable[IssueData], saved: Sequence[str]) -> tuple[str, ...]:
    """Return the non-status labels of ``issues`` plus ``saved``.

    Deduplicated and sorted casefolded; saved spellings win over the issues'.
    A saved label stays listed when no cached issue carries it, so it can be
    unticked.
    """
    seen: dict[str, str] = {}
    for name in saved:
        seen.setdefault(name.casefold(), name)
    for issue in issues:
        for name in non_status_labels(issue["labels"]):
            seen.setdefault(name.casefold(), name)
    return tuple(seen[key] for key in sorted(seen))


def _extra_labels_dialog(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the Label groups… dialog's input; changes nothing.

    The snapshot holds the shown repos' cached issues only, so the checklist
    offers their labels.

    Returns:
        An ok result whose payload is an ``ExtraLabelsPayload``.
    """
    del row
    saved = clean_extra_labels(ctx.settings.get(EXTRA_LABELS_KEY, []))
    payload = ExtraLabelsPayload(
        labels=label_choices(ctx.snapshot.issues.values(), saved),
        chosen=tuple(saved),
    )
    return ActionResult(ok=True, payload=payload)


EXTRA_LABELS_DIALOG = Action(
    id="extra_labels_dialog",
    label="Label groups…",
    order=65,
    scope="global",
    applies=_always,
    run=_extra_labels_dialog,
)
