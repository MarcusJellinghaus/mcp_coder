"""Footer segments: active column filters and rows hidden by the Show buttons.

``filters_active`` counts the active column filters; ``hidden_by_show`` counts
the scope rows a Show button hides.

Imports only ``..model`` and ``.base``: ``..columns`` would import ``publish``
and close a cycle, so the tooltip names column ids, not headers.
"""

from __future__ import annotations

from ..model import FooterItem, HubSnapshot
from .base import FooterSegment

_HIDDEN_BY_SHOW_TIP = (
    "Rows hidden by the Show buttons (Bot, Human, Unassigned); "
    "column filters not counted"
)


def render_filters_active(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the count of active column filters.

    Returns:
        ``N filter(s) active`` with the filtered column ids, sorted, as
        tooltip; ``None`` without filters.
    """
    ids = sorted(snapshot.column_filters)
    if not ids:
        return None
    count = len(ids)
    text = f"{count} filter{'s' if count != 1 else ''} active"
    return FooterItem(text, "Filtered columns: " + ", ".join(ids))


def render_hidden_by_show(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the count of scope rows hidden by the Show buttons.

    Returns:
        ``N row(s) hidden by Show``; ``None`` when no row is hidden.
    """
    count = snapshot.hidden_by_show
    if count <= 0:
        return None
    text = f"{count} row{'s' if count != 1 else ''} hidden by Show"
    return FooterItem(text, _HIDDEN_BY_SHOW_TIP)


FILTERS_ACTIVE_SEGMENT = FooterSegment(
    "filters_active", 60, render_filters_active, "right"
)
HIDDEN_BY_SHOW_SEGMENT = FooterSegment(
    "hidden_by_show", 61, render_hidden_by_show, "right"
)
