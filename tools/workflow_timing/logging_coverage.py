"""Audit which log sources cover each LLM prompt and each Jenkins build.

End to end over the four places a headless run leaves traces:

1. Claude Code transcripts (``~/.claude/projects``) - the turns CSV from
   ``extract_llm_timing.py --jenkins`` (run it first, same ``--days``).
2. MLflow - is there a step for the turn's Claude session; how many steps
   per workflow; on Jenkins-workflow steps, are step name, branch, stream-file
   URL, step start time, workflow/repo/issue/version/CI tags and a
   ``duration_ms`` metric set?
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
from _sources import mlflow_steps  # type: ignore[import-not-found]  # noqa: E402

# Workflows that run on Jenkins; field coverage is measured over their steps
# only, as interactive ``prompt`` sessions carry no CI context.
_JENKINS_WORKFLOWS = (
    "create-plan",
    "review-plan",
    "implement",
    "review-implementation",
    "create-pr",
    "fix-conflict",
    "fix-ci",
)
_WANTED_TAGS = (
    "workflow",
    "repo",
    "issue_number",
    "branch_name",
    "mcp_coder_version",
    "ci.job_name",
    "ci.build_number",
    "ci.build_url",
    "ci.executor",
)
_STEP_FIELDS = (
    ("step_name set", "step_name"),
    ("branch_name set", "branch_name"),
    ("session_id set", "session_id"),
    ("stream_file_url set", "stream_file_url"),
    ("duration_ms metric", "has_duration_metric"),
    ("step times set", "started_at"),
)


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:5.1f}%" if whole else "    -"


def step_field_counts(
    steps: list[dict[str, Any]],
) -> tuple[Counter[str], Counter[str], int]:
    """Count MLflow steps per workflow and the fields set on Jenkins-workflow steps.

    Args:
        steps: Rows from ``_sources.mlflow_steps``.

    Returns:
        Steps per workflow (no workflow -> ``"unknown"``), how many
        Jenkins-workflow steps have each field set (keys as printed, e.g.
        ``"step_name set"``, ``"tag ci.build_url"``), and the number of
        Jenkins-workflow steps.
    """
    per_wf = Counter(str(s["workflow"] or "unknown") for s in steps)
    wf_steps = [s for s in steps if s["workflow"] in _JENKINS_WORKFLOWS]
    fields: Counter[str] = Counter()
    for step in wf_steps:
        for label, key in _STEP_FIELDS:
            fields[label] += int(bool(step[key]))
        for tag in _WANTED_TAGS:
            fields[f"tag {tag}"] += int(bool(step["tags"].get(tag)))
    return per_wf, fields, len(wf_steps)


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

    step_wf, fields, n = step_field_counts(steps)
    print(f"\n## MLflow: steps per workflow ({len(steps)} steps in range)")
    for wf, count in step_wf.most_common():
        print(f"{wf:24s} {count:6d}")

    print(f"\n## MLflow: fields on the {n} Jenkins-workflow steps")
    labels = [label for label, _key in _STEP_FIELDS]
    labels += [f"tag {tag}" for tag in _WANTED_TAGS]
    for label in labels:
        print(f"  {label:24s}{_pct(fields[label], n)}")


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
        paths = client.get_build_artifacts(job_path, int(build["build"]))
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
