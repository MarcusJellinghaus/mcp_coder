"""``mcp-coder watch``: watch issues' builds and labels until something needs a look.

Thin front end (D-24): argument checks, start checks, then one call to
``hub.core.watch.run_watch``. Specification: ``docs/hub/watch-contract.md``.
Every ``hub`` import is function-local, so loading this module (for the
parser) never loads the hub engine.

Start checks run before the engine starts, each ending the command with an
``mcp-coder watch: error: <text>`` line on stderr and no stdout line: GitHub
token (2), repo resolution and section config (2), Jenkins credentials (3),
then ``--output`` (2). Epic mode creates its run folder (the log dir) before
``--output`` is opened.

``--follow FILE`` tails a watch's ``--output`` file through the stdlib-only
``utils.watch_follow``: no engine, no ``hub`` import.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from ...jenkins_operations.client import create_jenkins_client
from ...mcp_workspace_git import get_repository_identifier
from ...mcp_workspace_github import RepoIdentifier, get_github_token
from ...utils.argparse_types import positive_float, positive_int, since_arg
from ...utils.repo_config import (
    RepoSection,
    RepoSectionNotFoundError,
    resolve_repo_section,
)
from ...utils.tee_output import tee_output
from ...utils.watch_follow import follow

if TYPE_CHECKING:
    from ...hub.core.repos import RepoRegistry
    from ...hub.core.watch import WatchOptions
    from ...hub.core.watch.options import Mode

_PROG = "mcp-coder watch"

# One --issues item: "N" or "owner/repo#N".
_ITEM = re.compile(r"(?:(?P<repo>[^/#\s]+/[^/#\s]+)#)?(?P<issue>\d+)")

ParsedEntry = tuple[str, RepoSection, int]
"""An entry as passed (``""`` for ``--issue``), its section and issue number."""

WATCH_DEFAULTS: dict[str, object] = {
    "issue": None,
    "issues": None,
    "epic": None,
    "repo": None,
    "idle": 20.0,
    "stall": 60.0,
    "report": 120.0,
    "output": None,
    "watch_only": False,
    "since": None,
    "log_dir": Path(".scratch"),
}
"""Every watch option's default (argparse dest → value); --follow allows none to differ."""


def configure_watch(parser: argparse.ArgumentParser) -> None:
    """Add the watch command's arguments."""
    which = parser.add_mutually_exclusive_group()
    which.add_argument(
        "--issue", type=positive_int, metavar="N", help="Watch one issue"
    )
    which.add_argument(
        "--issues",
        metavar="LIST",
        help="Watch these issues: comma-separated N or owner/repo#N",
    )
    parser.add_argument(
        "--epic",
        type=positive_int,
        metavar="N",
        help="Watch the children of epic N at a bot or follow-up label",
    )
    parser.add_argument(
        "--repo",
        metavar="NAME",
        help="Repo of a bare N: section name or owner/repo (default: git remote)",
    )
    parser.add_argument(
        "--idle",
        type=positive_float,
        default=WATCH_DEFAULTS["idle"],
        metavar="MINUTES",
        help="Nothing running and no label holding the watch: idle (default: 20)",
    )
    parser.add_argument(
        "--stall",
        type=positive_float,
        default=WATCH_DEFAULTS["stall"],
        metavar="MINUTES",
        help="A running build without log output this long: stalled (default: 60)",
    )
    parser.add_argument(
        "--report",
        type=positive_float,
        default=WATCH_DEFAULTS["report"],
        metavar="MINUTES",
        help="A build still running after this long: heartbeat (default: 120)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        metavar="FILE",
        help="Also write stdout to FILE (created; an existing file is an error)",
    )
    parser.add_argument(
        "--watch-only",
        action="store_true",
        help="Report only what happens after start",
    )
    parser.add_argument(
        "--since",
        type=since_arg,
        metavar="MINUTES|HH:MM[:SS]",
        help="Also report failures since this time (not with --issue)",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=WATCH_DEFAULTS["log_dir"],
        metavar="DIR",
        help="Folder of saved build logs (default: .scratch)",
    )
    parser.add_argument(
        "--follow",
        type=Path,
        metavar="FILE",
        help="Print the event lines of a --output FILE until its RESULT: line",
    )
    parser.add_argument(
        "--important-only",
        action="store_true",
        help="With --follow: hide quiet, label, waiting and build-start lines",
    )


