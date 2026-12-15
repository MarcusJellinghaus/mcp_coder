"""iCoder TUI command for the MCP Coder CLI."""

import argparse
import logging
from importlib.metadata import PackageNotFoundError
from pathlib import Path

from ...icoder.core.app_core import AppCore
from ...icoder.core.command_registry import create_default_registry
from ...icoder.core.commands.color import register_color
from ...icoder.core.commands.display import register_display
from ...icoder.core.commands.info import register_info
from ...icoder.core.event_log import (
    EventLog,
    emit_session_start,
    read_session_id_from_log,
)
from ...icoder.core.log_inventory import list_icoder_logs
from ...icoder.env_setup import setup_icoder_environment
from ...icoder.permissions import PermissionConfig, load_permission_config
from ...icoder.permissions.approval import ApprovalEngine
from ...icoder.permissions.gateway import LangchainEnforcementGateway
from ...icoder.permissions.skill_frame import SkillFrame, build_frame
from ...icoder.services.llm_service import RealLLMService
from ...icoder.skills import ClaudeSkill, load_skills, register_skill_commands
from ...icoder.ui.app import ICoderApp
from ...icoder.ui.widgets.session_picker import run_startup_picker
from ...llm.providers.langchain._mcp_tools import (  # noqa: PLC2701
    _load_mcp_server_config,
)
from ...llm.providers.langchain.agent import (  # noqa: PLC2701
    _assert_tool_interceptors_supported,
)
from ...llm.providers.langchain.mcp_manager import MCPManager
from ...utils.log_utils import OUTPUT
from ...utils.tui_preparation import TuiChecker, TuiPreflightAbort
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)
from ..utils import (
    parse_llm_method_from_args,
    resolve_claude_cwd,
    resolve_claude_settings_path,
    resolve_existing_project_dir,
    resolve_llm_method,
    resolve_mcp_config_path,
)

logger = logging.getLogger(__name__)

# Single #1062 flip site: when True, the legacy ``allowed-tools`` path narrows to
# ``base="none"`` (fail-closed enforcement) — but only on the langchain provider,
# where MCP tokens are host-enforced. It stays ``False`` on other providers so a
# Claude-native shell-only skill is never blocked. No CLI flag.
ENFORCE_SKILL_TOOLS = False


def _build_langchain_permissions(
    config: PermissionConfig,
    mcp_config: str | None,
    env_vars: dict[str, str],
    provider: str,
) -> tuple[
    MCPManager | None,
    LangchainEnforcementGateway | None,
    ApprovalEngine | None,
    bool,
]:
    """Build the MCP manager and permission enforcement objects (langchain only).

    Returns:
        ``(mcp_manager, gateway, approval_engine, permission_degraded)``; all
        None / False unless the provider is langchain and an MCP config is set.
    """
    # Create MCPManager for persistent MCP connections + the permission
    # enforcement gateway (langchain only). The adapter capability check
    # fires first so a <0.3.0 adapter yields a clear ImportError before the
    # manager builds tools with tool_interceptors, instead of the raw
    # TypeError raised at the first convert_...(tool_interceptors=...) call
    # (Decisions D1/D2/D3). One PermissionConfig snapshot + one gateway are
    # shared by the interceptor (call level) and RealLLMService (turn level).
    mcp_manager: MCPManager | None = None
    gateway: LangchainEnforcementGateway | None = None
    # ONE engine instance, referenced three times (gateway, service, core):
    # the gateway asks it, the provider attaches it per turn, and AppCore is
    # the UI's only route to it.
    approval_engine: ApprovalEngine | None = None
    # The degraded banner claims MCP calls are being denied, which is only
    # true where the gateway enforces — so the flag is set inside the
    # langchain gate and stays False elsewhere, even for a degraded config
    # (D12).
    permission_degraded = False
    if provider == "langchain" and mcp_config:
        _assert_tool_interceptors_supported()
        permission_degraded = config.degraded
        approval_engine = ApprovalEngine()
        gateway = LangchainEnforcementGateway(config, approval_engine)
        server_config = _load_mcp_server_config(mcp_config, env_vars)
        mcp_manager = MCPManager(server_config, tool_interceptors=[gateway.interceptor])
    return mcp_manager, gateway, approval_engine, permission_degraded


