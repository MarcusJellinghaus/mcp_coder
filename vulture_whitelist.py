"""Vulture whitelist - false positives and intentionally kept code.

This file tells Vulture to ignore certain items that appear unused but are
intentionally kept for:
- API completeness (GitHub operations methods)
- Future use (base class attributes, convenience functions)
- False positives (TypedDict fields, pytest fixtures, argparse patterns)

Format: _.attribute_name (Vulture's attribute-style whitelist syntax)

Review this list periodically - items may become used or truly dead over time.
"""

# =============================================================================
# API COMPLETENESS - GitHub Operations
# =============================================================================
# These methods are tested but not called internally. Kept for complete API.

# issue_manager.py - Issue operations
_.get_issue_events
_.add_comment
_.edit_comment
_.delete_comment
_.close_issue
_.reopen_issue
_.get_available_labels

# pr_manager.py - Pull request operations
_.get_pull_request
_.list_pull_requests
_.close_pull_request
_.repository_name

# ci_results_manager.py - CI status operations
_.get_latest_ci_status
_.get_run_logs

# issue_branch_manager.py - Branch operations
_.delete_linked_branch

# github_operations - verification (re-exported via shim)
_.verify_github
_.CheckResult

# checks/file_sizes.py - shim re-exports of mcp_workspace.checks.file_sizes
_.count_lines
_.render_allowlisted

# =============================================================================
# API COMPLETENESS - IssueEventType Enum Values
# =============================================================================
# issue_manager.py lines 47-81 - GitHub API event type constants
_.LABELED
_.UNLABELED
_.CLOSED
_.REOPENED
_.ASSIGNED
_.UNASSIGNED
_.MILESTONED
_.DEMILESTONED
_.REFERENCED
_.CROSS_REFERENCED
_.COMMENTED
_.MENTIONED
_.SUBSCRIBED
_.UNSUBSCRIBED
_.RENAMED
_.LOCKED
_.UNLOCKED
_.REVIEW_REQUESTED
_.REVIEW_REQUEST_REMOVED
_.CONVERTED_TO_DRAFT
_.READY_FOR_REVIEW

# =============================================================================
# POTENTIAL FUTURE USE
# =============================================================================

# base_manager.py - Base class attributes for subclasses
_._repo_owner
_._repo_name

# =============================================================================
# FALSE POSITIVES - TypedDict Fields
# =============================================================================
# config/workflow_mapping.py - WorkflowConfig TypedDict fields
_.workflow
_.branch_strategy
_.next_label

# ci_results_manager.py - RunData TypedDict fields
_.workflow_path
_.commit_sha

# workflows/vscodeclaude/types.py - VSCodeClaudeSessionStore field
_.last_updated

# workflows/vscodeclaude/types.py - RepoVSCodeClaudeConfig fields
_.setup_commands_windows
_.setup_commands_linux
_.setup_commands_macos

# llm/types.py - UsageInfo TypedDict field (captured in raw_response but not
# displayed; see pr_info/steps/Decisions.md D9). Only referenced as a kwarg in
# _usage.py, which vulture cannot detect at 60% confidence.
_.cache_creation_input_tokens

# claude_code_cli.py - StreamMessage TypedDict fields describing Claude CLI
# stream-json output. Only accessed via string-literal dict keys
# (e.g. .get("total_cost_usd")), which vulture does not count as usage. The
# usages that previously suppressed these lived in the now-removed SDK/API path.
_.subtype
_.total_cost_usd
_.is_api_error_message

# =============================================================================
# FALSE POSITIVES - Argparse Pattern
# =============================================================================
# main.py - Standard argparse subparser pattern
_.help_parser
_.verify_parser

# =============================================================================
# FALSE POSITIVES - Pytest Fixtures
# =============================================================================
# test_execution_dir_integration.py - Fixture triggers skip logic
_.require_claude_cli

# test_copilot_integration.py - Fixture triggers skip logic
_.require_copilot_cli

# test_copilot_cli.py - @patch decorator requires accepting the mock parameter
_.mock_settings

# test_commit_push.py - @patch decorator parameters for push tests
_.mock_has_tracking

# coordinator/test_commands.py - @patch(apply_assessments) decorator parameter
_.mock_apply

# vscodeclaude/test_assessment_orchestration.py - @patch decorator parameters
# accepted but unused across many build_assessments tests
_.mock_ignore
_.mock_username
_.mock_git

# vscodeclaude/test_active_set_invariant.py + test_explain.py - build_assessments
# mock side_effect lambda param mirroring the (sessions, cached_issues_by_repo)
# call signature; receives the positional arg but is unused in the body
_.cached

