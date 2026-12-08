# Step 6 — Docs: `--no-launch` lists and data-model §5.2

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`
> exactly. Docs only — no code or tests. Run format and pytest (fast marker
> set, `-n auto`) to confirm nothing else changed; commit once.

## WHERE

- `docs/hub/open-decisions.md` — row D-26
- `docs/hub/architecture.md` — the "Flags only for …" bullet in the runtime
  section (`--no-launch` … "F1 and F4 honour it")
- `docs/hub/data-model.md` — §5.2 "Label writes by hub actions", step 3

## WHAT

1. D-26: "honoured by F1 and F4" → "honoured by F1, F4 and F9 (Merge is hidden
   and refused under `--no-launch`)".
2. architecture.md: "F1 and F4 honour it" → "F1, F4 and F9 honour it".
3. data-model.md §5.2 step 3: "Clear the issue's `RowMemory.pending_label`" →
   "Set the issue's `RowMemory.refreshed_at` (clears F2's `pending_label`
   overlay)"; keep the rest of the sentence ("re-read the cache files …").

## HOW / ALGORITHM / DATA

Text edits only; keep each line's surrounding wording. Search for the quoted
strings first; if one is not found verbatim, edit the sentence that carries
the same meaning.
