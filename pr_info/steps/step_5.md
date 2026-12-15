# Step 5 — Move `verify_jenkins` to `jenkins_operations`

Read `pr_info/steps/summary.md` first (design change 4). Pure move per
`.claude/knowledge_base/refactoring_principles.md`: the Jenkins probes belong to `jenkins_operations`; the verify
package will only render.

## LLM prompt

> Implement step 5 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_5.md`.
> Pure move with the project's refactoring tools: `src/mcp_coder/cli/commands/verify_jenkins.py` →
> `src/mcp_coder/jenkins_operations/verify_jenkins.py`, its tests alongside. Only allowed edits. One commit.

## WHERE

- Move `src/mcp_coder/cli/commands/verify_jenkins.py` → `src/mcp_coder/jenkins_operations/verify_jenkins.py`
  (`move_module`, dest package `src/mcp_coder/jenkins_operations`).
- Move `tests/cli/commands/test_verify_jenkins.py` → `tests/jenkins_operations/test_verify_jenkins.py`
  (`move_file`); `_JENKINS = "mcp_coder.jenkins_operations.verify_jenkins"`; fix relative imports. Its
  `from .conftest import _render` would resolve to `tests/jenkins_operations/conftest.py`, which has no `_render`;
  replace it with `from tests.cli.commands.conftest import _render`.
- `tests/cli/commands/test_verify_jenkins_orchestration.py:9` — `move_file` does not rewrite
  `from tests.cli.commands.test_verify_jenkins import _BASE_URL, _DOCS`; change it by hand to
  `from tests.jenkins_operations.test_verify_jenkins import _BASE_URL, _DOCS`.
- `src/mcp_coder/cli/commands/verify.py` — import `verify_jenkins` from `...jenkins_operations.verify_jenkins`.
- `src/mcp_coder/jenkins_operations/client_base.py` — comment naming `cli.commands.verify_jenkins` → new name.

## WHAT

No signature changes: `verify_jenkins() -> tuple[dict[str, Any], dict[str, Any]]`.

## HOW

- Relative imports inside the moved module: `...jenkins_operations.client` → `.client`, `...utils.user_config` →
  `..utils.user_config`, etc.
- Module docstring: remove the "deliberate departure … verify.py is already close to the file-size limit" paragraph
  (stale comment, allowed edit).
- tach: `jenkins_operations` depends on `utils` only — the moved module imports only `jenkins_operations.*` and
  `utils.user_config`. If tach or import-linter rejects an import, write one line to `pr_info/.blocked.txt` and stop.
- Tests patching `mcp_coder.cli.commands.verify.verify_jenkins` keep working (`verify.py` still binds the name).
- Update the docstring of `tests/cli/commands/conftest.py::_neutral_jenkins_verify` and the vulture whitelist
  comment if they name the old module.

## ALGORITHM

None (move).

## DATA

Unchanged.

## Tests

Moved tests pass unchanged except patch-target strings and imports; test count unchanged.