# test_issue_manager_label_update.py - Fixture used for side effect (patching)
_._mock_git_repo

# test_workspace.py - Fixture used for side effect (monkeypatching get_vscodeclaude_config)
_.mock_vscodeclaude_config

# test_git_tool.py - Fixture used for side effect (patching get_git_diff_for_commit)
_.mock_get_git_diff_for_commit

# conftest.py - Autouse fixture to isolate MLflow artifacts from project root
_.isolate_mlflow_artifacts

# conftest.py - Autouse fixture making formatter resolution succeed in test dirs
_._resolvable_formatter

# conftest.py - Autouse fixture keeping real Claude settings out of tests
_._isolate_claude_settings

# conftest.py - Autouse fixture keeping the Jenkins log file out of tests
_._no_jenkins_build_url

# test_verify_project_section.py - Autouse fixture stubbing the toolkit registry
_._stub_toolkit

# cli/commands/conftest.py - Autouse fixture to mock _print_project_section
_._mock_print_project_section

# cli/commands/conftest.py - Autouse fixture to mock verify_config
_._mock_verify_config

# cli/commands/conftest.py - Autouse fixture to mock verify_github
_._mock_verify_github

# cli/commands/conftest.py - Autouse fixture to mock verify_git
_._mock_verify_git

# cli/commands/conftest.py - Autouse fixture to mock github_security_rows
_._mock_github_security_rows

# cli/commands/conftest.py - Autouse fixture to mock verify_file_access
_._mock_verify_file_access

# cli/commands/conftest.py - Autouse fixture keeping the smoke test's prompt_llm off the real LLM
_._mock_smoke_test_prompt_llm

# test_verify_file_access_section.py - Opt-in fixture restoring the real
# verify_file_access, pulled in via usefixtures("real_file_access")
_.real_file_access

# cli/commands/conftest.py - Autouse fixture clearing retired env vars so the
# CONFIG section width does not depend on the developer's environment
_._clear_retired_env_vars

# cli/commands/conftest.py - Opt-in fixture adding a toolkit item row (indent 6),
# pulled in via usefixtures("toolkit_with_ruff")
_.toolkit_with_ruff

# test_verify_orchestration.py - Autouse fixture to mock verify_github per class
_._mock_github

# jenkins_tools/conftest.py - Autouse fixture keeping watch_cli off the real log cache
_._no_log_cache

# test_verify_*.py - Autouse fixture to mock resolve_mcp_config_path
_._mock_resolve_mcp

# test_verify_*.py - Autouse fixture treating resolved .mcp.json as well-formed
_._mock_validate_mcp

# test_verify_integration.py - Autouse fixture defaulting langchain backend to None
_._mock_langchain_config

# cli/commands/conftest.py - Autouse fixture to mock resolve_claude_settings_path
_._mock_resolve_claude_settings_path

# cli/commands/conftest.py - Autouse fixture to mock enable_crash_logging
_._mock_enable_crash_logging

# cli/commands/conftest.py - Autouse fixture neutralising verify_jenkins so the
# verify tests never probe a real Jenkins from a developer machine with
# [jenkins] configured
_._neutral_jenkins_verify

# test_verify_jenkins_orchestration.py - Per-class autouse fixture overriding
# the neutraliser above with a configured (both-sections-pass) result, so
# TestJenkinsOrchestration can assert where the sections print
_._live_jenkins_verify

# test_diagnostics.py - Fixture supplying the hostile Jenkins 403 error page
_.fixture_access_denied_html

# test_langchain_integration.py - Module-level pytest marker assignment
_.pytestmark

# langchain/conftest.py - Autouse session fixture for mocking langchain modules
_._mock_langchain_modules

# test_crash_logging.py - Autouse fixture to reset crash_logging module state
_._isolate_crash_logging_state

# test_ssl_setup.py - Autouse fixture to reset ssl_setup._injected module state
_._reset_injected

# implement/test_task_processing.py + test_task_progress_gate.py - Autouse fixture
# making the progress-gate after-read look like progress unless opted out
_._tracker_count_always_decreases

# implement/test_core_failure_routing.py - @patch decorator parameters for the
# round-cap tests (get_step_progress / run_finalisation must be patched, unused)
_.mock_step_progress
_.mock_finalisation

# workflows/create_pr/conftest.py - Autouse fixture defaulting branch-issue
# linkage validation to "not linked" so tests opt in with their own @patch
_._no_branch_issue_link