def _resolve_resume_log_path(
    args: argparse.Namespace, project_dir: Path, provider: str
) -> tuple[bool, Path | None]:
    """Resolve --continue-session-from / --continue-session to a log path.

    Returns:
        ``(ok, path)``: ``ok`` is False after logging an invalid
        --continue-session-from path; ``path`` is None for a fresh session.
    """
    resume_log_path: Path | None = None

    if getattr(args, "continue_session_from", None):
        fp = Path(args.continue_session_from)
        if fp.suffix.lower() == ".json":
            logger.error(
                "--continue-session-from now expects a .jsonl event-log "
                "path, not a response JSON. Refusing to resume."
            )
            return False, None
        if fp.suffix.lower() != ".jsonl" or not fp.exists():
            logger.error("Log file not found or not a .jsonl: %s", fp)
            return False, None
        resume_log_path = fp
    elif getattr(args, "continue_session", False):
        summaries = list_icoder_logs(project_dir / "logs", provider=provider)
        if not summaries:
            logger.log(OUTPUT, "No previous sessions in this project.")
        else:
            chosen = run_startup_picker(summaries)
            if chosen is not None:
                resume_log_path = chosen
            # else: Esc → fresh session
    return True, resume_log_path


def _build_frame_map(
    skills: list[ClaudeSkill], provider: str, config: PermissionConfig
) -> dict[str, SkillFrame]:
    """Build the permission frame of every loaded skill.

    Returns:
        ``{skill_name: SkillFrame}``, built for every provider.
    """
    # Build the {skill_name: SkillFrame} snapshot unconditionally, for
    # every provider (build_frame is pure and needs no mcp_config), so a
    # malformed tools: block blocks its skill regardless of provider (D12).
    # The legacy allowed-tools path is Claude-native, so its enforcement
    # flag is langchain-only — do NOT simplify to a bare ENFORCE_SKILL_TOOLS.
    return {
        s.name: build_frame(
            s.tools_block,
            tuple(s.allowed_tools) or None,
            enforce_skill_tools=(
                ENFORCE_SKILL_TOOLS if provider == "langchain" else False
            ),
            groups=config.groups,
            scenarios=config.scenarios,
        )
        for s in skills
    }


