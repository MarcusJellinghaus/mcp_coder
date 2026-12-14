# Step 4 — Move the vscodeclaude docstring into `docs/coordinator-vscodeclaude.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Move the design content of the 246-line docstring of
> `src/mcp_coder/workflows/vscodeclaude/__init__.py` into a new section of
> `docs/coordinator-vscodeclaude.md` as-is, apply only the three listed fixes, and
> replace the docstring with a short one in the `Responsibility:` / `Not here:` format
> that links to the doc. Do not re-verify the matrix against the code. One commit.

## WHERE

- Modify: `docs/coordinator-vscodeclaude.md`
- Modify: `src/mcp_coder/workflows/vscodeclaude/__init__.py` (docstring only; imports and
  `__all__` unchanged)

## Tests

None (documentation move). `tests/workflows/vscodeclaude/test_issues_branch_requirements.py`
cites "doc scenario 5/7" — keep the scenario numbers 1–8.

## WHAT — doc

Add `### Session decision rules` under `## How It Works`, after `### Session States`,
with these subsections, moved as-is from the docstring:

- `#### Branch rules` — opens with fix 3's link and one-line rule (this replaces the
  docstring's "Session Lifecycle Rules" block, see below); then per-status branch handling (01 falls back to `main`; 04/07
  require exactly one linked branch; multiple linked branches → `!! Multi-branch`);
  restart behaviour (`git fetch origin` always; status change 01→04 auto-switch when
  clean); intervention sessions follow the same rules.
- `#### Restart verification` — the numbered steps 1–5 incl. `!! No branch`, `!! Dirty`,
  `!! Git error`.
- `#### Status indicators` — the indicator list.
- `#### Decision matrix` — launch, restart and status-display tables, the
  Blocked/Native note.
- `#### Priority order` — the six-item list.
- `#### Scenarios` — scenarios 1–8, numbers kept.
- `#### State transitions` — the tree block.

Drop (the doc already covers it): "Cleanup Behavior", "Dirty Folder Protection", and the
"Ineligible: …" line.

"Session Lifecycle Rules" block (docstring lines 5–8), part by part:
- "Sessions are created for issues at human_action statuses with commands" → dropped;
  fix 3's one-line rule states the same.
- "Eligible statuses: 01/04/07" → replaced by fix 3 (link + one-line rule), placed at the
  top of `#### Branch rules`.
- "Ineligible: …" → dropped (see above).

Exactly three fixes, nothing else:
1. Indicators use `->` as `workflows/vscodeclaude/status.py` emits: `→ Restart`,
   `→ Delete (with --cleanup)`, `→ Needs branch`, `→ Create and start` become
   `-> …` everywhere in the moved text. Arrows that are not indicator text
   (e.g. "VSCode running → (active)", `├─►`) stay.
2. The dirty definition becomes a link to [Session States](#session-states). The
   "any output from `git status --porcelain`" line goes with the dropped "Dirty Folder
   Protection" section; in the moved Restart verification step 2c, "Check repo dirty
   (git status --porcelain)" becomes "Check repo dirty (see
   [Session States](#session-states))". No `git status --porcelain` dirty definition
   remains in the moved text.
3. The eligible-status list (01/04/07 only) is replaced by a link to
   [Issue Selection](#issue-selection) and one line: sessions open for labels with
   category `human_action` in `labels.json` (`get_human_action_labels()` in
   `workflows/vscodeclaude/issues.py`).

Other indicator spellings stay as the docstring has them (e.g. `!! Dirty`).

## WHAT — package docstring (≤ ~15 lines)

```python
"""Session orchestration for vscodeclaude: one VSCode/Claude session per issue.

Responsibility:
    Prepares, launches, restarts and cleans up VSCode sessions for issues that
    need human action. Branch rules, decision matrix, scenarios and state
    transitions: docs/coordinator-vscodeclaude.md ("Session decision rules").

Not here:
    - Starting Jenkins jobs for bot statuses → `workflows.coordinator`
    - Showing sessions in the hub window → `hub`
"""
```

## ALGORITHM / DATA

None.

## Done when

- `workflows/vscodeclaude/__init__.py` docstring is under ~15 lines.
- `docs/coordinator-vscodeclaude.md` holds the decision matrix and scenarios 1–8.
- The project's checks pass.