# workflows/create_pr/conftest.py - Autouse fixture giving phase B a current branch
_._phase_b_branch

# tests/workflows/implement/conftest.py, tests/workflow_utils/test_run_guarded.py
# and tests/workflow_utils/test_runtime.py - Autouse fixture stubbing
# failure_handling._branch_head so the shared failure-comment builder never
# calls real git
_._stub_branch_head

# tests/workflow_utils/test_runtime.py - Autouse fixture fixing the runtime clock
_._stub_time

# tests/workflows/create_plan/conftest.py - Autouse fixture keeping failure
# comments away from real git (_branch_head / get_diff_stat stubs)
_._no_git_in_failure_comments

# workflows/create_plan/test_output_lines.py - Only activated via @pytest.mark.usefixtures string
_.run_env

# tests/workflows/implement/conftest.py - Autouse fixture stubbing the per-task checks
_._stub_task_checks

# tests/workflows/implement/conftest.py - Autouse fixture stubbing the steps'
# get_latest_commit_sha so the CI check never reads real git
_._stub_head_sha

# tests/workflows/implement/test_core_workflow.py - Autouse fixture stubbing the final check
_._stub_final_check

# implement/test_check_loop_rescue.py, test_core_check_abort.py,
# test_core_final_check.py and test_task_processing_checks.py - Fixture
# registered via @pytest.fixture(name="mocks"), never requested by function name
_._mocks_fixture

# implement/test_core_failure_categories.py - Fixture registered via
# @pytest.fixture(name="wf"), never requested by function name
_._wf_fixture

# workflow_steps/test_merge.py, test_merge_alerts.py and test_pr_description.py -
# Fixture registered via @pytest.fixture(name="mocks"), never requested by function name
_._mocks

# tests/workflow_steps/rebase/test_git_only_or_reset.py - Fixture registered via
# @pytest.fixture(name="mocks"), never requested by function name
_.fixture_mocks

# workflow_steps/test_merge_reasons.py - Fixtures registered under alias
# name="pr_manager" / name="feedback", never requested by function name
_._pr_manager
_._feedback_mock

# cli/commands/test_issue_timeline.py - Fixtures registered under alias
# name="fake_load" / "resolve" / "identifier", never requested by function name
_.fake_load_fixture
_.resolve_fixture
_.identifier_fixture

# create_pr/test_failure_handling.py, test_create_pr_integration.py and
# create_pr/test_workflow.py - Autouse fixtures stubbing post-creation polling
# and the open-PR lookup so phase A runs without GitHub
_._mock_post_creation
_._mock_find_open_pr
_.mock_find_open_pr

# create_pr/test_failure_handling.py - Autouse fixture keeping the comment's
# Branch line away from real git
_._mock_branch_head

# workflow_steps/rebase/test_git_only.py - Autouse fixture patching the branch-moved check's git calls
_.mock_branch_check

# workflow_steps/test_commit.py - Autouse fixture reporting a dirty working tree
# so TestCommitChanges exercises the commit path, never requested by name
_._dirty_status

# workflow_steps/test_commit_label.py - Fixtures registered under alias
# name="mock_commit" / name="mock_generate", never requested by function name
_._mock_commit
_._mock_generate

# workflow_steps/test_merge_alerts.py - Fixture registered under alias
# name="gate", never requested by function name
_._gate

# workflow_steps/rebase/test_git_only_branch_moved.py - Only activated via @pytest.mark.usefixtures string
_.base_is_main

# workflows/create_pr/test_post_creation.py - Autouse fixture method, never requested by name
_.branch_moved

# workflows/create_pr/test_output_lines.py - Only activated via @pytest.mark.usefixtures string
_.phase_a_mocks
_.phase_b_mocks

# utils/test_toolkit_permissions.py - Fixture registered under alias name="perm_project"
_._perm_project

# cli/commands/test_verify_required_servers.py - Fixture registered under alias name="claude_mcp_list"
_._claude_mcp_list

# workflow_steps/rebase/test_command_toolkit_binding.py - Autouse fixture, never requested by name
_.command_toolkit_only

# workflow_steps/rebase/test_prompt.py - Only activated via @pytest.mark.usefixtures string
_.command_toolkit

# icoder/test_snapshots.py - Autouse fixture writing __snapshots__/versions.txt
# on --snapshot-update, never requested by name
_._record_rendering_versions

# icoder/test_snapshots.py - syrupy 7 compat: attribute set on
# pytest-textual-snapshot's SVGImageExtension, read by syrupy
_.file_extension