def validate_watch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """Reject argument combinations argparse cannot express (exit 2)."""
    if args.follow is not None:
        others = [
            name
            for name, default in WATCH_DEFAULTS.items()
            if getattr(args, name) != default
        ]
        if others:
            parser.error("argument --follow: not allowed with other watch options")
    if args.important_only and args.follow is None:
        parser.error("argument --important-only: needs --follow")
    if args.issue is not None and args.epic is not None:
        parser.error("argument --epic: not allowed with argument --issue")
    if args.epic is not None:
        # Epic mode derives its own run folder: --log-dir only at its default.
        rejected = {
            "--issues": args.issues is not None,
            "--watch-only": args.watch_only,
            "--since": args.since is not None,
            "--log-dir": args.log_dir != WATCH_DEFAULTS["log_dir"],
        }
        for flag, given in rejected.items():
            if given:
                parser.error(f"argument {flag}: not allowed with argument --epic")
    if args.issue is not None and args.since is not None:
        parser.error("argument --since: not allowed with argument --issue")
    if args.repo is not None and (
        args.issue is None and args.issues is None and args.epic is None
    ):
        parser.error("argument --repo: needs --issue, --issues or --epic")


def _section_of(label: str, full_name: str) -> RepoSection:
    """Return the section of ``owner/repo``; ``label`` names the entry in errors.

    Raises:
        ValueError: No ``[coordinator.repos.*]`` section has this repo.
    """
    try:
        return resolve_repo_section(full_name)
    except RepoSectionNotFoundError:
        raise ValueError(
            f"{label}: no [coordinator.repos.*] section for {full_name}"
        ) from None


def _default_section(label: str, repo: str | None, cwd: Path) -> RepoSection:
    """Return the section of a bare ``N``: ``--repo``'s, else the git remote's.

    Raises:
        ValueError: ``--repo`` names no section, or there is no ``--repo`` and
            no GitHub remote, or the remote's repo has no section.
    """
    if repo:
        try:
            return resolve_repo_section(repo)
        except RepoSectionNotFoundError as exc:
            raise ValueError(f"--repo {repo}: {exc}") from None
    identifier = get_repository_identifier(cwd)
    if identifier is None:
        raise ValueError(f"{label}: needs --repo or a GitHub origin remote")
    return _section_of(f"{label} (origin remote)", identifier.full_name)


def parse_entries(text: str, repo: str | None, cwd: Path) -> list[ParsedEntry]:
    """Resolve ``--issues`` items to ``(name as passed, section, number)``.

    Items are split on ``,`` and stripped; empty items are skipped. A repeated
    ``(section, number)`` counts once, in its first spelling. A bare ``N`` is
    in ``--repo``'s section, else in the git remote's; ``owner/repo#N`` is in
    the section whose ``repo_url`` names that repo (case-insensitive).

    Args:
        text: The ``--issues`` value.
        repo: ``--repo``; only read when a bare ``N`` needs it.
        cwd: The folder whose git remote a bare ``N`` falls back to.

    Returns:
        The entries in the order passed.

    Raises:
        ValueError: With the user message: no item, an invalid item, or an
            item whose repo cannot be resolved.
    """
    items = [item.strip() for item in text.split(",") if item.strip()]
    if not items:
        raise ValueError("--issues: no issue given")
    default: RepoSection | None = None
    seen: set[tuple[str, int]] = set()
    entries: list[ParsedEntry] = []
    for item in items:
        match = _ITEM.fullmatch(item)
        if match is None:
            raise ValueError(
                f"--issues: invalid entry '{item}': expected N or owner/repo#N"
            )
        if match["repo"]:
            section = _section_of(item, match["repo"])
        else:
            if default is None:
                default = _default_section(item, repo, cwd)
            section = default
        number = int(match["issue"])
        if (section.name, number) in seen:
            continue
        seen.add((section.name, number))
        entries.append((item, section, number))
    return entries


def _needs_repo(args: argparse.Namespace) -> bool:
    """Return whether ``--repo`` resolves an entry: ``--issue``, ``--epic`` or a bare N."""
    if args.issue is not None or args.epic is not None:
        return True
    items = (item.strip() for item in (args.issues or "").split(","))
    matches = (_ITEM.fullmatch(item) for item in items if item)
    return any(match is not None and not match["repo"] for match in matches)


def _resolve(
    args: argparse.Namespace, cwd: Path
) -> tuple[list[ParsedEntry], ParsedEntry | None]:
    """Resolve the watched entries and the epic from the arguments.

    Returns:
        The entries (``--issue``: one nameless entry) and the epic, if any.
    """  # noqa: DOC502 - ValueError raised by the helpers
    if args.issue is not None:
        label = f"--issue {args.issue}"
        return [("", _default_section(label, args.repo, cwd), args.issue)], None
    entries = (
        parse_entries(args.issues, args.repo, cwd) if args.issues is not None else []
    )
    epic: ParsedEntry | None = None
    if args.epic is not None:
        label = f"--epic {args.epic}"
        epic = ("", _default_section(label, args.repo, cwd), args.epic)
    return entries, epic


def _config_problems(registry: RepoRegistry, sections: list[RepoSection]) -> list[str]:
    """Return one ``<section>: <problem>`` line per used section that is broken."""
    errors = {str(name): error for name, error in registry.errors.items()}
    problems: list[str] = []
    for section in sections:
        if section.name in errors:
            problems.append(f"{section.name}: {errors[section.name]}")
        elif section.executor_job_path is None:
            problems.append(f"{section.name}: executor_job_path missing")
    return list(dict.fromkeys(problems))


