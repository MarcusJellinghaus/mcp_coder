"""Audit which log sources cover each LLM prompt and each Jenkins build.

End to end over the four places a headless run leaves traces:

1. Claude Code transcripts (``~/.claude/projects``) - the turns CSV from
   ``extract_llm_timing.py --jenkins`` (run it first, same ``--days``).
2. MLflow - is there a step for the turn's Claude session, does it carry a
   step name, workflow/issue/build tags and a ``duration_ms`` metric?
3. Jenkins artifacts (``--artifacts``, one API call per build) - are the
   stream NDJSON files and the MCP server logs archived?
4. Jenkins builds - which builds ran no LLM turn at all.

Prints coverage percentages per source and field, per workflow, and writes
``logging_coverage_builds.csv`` next to the input CSVs.

Usage::

    python tools/workflow_timing/extract_llm_timing.py --days 10 --jenkins
    python tools/workflow_timing/logging_coverage.py --days 10 --artifacts
"""

import argparse
import csv
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sources import (  # type: ignore[import-not-found]  # noqa: E402
    build_artifacts,
    mlflow_steps,
)

_WANTED_TAGS = (
    "workflow",
    "issue_number",
    "repo",
    "ci.build_number",
    "mcp_coder_version",
)


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:5.1f}%" if whole else "    -"


def mlflow_coverage(turns: list[dict[str, str]], days: float) -> None:
    """Print how many turns have an MLflow step and which fields it carries."""
    steps = mlflow_steps(time.time() - days * 86400 - 86400)
    by_session: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for step in steps:
        if step["session_id"]:
            by_session[str(step["session_id"])].append(step)

    turns_by_session: dict[str, list[dict[str, str]]] = defaultdict(list)
    for turn in turns:
        turns_by_session[turn["session_id"]].append(turn)

    per_wf: dict[str, Counter[str]] = defaultdict(Counter)
    for session, session_turns in turns_by_session.items():
        logged = len(by_session.get(session, []))
        for i, turn in enumerate(sorted(session_turns, key=lambda t: t["start"])):
            c = per_wf[turn["workflow"]]
            c["turns"] += 1
            c["mlflow"] += int(i < logged)

    print("\n## MLflow: turns with a logged step (matched by Claude session id)")
    print(f"{'workflow':16s} {'turns':>6s} {'in MLflow':>10s}")
    for wf, c in sorted(per_wf.items(), key=lambda kv: -kv[1]["turns"]):
        print(f"{wf:16s} {c['turns']:6d} {_pct(c['mlflow'], c['turns']):>10s}")

    n = len(steps) or 1
    print(f"\n## MLflow: fields on the {len(steps)} steps in range")
    print(f"  step_name set         {_pct(sum(1 for s in steps if s['step_name']), n)}")
    print(
        f"  branch_name set       {_pct(sum(1 for s in steps if s['branch_name']), n)}"
    )
    print(
        f"  session_id set        {_pct(sum(1 for s in steps if s['session_id']), n)}"
    )
    print(
        f"  duration_ms metric    {_pct(sum(1 for s in steps if s['has_duration_metric']), n)}"
    )
    for tag in _WANTED_TAGS:
        print(f"  tag {tag:18s}{_pct(sum(1 for s in steps if tag in s['tags']), n)}")


def artifact_coverage(
    builds: list[dict[str, str]], turns: list[dict[str, str]], job: str | None
) -> list[dict[str, Any]]:
    """Check each build's archived artifacts against its LLM turns."""
    from _jenkins_join import (  # type: ignore[import-not-found]  # pylint: disable=import-outside-toplevel  # Jenkins only with --artifacts
        resolve_job,
    )

    from mcp_coder.jenkins_operations.client import (  # pylint: disable=import-outside-toplevel  # Jenkins only with --artifacts
        create_jenkins_client,
    )

    client = create_jenkins_client()
    job_path = resolve_job(job)
    turns_per_build = Counter(t["build"] for t in turns if t.get("build"))
    rows: list[dict[str, Any]] = []
    for i, build in enumerate(builds, 1):
        _url, paths = build_artifacts(client, job_path, int(build["build"]))
        streams = sum(
            1 for p in paths if "claude-sessions/" in p and p.endswith(".ndjson")
        )
        mcp_logs = sum(1 for p in paths if "/logs/mcp_" in p)
        crashes = sum(1 for p in paths if "/faulthandler/" in p)
        llm_turns = turns_per_build.get(build["build"], 0)
        rows.append(
            {
                **build,
                "transcript_turns": llm_turns,
                "stream_files": streams,
                "mcp_server_logs": mcp_logs,
                "faulthandler_logs": crashes,
                "artifacts": len(paths),
            }
        )
        if i % 100 == 0:
            print(f"  ...{i}/{len(builds)} builds")
    with_turns = [r for r in rows if r["transcript_turns"]]
    print(
        f"\n## Jenkins artifacts over {len(rows)} builds ({len(with_turns)} with LLM turns)"
    )
    print(
        f"  builds with stream NDJSON archived   {_pct(sum(1 for r in with_turns if r['stream_files']), len(with_turns))}"
    )
    print(
        f"  builds with MCP server logs archived {_pct(sum(1 for r in with_turns if r['mcp_server_logs']), len(with_turns))}"
    )
    streams = sum(r["stream_files"] for r in with_turns)
    turns_n = sum(r["transcript_turns"] for r in with_turns)
    print(f"  stream files / transcript turns      {streams} / {turns_n}")
    print(
        f"  builds with faulthandler crash logs  {sum(1 for r in rows if r['faulthandler_logs'])}"
    )
    return rows


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--input", default=".ml_flow_analysis")
    parser.add_argument("--days", type=float, default=10, help="same as the extraction")
    parser.add_argument(
        "--artifacts", action="store_true", help="query Jenkins artifacts per build"
    )
    parser.add_argument("--jenkins-job", help="job path (default: configured executor)")
    args = parser.parse_args(argv)

    base = Path(args.input)
    turns = _read(base / "llm_timing_turns.csv")
    builds = _read(base / "llm_timing_builds.csv")
    if not turns:
        print("No turns CSV: run extract_llm_timing.py --jenkins first")
        return 1

    print(
        f"## Transcripts: {len(turns)} turns, {sum(1 for t in turns if t.get('build'))} matched to a build"
    )
    no_llm = [b for b in builds if b.get("llm_turns") == "0"]
    if builds:
        print(f"## Jenkins: {len(builds)} builds, {len(no_llm)} without any LLM turn")
    mlflow_coverage(turns, args.days)
    if args.artifacts and builds:
        rows = artifact_coverage(builds, turns, args.jenkins_job)
        out = base / "logging_coverage_builds.csv"
        with out.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nPer-build rows -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