# =============================================================================
# API COMPLETENESS - CommandResult Dataclass Fields
# =============================================================================
# subprocess_runner.py - Fields set but not read; kept for complete result API
_.execution_error
_.runner_type

# =============================================================================
# FALSE POSITIVES - Mock Framework Attributes
# =============================================================================
# unittest.mock sets side_effect to configure mock behavior; framework uses it internally
_.side_effect

# Exception attribute set on PermissionError for testing - code under test reads this
_.filename

# Mock attribute assignment - simulating Path.rmdir behavior
_.rmdir

# =============================================================================
# FALSE POSITIVES - Additional Test Patterns
# =============================================================================
# Test fixtures, helper functions, and test data that appear unused but are used by pytest
_.temp_log_file
_.isolated_temp_dir
_.session_temp_dir
_.reset_logging
_.reset_workflow_context
_.cleanup_test_artifacts
_.mock_labels_config
_.git_repo_with_files
_.verify_git_state
_.mock_zip_content
_.mock_label_config
_.mock_git_operations
_.ask_function
_.set_response
_.fake_path
_.ALREADY_FORMATTED_CODE
_.ALREADY_SORTED_IMPORTS
_.some_attr
_.some_attribute
_.custom_field
_.user_id
_.request_id

# =============================================================================
# FALSE POSITIVES - Lazy Import Pattern
# =============================================================================
# workflow_utils/__init__.py - __getattr__ used for lazy imports to avoid circular imports
_.__getattr__

# =============================================================================
# FALSE POSITIVES - GitPython Mock Patterns
# =============================================================================
# test_base_branch.py - Mock attributes for GitPython's IterableList dual-access pattern
# These are set on MagicMock objects to simulate repo.heads iteration and indexing
_.__iter__
_.__getitem__
_.__setitem__
_.__enter__
_.__exit__
_.__aenter__
_.__aexit__

# =============================================================================
# FALSE POSITIVES - iCoder TUI (Textual Framework)
# =============================================================================
# Textual framework calls these methods via its component lifecycle and message system.
# They are registered/discovered by the framework, not called directly.

# icoder/core/commands/*.py - Command handlers registered in CommandRegistry
_.handle_clear
_.handle_help
_.handle_info
_.handle_quit
_.handle_color
_.handle_load
_.handle_display

# icoder/ui/app.py - Textual action binding (F2) invoked by name
_.action_open_last_unit_modal

# icoder/ui/widgets/detail_modal.py - Textual widget CSS + action binding (Ctrl+C)
_.DEFAULT_CSS
_.action_copy_selection

# icoder/ui/app.py - Textual styles set programmatically
_.border

# icoder/ui/app.py - Textual lifecycle, message handlers, and bindings
_.compose
_.on_mount
_.on_input_area_input_submitted
_.on_text_area_changed
_.on_branch_info_bar_refresh_issue
_.BINDINGS
_.action_cancel_stream
_.action_noop

# icoder/ui/stream_view.py - Textual Unmount lifecycle hook (the streaming half
# of ICoderApp now lives here). Dispatched by App._shutdown(); it is the
# shutdown hook that cancels pending approvals so quitting never stalls (R9 of
# #1045).
_.on_unmount

# icoder/ui/widgets/branch_info_bar.py - Textual button event handler
_.on_button_pressed

# icoder/ui/widgets/session_picker.py - Textual event handler + action binding (Esc)
_.on_option_list_option_selected
_.action_cancel

# icoder/ui/widgets/approval_modal.py - Textual action bindings (choices 1-5)
_.action_allow_once
_.action_allow_session
_.action_allow_persist
_.action_deny_once
_.action_cancel_turn

# tests/icoder/test_command_registry.py - Test command handler
_.handle_test

# tests/icoder/test_env_setup.py - Autouse fixtures for env isolation and mocking
_._clear_mcp_env
_._mock_externals

# tests/icoder/conftest.py - Autouse fixture to prevent store_session disk writes
_._no_store_session

# tests/icoder/test_snapshots.py - Fixture injected by name into snapshot tests
_._frozen_clocks

# tests/icoder/test_snapshots.py - autouse fixture; vulture can't see pytest injection
_._freeze_dynamic_ui

# tests/icoder/test_snapshots.py - _FixedDatetime.now() must mirror the real
# datetime.now(tz=...) signature for monkeypatching; the param is unused.
_.tz

