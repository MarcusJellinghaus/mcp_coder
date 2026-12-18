# Step 2 — Yellow wording

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Change the yellow texts of the legend and of the per-row label reason; red and dark red stay as they are.
Tests first, then code and docs. One commit.

## WHERE
- `src/mcp_coder/hub/core/assess/attention.py` — `LABEL_REASONS["yellow"]`.
- `src/mcp_coder/hub/ui/legend.py` — `LEVEL_SENTENCES[Attention.YELLOW]`.
- `tests/hub/core/assess/test_attention.py` — expectations `f"{S71}: automation handles it"` (~line 150) and `f"{S82}: automation handles it"` (~line 225).
- `tests/hub/ui/test_legend.py` — add one assertion for the new sentence.
- `docs/hub/requirements.md` — R-45.
- `src/mcp_coder/config/labels_schema.md` — the `attention` row (`yellow (automation handles it)`).

## WHAT
- `LABEL_REASONS["yellow"] = "the bot is fixing it"` (shown as `"<status>: the bot is fixing it"`, only used by status-71/72/81/82).
- `LEVEL_SENTENCES[Attention.YELLOW] = "keep an eye on it. The bot is fixing something, or something small needs a look (e.g. nobody assigned, untrusted issue body, sessions unknown)"`.
  The legend renders it after the "Yellow" swatch cell, so the row reads "Yellow: keep an eye on it. …".
- Unchanged: `LEVEL_SENTENCES[RED]`, `[DARK_RED]`, `LABEL_REASONS["red"]`, `["dark_red"]`, and `LEVEL_EXAMPLES` (owned by #1919).
- R-45: yellow = keep an eye on it — the bot is fixing something (status 71/72/81/82; on status-10 a merge conflict or failing CI that the coordinator escalates, only while Launch bot runs, else red), or something small needs a look (e.g. nobody assigned, local work in the session folder, untrusted issue body, sessions unknown, all sub-issues closed). Keep the existing "never on PR rows" sentence.
- `labels_schema.md`: `yellow` (keep an eye on it; the bot is fixing it).

## TDD
1. Change the two `test_attention.py` expectations to `"…: the bot is fixing it"`; in `test_legend.py::test_legend_text` add `"keep an eye on it"` and `"The bot is fixing something"` to the expected texts, and assert `"automation handles it"` is no longer in the HTML — fail.
2. Change the two constants and the docs — pass.

## DATA
Constants only.
