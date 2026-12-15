"""Command line of the Jenkins watcher: argument parsing, --list, --inspect and exit codes.

The watch itself, its results and exit codes are described in
mcp_coder.jenkins_tools.watch. tools/jenkins_watch.py calls run().
"""

import argparse
import logging
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from mcp_coder.jenkins_operations import JenkinsError
from mcp_coder.jenkins_operations.executor import issue_pattern
from mcp_coder.jenkins_operations.log_cache import open_log_cache
from mcp_coder.jenkins_tools.builds import make_client
from mcp_coder.jenkins_tools.watch import LOG_CHECK_MINUTES, say, watch
from mcp_coder.jenkins_tools.watch_epic import Epic, setup_epic
from mcp_coder.jenkins_tools.watch_issues import (
    WatchList,
    combined_pattern,
    setup_issues,
)
from mcp_coder.jenkins_tools.watch_labels import github_setup, inspect_log
from mcp_coder.jenkins_tools.watch_output import Options, list_line
from mcp_coder.jenkins_tools.watch_since import build_name, configured_executor_job
from mcp_coder.utils.argparse_types import positive_float, since_arg
from mcp_coder.utils.tee_output import tee_output


@contextmanager
def _tee(args: argparse.Namespace, parser: argparse.ArgumentParser) -> Iterator[None]:
    """Copy stdout to args.output while the block runs; no-op without --output.

    Exits 2 via parser.error with --list / --inspect or when the file exists.
    Only entering the copy is guarded, so an exception raised inside the block
    is never taken for an existing file.

    Args:
        args: Parsed arguments with output, list and inspect
        parser: The parser, for its error exit

    Yields:
        Nothing; sys.stdout copies to the file inside the block
    """
    if args.output is None:
        yield
        return
    if args.list or args.inspect is not None:
        parser.error("--output: watch mode only, not with --list or --inspect")
    with ExitStack() as stack:
        try:
            stack.enter_context(tee_output(args.output))
        except FileExistsError:
            parser.error(f"--output: {args.output} exists")
        yield


