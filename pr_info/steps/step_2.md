# Step 2: the epic-run-operator hook denies any other Bash call

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> TDD: split and update the hook tests first, then change the hook and its docstrings, then the
> `agent-permissions.md` passage. Keep the script name. Run the project's checks, then make one commit.

## Goal

For `tool_name == "Bash"`, any command other than the three merge-pr shapes is denied with a reason. This
includes malformed Bash payloads. Allowed MCP tools and merge-pr commands stay allowed. Other tools and
unreadable stdin keep abstaining.

## WHERE

- `tests/tools/hooks/test_epic_run_operator_allow.py`
- `tools/hooks/epic_run_operator_allow.py`
- `docs/repository-setup/agent-permissions.md`

## WHAT

### Tests first (`tests/tools/hooks/test_epic_run_operator_allow.py`)

- `test_decide_allows`: unchanged.
- New `test_decide_denies(payload: object) -> None`:
  - parametrized with **every Bash case** currently in `test_decide_abstains`, including
    `{"tool_name": "Bash"}`, `_bash(12)` and `{"tool_name": "Bash", "tool_input": "mcp-coder gh-tool merge-pr 12"}`;
  - plus one new case, `_bash("echo waiting")`: the read-only command that got through in the incident;
  - asserts `hook.decide(payload) == hook.DENY`.
- `test_decide_abstains`: keeps only the non-Bash cases,
  `{"tool_name": "mcp__mcp-workspace__git_push", "tool_input": {}}` and `[]`. It still asserts `is None`.
- Rename `test_main_refused_payload_prints_nothing` → `test_main_refused_payload_prints_deny`. Same input
  (`_bash("gh pr merge 12")`), and it asserts:
  ```python
  assert code == 0
  decision = json.loads(out)
  assert decision == hook.DENY
  assert decision["hookSpecificOutput"]["permissionDecisionReason"]
  ```
- `test_main_allowed_payload_prints_allow` and `test_main_unreadable_input_prints_nothing`: unchanged.

### Hook (`tools/hooks/epic_run_operator_allow.py`)

New constant next to `ALLOW`. The reason text is the issue's wording, verbatim:
```python
DENY: dict[str, object] = {
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            "epic-run-operator may run only the merge-pr command of its launch prompt"
        ),
    }
}
```

`decide(payload: object) -> dict[str, object] | None`. The signature is unchanged.

ALGORITHM:
```
if payload is not a dict            -> None
tool_name in ALLOWED_TOOLS          -> ALLOW
tool_name != "Bash"                 -> None
command = tool_input.get("command") if tool_input is a dict else None
command is str and a pattern fullmatches -> ALLOW
otherwise                           -> DENY
```

`main()` keeps its code: it writes `json.dumps(decision)` when the decision is not None and always returns 0.

Docstrings:
- **Module docstring**: replace "Anything else gets no decision, so Claude Code falls back … The hook never
  blocks: it only allows or abstains, and always exits 0." with the following points:
  - Any other Bash command, a malformed Bash payload included, is denied with a reason. Without a decision,
    Claude Code's normal permission handling would auto-accept a read-only command such as `echo`, or run one
    matching an inherited allow rule.
  - Other tools and unreadable input get no decision.
  - The allowed tools are never blocked.
  - Every decision is a JSON object on stdout with exit 0, never exit 2.
  - Also: "an allow is a JSON object on stdout" → "a decision is a JSON object on stdout".
- **`decide`**: the summary becomes "Return the decision for a hook payload, or None to abstain." The Returns
  section says: `ALLOW` for an allowed MCP tool or an exact redirected merge-pr command; `DENY` for any other
  Bash payload; else None.
- **`main`**: Returns becomes "Always 0: a deny is a JSON decision on stdout, not exit 2."

### Docs (`docs/repository-setup/agent-permissions.md`, "The allow hook" → script hook paragraph)

Replace:
> Anything else → no output, exit 0 → no decision: the call prompts, and a background agent's prompt is denied.

with this content:
> Any other `Bash` call, a malformed one included, is denied with a reason: JSON with
> `permissionDecision: "deny"` on stdout, exit 0. Without that, normal permission handling would auto-accept a
> read-only command such as `echo`. Other tools get no decision.

Leave the rest of the file as it is. The table, the intro sentence and the "does not run everywhere" caveat stay
accurate: where the hook doesn't run, the old prompt/deny fallback applies.

## DATA

`decide` returns `ALLOW`, `DENY` (both `dict[str, object]` with a `hookSpecificOutput` key) or `None`.

## Done when

- The deny, abstain, allow and main tests pass.
- The hook, its docstrings and the doc passage describe deny, not "prompts".
- One commit.
