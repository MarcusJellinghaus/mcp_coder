"""Footer segment: the number of active column filters.

Imports only ``..model`` and ``.base``: ``..columns`` would import ``publish``
and close a cycle, so the tooltip names column ids, not headers.
"""

from __future__ import annotations

from ..model import FooterItem, HubSnapshot
from .base import FooterSegment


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


FILTERS_ACTIVE_SEGMENT = FooterSegment(
    "filters_active", 60, render_filters_active, "right"
)