def _key(section: RepoSection, number: int) -> tuple[str, int]:
    """Return the issue key ``(owner/repo, number)`` of a section's issue."""
    return (RepoIdentifier.from_repo_url(section.repo_url).full_name, number)


def _options(
    args: argparse.Namespace,
    registry: RepoRegistry,
    entries: list[ParsedEntry],
    epic: tuple[str, int] | None,
    log_dir: Path,
) -> WatchOptions:
    """Return the watch options of resolved, config-checked arguments.

    Args:
        args: The parsed arguments.
        registry: The repo registry.
        entries: The resolved entries.
        epic: The epic's issue key, if any.
        log_dir: ``--log-dir``; epic mode: the run folder.

    Returns:
        The options for ``run_watch``.
    """
    from ...hub.core.repos import (  # noqa: PLC0415  # hub stays lazy
        RepoName,
    )
    from ...hub.core.watch import (  # noqa: PLC0415  # hub stays lazy
        Entry,
        WatchOptions,
    )

    watched: list[Entry] = []
    keys: set[tuple[str, int]] = set()
    for name, section, number in entries:
        entry_key = _key(section, number)
        if entry_key not in keys:
            keys.add(entry_key)
            watched.append(Entry(name=name, key=entry_key))
    mode: Mode
    if args.issue is not None:
        mode = "issue"
    elif epic is not None:
        mode = "epic"
    elif entries:
        mode = "issues"
    else:
        mode = "all"
    repos = frozenset(
        RepoName(ref.name) for ref in registry.refs if ref.executor_job_path
    )
    return WatchOptions(
        mode=mode,
        entries=tuple(watched),
        epic=epic,
        repos=repos if mode == "all" else frozenset(),
        idle=timedelta(minutes=args.idle),
        stall=timedelta(minutes=args.stall),
        report=timedelta(minutes=args.report),
        log_dir=log_dir,
        watch_only=args.watch_only,
        since=args.since,
    )


def _error(text: str) -> None:
    """Print a start-check error to stderr."""
    print(f"{_PROG}: error: {text}", file=sys.stderr)


def _watch(args: argparse.Namespace) -> int:
    """Run the start checks, then the watch.

    Returns:
        The exit code: the watch's result, or 2 / 3 from a start check.
    """
    from ...hub.core.repos import (  # noqa: PLC0415  # hub stays lazy
        load_registry,
    )
    from ...hub.core.watch import (  # noqa: PLC0415  # hub stays lazy
        run_watch,
    )

    if not get_github_token():
        _error("no GitHub token (set GITHUB_TOKEN or [github] token in config.toml)")
        return 2
    try:
        registry = load_registry()
    except ValueError as exc:
        _error(str(exc))
        return 2
    repo_errors = {str(name): error for name, error in registry.errors.items()}
    if (
        args.repo
        and "/" not in args.repo
        and args.repo in repo_errors
        and _needs_repo(args)
    ):
        _error(f"--repo {args.repo}: {repo_errors[args.repo]}")
        return 2
    try:
        entries, epic = _resolve(args, Path.cwd())
    except ValueError as exc:
        _error(str(exc))
        return 2
    used = [section for _, section, _ in entries]
    if epic is not None:
        used.append(epic[1])
    problems = _config_problems(registry, used)
    if problems:
        for problem in problems:
            _error(problem)
        return 2
    try:
        create_jenkins_client()
    except ValueError as exc:
        _error(str(exc))
        return 3
    epic_key = _key(epic[1], epic[2]) if epic is not None else None
    log_dir: Path = args.log_dir
    if epic_key is not None:
        from ...hub.core.watch.run_state import (  # noqa: PLC0415  # hub stays lazy
            run_dir,
        )

        identifier = get_repository_identifier(Path.cwd())
        log_dir = run_dir(epic_key, identifier.full_name if identifier else None)
        # Before --output: the skill's output file lies inside the run folder.
        log_dir.mkdir(parents=True, exist_ok=True)
    options = _options(args, registry, entries, epic_key, log_dir)
    with ExitStack() as stack:
        if args.output is not None:
            try:
                stack.enter_context(tee_output(args.output))
            except FileExistsError:
                _error(f"--output: {args.output} exists")
                return 2
        return run_watch(options)


def execute_watch(args: argparse.Namespace) -> int:
    """Watch until a result; engine log records stay off stdout.

    Returns:
        The contract's exit code; 1 when the watch crashes.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")
    logging.disable(logging.ERROR)
    try:
        if args.follow is not None:
            return follow(args.follow, important_only=args.important_only)
        return _watch(args)
    except Exception as exc:  # pylint: disable=broad-exception-caught  # exit 1, not run_command's 2
        print(f"{_PROG}: crashed: {exc}", file=sys.stderr)
        return 1
    finally:
        logging.disable(logging.NOTSET)