# workflows/vscodeclaude/types.py - TypedDict field
_.started_at
_.vscode_pid_create_time
# workflows/vscodeclaude/types.py - VSCodeClaudeSession fields read via string
# dict keys (e.g. session["last_active"]); vulture cannot see that usage.
_.last_active
_.last_active_rule
_.inactive_since

# test_session_restart_branch_integration.py - Unpacked but unused in test assertion
_.user

# llm/providers/claude/_mcp_stub_server.py - FastMCP stub tool invoked over the
# MCP protocol by the cold-start integration test, never called directly in Python.
_.reveal_sentinel

# workflows/vscodeclaude/startup_script.py - create_startup_script parameter retained
# for signature stability (see pr_info/steps/Decisions.md); no longer used in the
# body since the thin launcher no longer bakes the session folder path.
_.session_folder_path

# icoder/permissions/resolver.py - resolve() keeps `args` in its fixed
# cross-issue signature (decision #9) though M2 never reads it; arg-predicate
# evaluation is deferred to I5.4. The name is used elsewhere in the tree so
# vulture stays green project-wide; this entry documents the intent and keeps
# it green if that changes.
_.args

# workflow_utils/failure_handling.py - GuardOutcome.caught_exception is a public
# dataclass field for the build_comment hooks passed to run_guarded; vulture
# can't see reads through a caller-supplied hook.
_.caught_exception

# tests/icoder/test_icoder_permission_wiring_langchain.py - _FakeSession duck-types the MCP
# ClientSession for convert_mcp_tool_to_langchain_tool; the adapter awaits
# call_tool(name, args, progress_callback=...) so both the method and the
# signature-mandated parameter are used only through the adapter.
_.call_tool
_.progress_callback

# tests/icoder/test_permissions_gateway.py - Autouse fixture stubbing the
# langchain deny bridge so gateway tests need no langchain_core.
_._fake_deny_bridge

# tests/icoder/test_approval_wiring.py - Same stub, but requested by name via
# @pytest.mark.usefixtures("fake_deny_bridge"); vulture cannot see that string.
_.fake_deny_bridge

# tests/langchain_doubles.py - _ScriptedChatModel implements the
# BaseChatModel contract for create_react_agent; langchain calls these through
# the framework (bind_tools during agent construction, _agenerate per turn,
# _llm_type for tracing) and passes run_manager positionally, so vulture sees
# no direct call site.
_.bind_tools
_._generate
_._agenerate
_._llm_type
_.run_manager

# tests/llm/providers/langchain/ - autouse fixtures clearing credential, endpoint
# and redirect env vars so backend config tests see a pristine environment;
# pytest injects them, so vulture sees no call site. _clear_env is shared by
# test_langchain_base_url_shape.py, test_langchain_contract_rows.py and
# test_langchain_effective_config.py.
_._clear_env
_._clear_credentials
_._clear_redirects

# tests/prompts/test_prompt_loader.py - autouse fixture isolating the module-level
# warn-once cache from test ordering.
_._clear_prompt_warning_cache

# tests/llm/providers/langchain/conftest.py - autouse fixture redirecting
# Path.home() to tmp_path so tests reaching langchain_history_exists stat a
# temporary home rather than the developer's real ~/.mcp_coder.
_._tmp_home

# tests/llm/providers/langchain/conftest.py - opt-in fixture neutralising the
# langchain resume guard for unit tests that resume a synthetic session id.
_.skip_langchain_history_guard

# tests/llm/providers/test_langchain_session_guard.py - fixture supplying a
# configured langchain backend so the guard is reached rather than the
# "backend not configured" raise.
_.configured_backend

# tests/workflows/vscodeclaude/test_validate_target_repo.py - autouse fixture
# pinning platform.system() so the expected MCP config filename is deterministic.
_._windows_platform

# tests/install/test_install_phases.py - autouse fixture stubbing the uv lookups
# so the dry-run tests never probe or install into the real environment.
_._stub_uv_lookup

# tests/install/test_install_phases.py + test_install_post_checks.py - autouse
# fixture lowering the mcp_coder.install logger to OUTPUT so caplog sees install output.
_._capture_install_output

# tests/install/test_install_integration.py - autouse fixture skipping the
# real-uv tests when uv is not on PATH, instead of letting ensure_system_uv()
# auto-install it.
_._require_system_uv

# tests/install/test_project_setup.py - autouse fixture unsetting UV_GIT_SHALLOW
# (restored afterwards) so run_setup's default is observable.
_._no_uv_git_shallow

# tests/utils/test_executable.py and tests/toolkits/command/test_toolkit_run.py -
# autouse fixtures pinning sys.platform so resolve_executable's rules are
# tested independently of the host.
_._posix
_._windows