def main(argv: list[str] | None = None) -> int:  # noqa: C901  # complexity baseline, #1879
    """Run the tool.

    Args:
        argv: Command-line arguments (default: sys.argv[1:])

    Returns:
        Exit code, see the module docstring of mcp_coder.jenkins_tools.watch
    """
    parser = argparse.ArgumentParser(description="Watch Jenkins builds.")
    target = parser.add_mutually_exclusive_group()
    target.add_argument(
        "--issue", type=int, help="watch one issue's builds (default: all)"
    )
    target.add_argument(
        "--issues",
        metavar="N|OWNER/REPO#N[,...]",
        help="watch these issues (list mode, also with one entry); only issues in "
        "bot steps or status-10 - a human step returns your-turn at once",
    )
    parser.add_argument(
        "--epic",
        type=int,
        metavar="N",
        help="watch the epic's sub-issues at a bot step or status-10 (epic mode): one "
        "EVENT: line per issue, ends at RESULT: done <epic>; --issues adds children "
        "in other repos",
    )
    parser.add_argument(
        "--repo",
        help="coordinator section name (not owner/repo): display-name prefix with "
        "--issue, the repo of bare N with --issues and of --epic N",
    )
    parser.add_argument(
        "--job", help="job or folder path (default: the configured executor job)"
    )
    parser.add_argument(
        "--limit", type=int, default=30, help="newest N builds (default: 30)"
    )
    parser.add_argument(
        "--interval",
        type=positive_float,
        default=15,
        help="seconds between build listings (default: 15); a running build's log "
        f"is checked every {LOG_CHECK_MINUTES} min",
    )
    parser.add_argument(
        "--idle",
        type=positive_float,
        default=20,
        help="minutes (default: 20)",
    )
    parser.add_argument(
        "--stall",
        type=positive_float,
        default=60,
        help="minutes without new log output before a running build counts as stalled (default: 60)",
    )
    parser.add_argument(
        "--report",
        type=positive_float,
        default=120,
        help="minutes after which a still running build is reported (default: 120)",
    )
    parser.add_argument(
        "--log-dir", type=Path, default=Path(".scratch"), help="(default: .scratch)"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="only list the newest --limit builds (of --issue), oldest first, then exit",
    )
    parser.add_argument(
        "--inspect",
        type=int,
        nargs="+",
        metavar="N",
        help="only save and scan these builds' logs, then exit",
    )
    parser.add_argument(
        "--watch-only",
        action="store_true",
        help="skip the initial check of the newest build, e.g. right after a retry; "
        "with --epic the start read still runs",
    )
    parser.add_argument(
        "--since",
        type=since_arg,
        metavar="MINUTES|HH:MM[:SS]",
        help="all builds, --issues or --epic: first report each issue's unresolved failure of the "
        "last MINUTES or since the local clock time, then watch; replaces the "
        "initial check, also with --watch-only",
    )
    parser.add_argument("--output", type=Path, help="copy stdout to this new file")
    args = parser.parse_args(argv)
    if args.epic is not None and args.issue is not None:
        parser.error("--epic: not with --issue")
    if args.epic is not None and (args.list or args.inspect is not None):
        parser.error("--epic: watch mode only, not with --list or --inspect")
    if args.repo and args.issue is None and args.issues is None and args.epic is None:
        parser.error("--repo needs --issue, --issues or --epic")
    if args.since is not None and (
        args.issue is not None or args.list or args.inspect is not None
    ):
        parser.error(
            "--since works only when watching all builds, --issues or --epic "
            "(not with --issue, --list or --inspect)"
        )
    if args.issues is not None and (args.list or args.inspect is not None):
        parser.error("--issues: watch mode only, not with --list or --inspect")
    job = args.job or configured_executor_job()
    if args.inspect is not None and job is None:
        parser.error("--inspect needs --job (no single executor job configured)")

    pattern = issue_pattern(args.issue, args.repo) if args.issue is not None else None
    watch_list: WatchList | None = None
    notes: list[str] = []
    epic: Epic | None = None
    if args.epic is not None:
        try:
            epic, watch_list, notes = setup_epic(
                args.epic, args.issues, args.repo, job, Path.cwd()
            )
        except ValueError as e:
            parser.error(str(e))
        pattern = None  # watch() derives it from the epic's candidates
    elif args.issues is not None:
        try:
            watch_list, notes = setup_issues(args.issues, args.repo, job, Path.cwd())
        except ValueError as e:
            parser.error(str(e))
        pattern = combined_pattern(watch_list.entries)

    with _tee(args, parser):
        client = make_client()
        if client is None:
            return 3
        if args.inspect is not None:
            if job is None:  # checked above; narrows job to str
                parser.error(
                    "--inspect needs --job (no single executor job configured)"
                )
            saved = [
                inspect_log(
                    client, job, number, args.log_dir, build_name(client, job, number)
                )[0]
                for number in args.inspect
            ]
            return 0 if all(saved) else 3
        if args.list:
            try:
                builds = client.get_recent_builds(
                    limit=args.limit, path=job, name_pattern=pattern
                )
            except JenkinsError as e:
                print(f"Error: {e}", file=sys.stderr)
                return 3
            for build in reversed(builds):
                print(list_line(build))
            return 0
        options = Options(
            job=job,
            pattern=pattern,
            limit=args.limit,
            interval=args.interval,
            idle=args.idle,
            stall=args.stall,
            report=args.report,
            log_dir=args.log_dir,
            watch_only=args.watch_only,
            issue=args.issue,
            since=args.since,
            repo=args.repo,
        )
        log_cache = open_log_cache()
        try:
            if watch_list is not None:
                for note in notes:
                    say(note)
                result = watch(
                    client,
                    options,
                    issues=watch_list,
                    log_cache=log_cache,
                    epic=epic,
                )
            else:
                github, github_note = github_setup(args.issue, args.repo)
                if github_note:
                    say(github_note)
                result = watch(client, options, github=github, log_cache=log_cache)
            return 3 if result == "jenkins-error" else 0
        except JenkinsError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 3


def run() -> None:
    """Run main() as a script and exit with its code.

    Process-global settings live here and not in main(): tests calling main()
    would inherit them. stdout is switched to UTF-8 because logs hold non-ASCII
    ("→") that a Windows console's cp1252 stdout would raise on; library
    warnings and errors are disabled because they would print after the
    RESULT: line.
    """
    # Logs hold non-ASCII ("→"); a Windows console's cp1252 stdout would raise on them.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    # Library warnings and errors would print after the RESULT: line. Process-global,
    # so here and not in main(): tests calling main() would inherit it.
    logging.disable(logging.ERROR)
    sys.exit(main())
