# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`src/mcp_coder/hub/ui/filter_popup.py:114` — medium — The popup search matches against the item's display text, which includes the count suffix (`"label (N)"`). Typing a digit or `(` matches values only because of their count, e.g. "1" shows every value whose count contains a 1. Match against the stored value instead (`VALUE_ROLE`, with "(Blanks)" for `""`).

`src/mcp_coder/hub/ui/filter_header.py:139` — medium — The event filter swallows a left release over a glyph even when the press was not on that glyph (the `_pressed != section` branch still returns `True`). Examples: a label press dragged onto the glyph, or a resize drag ending on a glyph. QHeaderView then never gets that release, so the click-to-sort is lost or the resize ends without its release. Only consume the release when `self._pressed == section`; otherwise reset `_pressed` and return `False`.

**Decisions**:

tasks

- In src/mcp_coder/hub/ui/filter_popup.py (~line 114), make the search filter match against the item's stored value (VALUE_ROLE, using "(Blanks)" for the empty-string value) instead of the display text that includes the "(N)" count suffix; add a test that typing a digit does not match values only through their count.
- In src/mcp_coder/hub/ui/filter_header.py (~line 139), only consume (return True) a left-button release over a glyph when self._pressed == section; otherwise reset self._pressed and return False so QHeaderView receives the release (sort click / resize end). Add a test covering a press elsewhere followed by a release over the glyph.

**Changes**:

applied
applied
applied