# tests/cli/commands/coordinator/conftest.py - autouse fixture
# stubbing check_pr_health so coordinator tests never run real PR-health checks.
_._no_pr_health

# tests/workflows/pr_health/test_checks_review_comments.py and
# test_checks_review_comments_trust.py - autouse fixture stubbing
# get_trusted_commenters so tests never read the user's trusted_commenters config.
_._no_allowlist

# tests/workflows/vscodeclaude/test_status_file.py - autouse fixture stubbing
# get_trusted_commenters so tests never read the user's trusted_commenters config.
_._empty_allowlist

# tests/jenkins_tools/conftest.py - fixture registered via @pytest.fixture(name="client")
# and injected by pytest, so vulture sees no call site.
_.fixture_client

# tests/jenkins_tools/test_classify_logs.py - fixture registered via
# @pytest.fixture(name="patterns") and injected by pytest.
_.fixture_patterns

# tests/jenkins_tools/test_watch_issues.py - fixture registered via
# @pytest.fixture(name="fakes") and injected by pytest.
_.fixture_fakes

# tests/jenkins_tools/test_watch_epic.py - fixture registered via
# @pytest.fixture(name="epic_fakes") and injected by pytest.
_.fixture_epic_fakes

# tests/services/issue_timeline/test_build_phases.py - autouse fixture registered
# via @pytest.fixture(name="llm"), keeping tests off the real MLflow config;
# injected by pytest.
_.fixture_llm

# tests/workflows/implement/test_core_failure_routing.py - autouse fixture
# stubbing the final check pass so the round-cap tests never run real checks.
_._stub_final_check_pass

# tests/cli/commands/coordinator/conftest.py - autouse fixture patching
# find_untrusted_launch_keys so the status command stays off GitHub.
_._no_untrusted_launch_keys

# tests/workflows/create_plan/test_prerequisites_trust.py - fixtures registered
# via @pytest.fixture(name="issue") and name="manager", injected by pytest.
_.fixture_issue
_.fixture_manager

# tests/workflows/vscodeclaude/conftest.py - autouse fixture making issue
# bodies trusted and keeping IssueManager off GitHub.
_._trusted_body

# tests/workflows/vscodeclaude/test_repo_session.py - fixture registered via
# @pytest.fixture(name="repo_folder") and injected by pytest.
_.fixture_repo_folder

# tests/workflows/vscodeclaude/test_workspace_untrusted.py - fixture forcing
# the Windows launcher path, pulled in via usefixtures("_windows").
_._windows

# tests/cli/commands/test_commit.py and test_commit_push.py - autouse fixture
# patching get_current_branch_name/get_default_branch_name so commit tests run
# on a feature branch past the protected-branch guard.
_._feature_branch

# tests/cli/commands/test_create_pr.py, test_fix_ci.py, test_fix_conflict.py -
# autouse fixture registered via @pytest.fixture(name="mock_auto_merge") that
# stubs resolve_auto_merge; injected by pytest.
_.fixture_mock_auto_merge

# tests/workflow_steps/test_ci_fix_helpers.py and test_ci_fix_loop.py - fixtures
# registered via @pytest.fixture(name=...) and injected by pytest.
_.fixture_read_sha
_.fixture_read_status
_.fixture_prompt_llm

# tests/workflow_steps/rebase/test_permissions.py - fixtures registered via
# @pytest.fixture(name="python_perms") and name="command_perms", pulled in via
# usefixtures and injected by pytest.
_.fixture_python_perms
_.fixture_command_perms

# tests/icoder/test_repo_skills.py - fixture registered via
# @pytest.fixture(name="repo_skills"), injected by pytest.
_.fixture_repo_skills

# tests/icoder/test_repo_agents.py - fixtures registered via
# @pytest.fixture(name="repo_agents") and name="allow_list", injected by pytest.
_.fixture_repo_agents
_.fixture_allow_list

# tests/jenkins_tools/test_watch_labels_github.py - fixtures registered via
# @pytest.fixture(name="fake_cache") and name="fake_setup", injected by pytest.
_.fixture_fake_cache
_.fixture_fake_setup

# tests/cli/commands/test_verify_setup.py - fixtures pulled in via usefixtures
# (no_venv, with_venv) and an autouse fixture stubbing verify_toolkit.
_.no_venv
_.with_venv
_._no_toolkit_verify

# tests/tools/test_tach_docs.py - fixture registered via
# @pytest.fixture(name="out_dir"), injected by pytest.
_.fixture_out_dir

