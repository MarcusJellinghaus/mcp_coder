"""Download console logs of recent Jenkins builds.

Writes one UTF-8 file per selected build to the output directory, named after
the build's display name when it set one, plus an ``index.csv`` listing the
builds. Prints the written log paths. All Jenkins logic lives in
``mcp_coder.jenkins_operations``; this module only parses arguments,
writes files and sets the exit code.

Usage:
    python tools/jenkins_download_logs.py [--limit N] [--job PATH | --all-jobs] [--status a,b] [--name-pattern REGEX] [--outdir DIR]
"""

import argparse
import sys
from pathlib import Path

from mcp_coder.jenkins_operations import JenkinsError
from mcp_coder.jenkins_operations.log_files import (
    INDEX_FILENAME,
    assign_filenames,
    save_log,
    write_index,
)

from .builds import add_selection_args, make_client, resolve_job

DEFAULT_STATUS = "failure,aborted,unstable"


def main(argv: list[str] | None = None) -> int:
    """Run the tool.

    Args:
        argv: Command-line arguments (default: sys.argv[1:])

    Returns:
        Exit code: 0 on success, 1 on configuration or Jenkins errors
    """
    parser = argparse.ArgumentParser(
        description="Download console logs of recent Jenkins builds."
    )
    add_selection_args(parser, DEFAULT_STATUS)
    parser.add_argument(
        "--outdir",
        type=Path,
        default=Path("."),
        help=(
            "output directory (default: .); created with parents if missing, "
            "existing files are overwritten"
        ),
    )
    args = parser.parse_args(argv)
    client = make_client()
    if client is None:
        return 1
    try:
        builds = client.get_recent_builds(
            limit=args.limit,
            path=resolve_job(args),
            statuses=args.status,
            name_pattern=args.name_pattern,
        )
        filenames = assign_filenames(builds)
        args.outdir.mkdir(parents=True, exist_ok=True)
        for build, name in zip(builds, filenames, strict=True):
            path = args.outdir / name
            save_log(path, client.get_console_output(build.job_path, build.number))
            print(path)
        write_index(args.outdir / INDEX_FILENAME, builds, filenames)
    except JenkinsError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Error writing logs to '{args.outdir}': {e}", file=sys.stderr)
        return 1
    return 0
