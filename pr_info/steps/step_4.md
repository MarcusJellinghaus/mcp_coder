# Step 4 — `/issue_approve` parks natively blocked issues; skill-table test; supervisor note

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly. Write the skill-table test first, then edit `.claude/skills/issue_approve/SKILL.md` and `.claude/skills/issue_analyse_supervisor/SKILL.md`. Leave `.claude/agents/issue-approver.md` unchanged. Run format, pylint, mypy and the fast pytest set; all must pass. Make one commit.

## Goal

`/issue_approve`, and through the `issue-approver` agent `/issue_analyse_supervisor` too, sets `status-01b` when the issue has a readable open native blocker. Its targets mirror `labels.json`, enforced by a test.

## WHERE

- `tests/config/test_issue_approve_skill_table.py` (new)
- `.claude/skills/issue_approve/SKILL.md`
- `.claude/skills/issue_analyse_supervisor/SKILL.md` (the "After approval the issue leaves analysis" bullet)

## WHAT (test)

```python
REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL = REPO_ROOT / ".claude" / "skills" / "issue_approve" / "SKILL.md"
_ROW_RE = re.compile(r"^\s*\| `([^`]+)` \| `([^`]+)` \| (?:`([^`]+)`|—) \|\s*$", re.MULTILINE)

def test_header_present() -> None: ...  # "| current | next | next when blocked |" in the file
def test_table_equals_labels_json() -> None:
    rows = [(c, n, b or None) for c, n, b in _ROW_RE.findall(SKILL.read_text(encoding="utf-8"))]
    assert sorted(rows, key=str) == sorted(get_promotions(load_labels_config(get_labels_config_path())), key=str)
```

(`findall` returns `""` for the unmatched optional group; `or None` maps it.) Make sure no other table in SKILL.md matches `_ROW_RE`; the report table's rows don't start with a backticked status.

## HOW — `issue_approve/SKILL.md`

Step 1: "step 3 uses them for the promotable check" → "step 3 uses them, with the `Blocked by:` line, to pick the target".

Step 3, new table:

```
| current | next | next when blocked |
|---|---|---|
| `status-01:created` | `status-02:awaiting-planning` | `status-01b:analysed-awaiting-blocker` |
| `status-01b:analysed-awaiting-blocker` | `status-02:awaiting-planning` | `status-01b:analysed-awaiting-blocker` |
| `status-04:plan-review` | `status-05:plan-ready` | — |
| `status-07:code-review` | `status-08:ready-pr` | — |
```

Then add a sentence: "The table mirrors `promotes_to` / `promotes_to_when_blocked` in mcp-coder's `labels.json` (a test keeps them equal); it is kept here because the skill runs in repos without that file."

Step-3 bullets:
- Keep: more than one status label / status not in the table → "nothing to approve …".
- **Pick the target.** If "next when blocked" is `—`, the target is next. Otherwise read the `Blocked by:` line from step 1; each readable blocker shows `#N (open)` / `owner/repo#N (closed)`.
  - No `Blocked by:` line, or every listed blocker `(closed)` with no unreadable ones → target = next.
  - At least one listed blocker `(open)`, even with `(+K not readable)` → target = next when blocked; remember the open blockers.
  - No listed blocker open but some unreadable (`(+K not readable)`, `none readable (N total)`) → don't change the status. Report "not approved: blockers not readable (`<line>`) — a human must resolve" and stop.
  - `unknown (lookup failed)`, or only `N total` (rate-limited) → don't change the status. Report "not approved: blocker lookup failed (`<line>`)" and stop.
  - Ignore labels (`blocked`, `wait`, `Overview`, …) never change the target.
- Target equals current (`status-01b` still blocked) → don't call; report "not promoted: still blocked by <open blockers>".
- Otherwise call `github_issue_set_status(number=<issue_number>, status=<target>, from_status=<current>)`, plus `reference_name` for cross-repo. Keep the "Do **not** also comment `/approve`" sentence.

Step 4 report table:
- Success row → `<current> → <target>`, with ` (blocked by #N, …)` appended when the target is the "next when blocked" one.
- New row: result contains `Label` … `not found` → retry the same call once with `refresh_labels=True`. If the retry succeeds, report as success; otherwise "approval failed: <result verbatim>" and stop.
- "Anything else" row: drop "(incl. `Label … not found`, …)" and "no retry" from it — it now covers results other than the guard refusal and label-not-found. Keep "no `/approve` fallback".

## HOW — `issue_analyse_supervisor/SKILL.md`

Rewrite the bullet "**After approval the issue leaves analysis — do not touch the body again.**" so it no longer contradicts the 01b path:
- Scope the no-edit rule to issues approved to `status-02`: "**After approval to `status-02` the issue leaves analysis — do not touch the body again.**" Keep the `status-02` → `status-03` sentence and the "no safe window / post a comment / tell the user" rule for 02.
- Add: "If the issue had an open native blocker, approval sets `status-01b:analysed-awaiting-blocker` instead: it waits for the blocker and is not planned. Leave its body untouched only until its re-analysis session — `/issue_analyse_supervisor`, opened once the last open blocker has closed — which may rewrite the body and then approves it to `status-02`."

The rest of the bullet stays.

## DATA

The approval outcome strings are listed above; there are no code data structures in this step.