# tests/hub/core/test_settings.py - fixture registered via
# @pytest.fixture(name="hub_json"), injected by pytest.
_.fixture_hub_json

# tests/hub/core/test_settings_writer.py - fixture registered via
# @pytest.fixture(name="store"), injected by pytest.
_.fixture_store

# tests/hub/core/test_settings_memory.py - fixture registered via
# @pytest.fixture(name="folder"), injected by pytest.
_.fixture_folder

# tests/hub/conftest.py (shared) and core/cycles/test_launch_bot_records.py - hub
# fixtures registered via @pytest.fixture(name=...), injected by pytest.
_.fixture_catalogue, _.fixture_registry, _.fixture_snapshot_builder
_.fixture_fake_engine, _.fixture_engine_factory, _.fixture_bot_wiring
_.fixture_config_errors, _.fixture_bot_log, _.fixture_labels_config

# Autouse fixtures: tests/hub/conftest.py redirects hub.log to tmp_path;
# ui/test_repo_dialog.py and test_launch_bot_ui.py patch the bot config check.
_._redirect_hub_log, _._usable_bot_config, _._bot_config

# tests/hub/core/test_publish.py - fixture registered via
# @pytest.fixture(name="calls"), injected by pytest.
_.fixture_calls

# tests/hub/core/test_publish_extra_labels.py - autouse fixture stubbing
# status_rows and the label catalogue.
_.fixture_no_status_rows

# tests/hub/core/test_engine_busy.py - fixture registered via
# @pytest.fixture(name="blocking"), injected by pytest.
_.fixture_blocking

# tests/hub/core/test_stall_text.py - fixture registered via
# @pytest.fixture(name="threads"), injected by pytest.
_.fixture_threads

# tests/workflows/vscodeclaude/test_folder_git_state.py - fixture registered
# via @pytest.fixture(name="git"), injected by pytest.
_.fixture_git

# tests/hub/core/test_repos.py and sources/test_issue_cache.py - fixtures
# registered via @pytest.fixture(name="config_path") and name="g2".
_.fixture_config_path, _.fixture_g2

# tests/hub/core/sources/test_rate_limit.py - fixture registered via
# @pytest.fixture(name="record"), injected by pytest.
_.fixture_record

# tests/hub/core/sources/test_pr_health.py - fixture registered via
# @pytest.fixture(name="env"), injected by pytest.
_.fixture_env

# tests/hub/core/sources/test_pr_health_unknown_recheck.py - fixture registered
# via @pytest.fixture(name="open_prs"), injected by pytest.
_.fixture_open_prs

# tests/hub/core/test_interactive.py - autouse fixture checking both locks
# are free after each test.
_._locks_free

# tests/hub/core/actions/test_open_console.py - fixture registered via
# @pytest.fixture(name="browser"), injected by pytest.
_.fixture_browser

# tests/hub/core/actions/test_merge.py - fixture registered via
# @pytest.fixture(name="fake"), injected by pytest.
_.fixture_fake

# tests/hub/core/test_settings_ui_repo_extras.py - fixtures registered via
# @pytest.fixture(name="repo_url") and name="config_fails", injected by pytest.
_.fixture_repo_url, _.fixture_config_fails

# tests/hub/core/test_diagnostics.py - field names read only via
# dataclass/NamedTuple reflection in to_jsonable redaction tests
_.Password, _.secret_value

# tests/hub/core/cycles/test_launch_bot.py, cycles/conftest.py,
# test_launch_bot_outcome.py and test_launch_bot_warning.py - fixtures
# registered via @pytest.fixture(name="work_pending"), name="clock",
# name="bad_problem" and name="ignore_labels", injected by pytest.
_.fixture_work_pending, _.fixture_clock, _.fixture_bad_problem
_.fixture_ignore_labels

# tests/hub/core/actions/test_dependency_chart.py - autouse fixture patching
# the label catalogue, injected by pytest.
_._fixture_catalogue

# =============================================================================
# Hub core — slots for later steps
# =============================================================================
# hub/core registry lists, protocol slots and model / result fields defined by
# the core model (docs/hub/data-model.md); the engine, sources, contributors,
# columns and front ends that read them are added by later hub steps. Grouped
# per line; vulture counts every attribute access in the tuple.

# registry lists (hub/core/*/__init__.py, log_handlers.py)
_.SOURCES, _.CYCLES, _.ROW_SELECTORS, _.CONTRIBUTORS

