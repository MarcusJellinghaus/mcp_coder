# Step 6: Remove `skip_github_install`

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`, then implement step 6.
> Write or adapt the tests first, then the source. `--skip-overrides` on `mcp-coder setup`
> and `install` stays.

## TESTS (first)
- `test_session_spec.py`: add (if not covered) that a spec file still containing
  `skip_github_install` loads. Session folders on disk have that key.
- `test_intervention.py`: delete `TestSkipGithubInstallWiring`.
- `test_startup_script_github.py`, `test_session_setup_*.py`, `test_session_launch.py`,
  `test_eligible_launch.py`, `test_cycle*.py`, `tests/hub/core/cycles/test_interactive_launch.py`,
  `tests/hub/core/actions/test_sessions_open.py`: remove the argument and the
  `skip=True` cases.

Slow / integration: none.

## WHERE / WHAT
Remove the parameter / field / branch:
- `wf/types.py` (`SessionSpec` field), `wf/session_setup.py` (`--skip-overrides` append)
- `wf/startup_script.py`, `wf/session_launch.py`, `wf/eligible_launch.py`
- `wf/intervention.py`:
  ```python
  def run_intervention(repo_name: str, issue_number: int,
                       vscodeclaude_config: VSCodeClaudeConfig) -> int
  ```
- `wf/cycle.py` (`run_launch_cycle`, `_launch_for_repos`)
- `hub/core/cycles/interactive_launch.py`, `hub/core/cycles/interactive_ops.py`,
  `hub/core/actions/sessions.py`

## HOW / ALGORITHM / DATA
The value was always `False` for the hub, so behaviour does not change. The spec loader
already ignores unknown keys; leave it as it is.