def execute_icoder(args: argparse.Namespace) -> int:
    """Execute the iCoder interactive TUI.

    Resolves CLI parameters, creates core components, launches Textual app.

    Returns:
        Exit code (0 for success, 1 for error).
    """
    logger.log(OUTPUT, "Starting iCoder...")
    try:
        project_dir = resolve_existing_project_dir(getattr(args, "project_dir", None))
        if project_dir is None:
            return 1

        # Resolve the working directory for the Claude subprocess
        project_dir = resolve_claude_cwd(project_dir)

        # Pre-flight terminal checks (fail fast before slow env setup)
        TuiChecker().run_all_checks()

        # Resolve LLM method + MCP config before env setup so the startup
        # probe can report the tools actually exposed to the model.
        llm_method, _ = resolve_llm_method(getattr(args, "llm_method", None))
        provider = parse_llm_method_from_args(llm_method)

        mcp_config = resolve_mcp_config_path(
            args.mcp_config, project_dir=args.project_dir
        )
        settings_file = resolve_claude_settings_path(
            args.settings, project_dir=args.project_dir
        )

        # Set up iCoder environment (paths, env vars, MCP verification)
        try:
            runtime_info = setup_icoder_environment(
                project_dir,
                provider=provider,
                mcp_config=mcp_config,
                settings_file=settings_file,
            )
        except (FileNotFoundError, RuntimeError, PackageNotFoundError) as e:
            logger.error("Environment setup failed: %s", e)
            return 1

        env_vars = runtime_info.env_vars

        # Loaded for every provider (D9): build_frame needs its groups/scenarios
        # so skill @ref/use: resolution is provider-agnostic.
        config = load_permission_config(project_dir)
        mcp_manager, gateway, approval_engine, permission_degraded = (
            _build_langchain_permissions(config, mcp_config, env_vars, provider)
        )

        # Resume resolution.
        # The three flags (--session-id / --continue-session-from /
        # --continue-session) are mutually exclusive at the argparse layer,
        # so at most one branch fires here. --session-id is consumed
        # directly via ``resume_session_id`` below; the other two flags
        # need to resolve to a log path first.
        resume_session_id = getattr(args, "session_id", None)
        ok, resume_log_path = _resolve_resume_log_path(args, project_dir, provider)
        if not ok:
            return 1

        if resume_log_path is not None:
            resume_session_id = read_session_id_from_log(resume_log_path)
            if resume_session_id:
                logger.log(OUTPUT, "Resuming session: %s...", resume_session_id[:16])

        session_id = resume_session_id

        # Create registry and load skills
        registry = create_default_registry()
        skills = load_skills(project_dir)
        frame_map = _build_frame_map(skills, provider, config)
        # A blocked frame (malformed tools: block, bare use:, empty allow) marks
        # its command as refusing to run — provider-agnostic, since the map is
        # built for every provider (D12).
        register_skill_commands(
            registry,
            skills,
            provider,
            disabled_reasons={
                name: frame.blocked_reason for name, frame in frame_map.items()
            },
        )

        # Create core components
        llm_service = RealLLMService(
            provider=provider,
            session_id=session_id,
            mcp_config=mcp_config,
            settings_file=settings_file,
            env_vars=env_vars,
            timeout=args.timeout,
            mcp_manager=mcp_manager,
            project_dir=str(project_dir),
            gateway=gateway,
            approval_bridge=approval_engine,
        )

        try:
            with EventLog(logs_dir=project_dir / "logs") as event_log:
                emit_session_start(
                    event_log,
                    provider=provider,
                    runtime_info=runtime_info,
                    session_id=session_id,
                )
                app_core = AppCore(
                    llm_service,
                    event_log,
                    registry=registry,
                    runtime_info=runtime_info,
                    tool_display=getattr(args, "tool_display", "compressed"),
                    skill_frames=frame_map,
                    permission_degraded=permission_degraded,
                    approval_engine=approval_engine,
                    permission_gateway=gateway,
                )
                initial_color = getattr(args, "initial_color", None)
                if initial_color:
                    error = app_core.set_prompt_color(initial_color)
                    if error:
                        logger.warning(
                            "Invalid --initial-color '%s': %s",
                            initial_color,
                            error,
                        )
                register_info(
                    registry, runtime_info, event_log, mcp_manager=mcp_manager
                )
                register_color(registry, app_core)
                register_display(registry, app_core)
                format_tools = not getattr(args, "no_format_tools", False)
                ICoderApp(
                    app_core,
                    format_tools=format_tools,
                    resume_log_path=resume_log_path,
                ).run()
        finally:
            if mcp_manager is not None:
                mcp_manager.close()

        return 0

    except TuiPreflightAbort as e:
        logger.log(OUTPUT, e.message)
        return e.exit_code

    except KeyboardInterrupt:
        logger.log(OUTPUT, "Operation cancelled by user.")
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error(f"Unexpected error in icoder command: {e}", exc_info=True)
        return 1


def configure_icoder(parser: argparse.ArgumentParser) -> None:
    """Add the icoder command's arguments."""
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    add_project_dir_arg(parser)
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        metavar="SECONDS",
        help="LLM inactivity timeout in seconds — max silence before cancelling (default: 300)",
    )
    parser.add_argument(
        "--no-format-tools",
        action="store_true",
        help="Disable tool output formatting (show raw output)",
    )

    # Session continuation options (all three are mutually exclusive)
    continue_group = parser.add_mutually_exclusive_group()
    continue_group.add_argument(
        "--continue-session-from",
        type=str,
        metavar="FILE",
        help="Resume conversation from a specific .jsonl event-log file",
    )
    continue_group.add_argument(
        "--continue-session",
        action="store_true",
        help="Open a session picker over prior icoder logs in the project",
    )
    continue_group.add_argument(
        "--session-id",
        type=str,
        metavar="ID",
        help="Direct session ID for continuation",
    )
    parser.add_argument(
        "--initial-color",
        type=str,
        default=None,
        metavar="COLOR",
        help="Set prompt border color at startup (named color or hex code)",
    )
    parser.add_argument(
        "--tool-display",
        choices=["oneline", "compressed"],
        default="compressed",
        help="Default tier for tool display blocks (default: compressed)",
    )