# protocol slots (sources/base.py, cycles/base.py, assess/base.py)
_.active_keys, _.toggle, _.contribute

# registry spec fields (actions/, columns/, rows/ base.py)
_.confirm, _.double_click, _.scopes, _.select

# model.py, memory.py, options.py - core model fields
_.fetched_at, _.highlight, _.no_launch
_.blocking, _.epics, _.components, _.next_in_epic
_.progress, _.headers, _.open_blockers
_.assignment, _.attention, _.hold_reasons
_.priority, _.dimmed, _.children
_.last_ok, _.next_due, _.last_started, _.last_run, _.cycles
_.me, _.memory, _.global_facts
_.status_first_seen_at, _.pending_label, _.refreshed_at, _.last_build

# results.py - result fields and refresh outcomes
_.removed_issues, _.repo_fetched, _.repo_errors, _.RefreshOutcome, _.DONE

# Qt overrides, called by Qt: hub/ui/tree_model.py (QAbstractItemModel),
# delegate.py (QStyledItemDelegate), main_window.py (QMainWindow),
# hub/ui/chart_dialog.py (QWidget) and
# tests/hub/ui/ test_persistence.py (QObject), conftest.py (fake tray signal)
_.index, _.parent, _.rowCount, _.columnCount, _.data, _.headerData, _.flags, _.sort
_.paint, _.closeEvent, _.eventFilter, _.drawControl, _.messageClicked
_.paintEvent

# tests/hub/ui/ conftest.py and test_*.py - fixtures registered via
# @pytest.fixture(name=...) and autouse fixtures, injected by pytest
_.fixture_hub_window, _.fixture_make_hub_window, _.fixture_open_dialog
_.fixture_run_engine, _.fixture_opened_urls, _.fixture_bot_logger_levels
_.fixture_log_engine, _.fixture_log_dock, _._restore_root_level, _._restore_log_levels
_.fixture_fake_tray, _.fixture_no_tray, _.fixture_clear_dialogs
_.fixture_clear_build_dialogs
_.fixture_named_thread, _.fixture_clipboard, _.fixture_applied_themes
_.fixture_app_window_colour, _.fixture_identity_calls

# tests/llm/ test_interface_mlflow.py, test_mlflow_conversation_logger.py and
# test_mlflow_run_tags.py - autouse fixtures keeping run tags and Jenkins env out
_._no_run_tags, _._clear_ci_env

# tests/workflows/pr_health/test_checks_warm_cache.py - attributes of the fake
# PyGithub requester that only PyGithub reads (PaginatedList, WorkflowRun, Github)
_.per_page, _.is_not_lazy, _._requester, _._Github__requester

# cli/registry.py string targets - handlers, validate hooks and configure
# functions loaded via "module:function" strings by registry.load(), never
# referenced by name
_.execute_help, _.execute_coordinator, _.validate_init_args, _.execute_config_get
_.configure_init, _.configure_install, _.configure_setup, _.configure_verify
_.configure_prompt, _.configure_commit, _.configure_implement, _.configure_icoder
_.configure_hub, _.configure_rebase, _.configure_create_plan
_.configure_review_plan, _.configure_review_implementation, _.configure_create_pr
_.configure_fix_conflict, _.configure_fix_ci, _.configure_coordinator
_.configure_check_branch_status, _.configure_check_file_size
_.configure_get_base_branch, _.configure_define_labels, _.configure_issue_stats
_.configure_checkout_issue_branch, _.configure_set_status, _.configure_merge_pr
_.configure_compact_diff, _.configure_config_get, _.configure_issue_timeline
_.configure_vscodeclaude_launch, _.configure_vscodeclaude_status
_.execute_watch, _.validate_watch, _.configure_watch

# tests/cli/test_pipeline.py - fixture registered via
# @pytest.fixture(name="quiet_setup"), injected by pytest.
_.fixture_quiet_setup

# tests/cli/test_context.py - fixtures registered via
# @pytest.fixture(name="resolvers") and @pytest.fixture(name="fc_resolvers"),
# injected by pytest.
_.fixture_resolvers
_.fixture_fc_resolvers

# tests/cli/commands/test_watch.py - fixtures registered via
# @pytest.fixture(name="remote"), (name="jenkins") and (name="run"), injected by
# pytest.
_.fixture_remote
_.fixture_jenkins
_.fixture_run

# tests/hub/core/watch/ - fixtures registered via @pytest.fixture(name="scripted")
# and @pytest.fixture(name="make_harness"), injected by pytest.
_.fixture_scripted
_.fixture_make_harness
