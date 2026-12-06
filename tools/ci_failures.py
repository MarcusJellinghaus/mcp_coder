#!/usr/bin/env python3
"""Find out why GitHub Actions CI runs went red over the last days.

Lists the CI runs of one or more repos, downloads the failed-step logs of every
red run, classifies each failed job from its log (pytest test ids, mypy, pylint
and ruff rules, vulture findings, oversized files, install errors, ...) and
infers the workflow stage from the head commit title (``Implement step 2/5:``,
``Code review round 1:``, ...).

Red push runs in a row on one branch form an *episode*. The stage of its first
red run introduced the failure; later runs only carry it along (the implement
workflow fixes CI after its last step, not per step). Commits without a stage
label that follow a red run are reported as ``after-red``: the CI-fix loop or a
manual fix.

Usage:
    python tools/ci_failures.py [--repo NAME ...] [--days 10] [--workflow ci.yml] [--outdir DIR]

``--repo`` takes ``owner/name`` or a bare name (owner of the current repo);
default: the current repo. Writes to ``--outdir``:

- ``runs.csv``: every run with its stage and episode
- ``failures.csv``: one row per failed job, with signatures and evidence lines
- ``episodes.csv``: one row per red episode
- ``report.md``: the summary
- ``logs/<repo>/<run id>.log``: raw failed-job logs, downloaded once and reused

Needs an authenticated ``gh`` CLI.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

RED = frozenset({"failure", "timed_out", "startup_failure"})

_STAGES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("implement", re.compile(r"^Implement\b")),
    ("plan-creation", re.compile(r"^(Plan creation|Initial plan generated)\b")),
    ("plan-review", re.compile(r"^Plan review\b")),
    ("code-review", re.compile(r"^Code review\b")),
    ("review-log", re.compile(r"^Add review round log\b")),
    ("pr-creation", re.compile(r"^PR creation\b")),
)
_IMPLEMENT_STEP = re.compile(r"^Implement step (\d+/\d+)")
_ISSUE_BRANCH = re.compile(r"^(\d+)-")

# "<job>\t<step>\t<timestamp> <text>" as printed by `gh run view --log-failed`
_LOG_LINE = re.compile(r"^([^\t]*)\t([^\t]*)\t\ufeff?\S+Z ?(.*)$")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_NOISE = re.compile(r"^(##\[(group|endgroup)\]|shell: |env:|  [A-Z_0-9]+: )")
_STEP_START = re.compile(r"^##\[group\]Run ")
_STEP_ERROR = re.compile(r"^##\[error\]")

# A signature seen in episodes on this many branches within a day points at
# main or the environment rather than at the branch's own change.
CROSS_BRANCH_MIN = 3


@dataclass(frozen=True)
class Parser:
    """A log-line pattern and the signature it yields."""

    pattern: re.Pattern[str]
    signature: Callable[[re.Match[str]], str]
    job: re.Pattern[str] | None = None  # only for jobs whose name matches


def _p(
    regex: str, sig: Callable[[re.Match[str]], str], job: str | None = None
) -> Parser:
    return Parser(re.compile(regex), sig, re.compile(job) if job else None)


PARSERS: tuple[Parser, ...] = (
    _p(r"^(?:FAILED|ERROR) ((?:tests?/)?\S+\.py\S*)", lambda m: f"pytest:{m[1]}"),
    _p(
        r"^\S+\.py:\d+: error: .*?(?:\[([\w-]+)\])?\s*$",
        lambda m: f"mypy:{m[1] or 'error'}",
    ),
    _p(
        r"^\S+\.py:\d+:\d+: [CRWEF]\d{4}: .*\(([\w-]+)\)\s*$",
        lambda m: f"pylint:{m[1]}",
    ),
    _p(r"^\S+\.py:\d+:\d+: ([A-Z]+\d+) ", lambda m: f"ruff:{m[1]}", job=r"^ruff$"),
    _p(r"^([A-Z]{1,3}\d{3,4}) (?:\[\*\] )?\S", lambda m: f"ruff:{m[1]}", job=r"^ruff$"),
    _p(r"^([a-z0-9]+(?:-[a-z0-9]+)+): \S", lambda m: f"ruff:{m[1]}", job=r"^ruff$"),
    _p(r"^Would reformat: (\S+)", lambda m: "ruff-format:reformat"),
    _p(r"^\d+ files? would be reformatted", lambda m: "ruff-format:reformat"),
    _p(r"^\S+\.py:\d+: (unused \w+)", lambda m: f"vulture:{m[1]}"),
    _p(r"^(.+?)\s+BROKEN\b", lambda m: f"import-linter:{m[1]}"),
    _p(r"^\s+- (\S+): \d+ lines$", lambda m: f"file-size:{m[1]}"),
    _p(r"\b(DEP\d{3})\b", lambda m: f"deptry:{m[1]}"),
    _p(r"Found forbidden folder matching '([^']+)'", lambda m: f"forbidden:{m[1]}"),
    _p(r"No solution found when resolving", lambda m: "install:no-solution"),
    _p(
        r"(Failed to fetch|error sending request|Connection reset|"
        r"Could not resolve host|HTTP status server error|status code 5\d\d)",
        lambda m: "network",
    ),
    _p(r"exceeded the maximum execution time", lambda m: "job-timeout"),
    _p(r"^##\[error\]The operation was canceled", lambda m: "job-cancelled"),
)

# Only used when no specific parser matched the job.
FALLBACK: tuple[Parser, ...] = (
    _p(
        r"^##\[error\](?!Process completed with exit code)(.{1,80})",
        lambda m: f"error:{m[1].strip()}",
    ),
    _p(r"^E?\s*(\w+(?:Error|Exception)):", lambda m: f"exception:{m[1]}"),
    _p(r"^(?:❌|ERROR:?)\s*(.{1,80})", lambda m: f"error:{m[1].strip()}"),
)


@dataclass
class Run:
    """One CI workflow run, with the stage inferred from its head commit."""

    repo: str
    run_id: int
    attempt: int
    created: datetime
    branch: str
    sha: str
    event: str
    conclusion: str
    title: str
    url: str
    stage: str = ""
    step: str = ""
    episode: int = 0

    @property
    def red(self) -> bool:
        """Whether the run failed (cancelled runs don't count)."""
        return self.conclusion in RED

    @property
    def issue(self) -> str:
        """Issue number from an ``<issue>-<slug>`` branch, else empty."""
        m = _ISSUE_BRANCH.match(self.branch)
        return m[1] if m else ""

    @property
    def label(self) -> str:
        """Stage plus implement step, e.g. ``implement 2/5``."""
        return f"{self.stage} {self.step}".strip()


@dataclass
class JobFailure:
    """One failed job of a red run."""

    run: Run
    job: str
    failed_step: str
    signatures: Counter[str] = field(default_factory=Counter)
    evidence: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        """``check`` when the check itself failed, else ``infra``."""
        step = self.failed_step
        is_check = step.startswith("Run ") or step.startswith("Check for")
        return "check" if is_check or not step else "infra"

    def top(self, n: int = 5) -> str:
        """The n most frequent signatures as ``sig xN; ...``."""
        return "; ".join(f"{s} x{c}" for s, c in self.signatures.most_common(n))


@dataclass
class Episode:
    """Red push runs in a row on one branch, and what ended them."""

    episode_id: int
    runs: list[Run]
    jobs: list[JobFailure] = field(default_factory=list)  # of the first red run
    green: Run | None = None
    same_sha_green: bool = False

    @property
    def first(self) -> Run:
        """The run that introduced the failure."""
        return self.runs[0]

    @property
    def minutes(self) -> float | None:
        """Minutes from the first red run to the green run."""
        if self.green is None:
            return None
        return (self.green.created - self.first.created).total_seconds() / 60

    @property
    def signatures(self) -> set[str]:
        """Signatures of the first red run."""
        return {s for jf in self.jobs for s in jf.signatures}


# --------------------------------------------------------------------------- gh


def _gh(args: list[str], timeout: int = 180) -> str:
    # stdlib only: importing mcp_coder would tie this diagnostic to a working venv.
    # Retries: a run makes hundreds of calls and GitHub drops one now and then.
    error = ""
    for attempt in range(3):
        if attempt:
            time.sleep(5 * attempt)
        try:
            # gh is resolved from PATH on purpose; the argv is fixed, no shell
            result = subprocess.run(  # nosec B603 B607
                ["gh", *args],  # noqa: S607
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            error = f"timed out after {timeout}s"
            continue
        if result.returncode == 0:
            return result.stdout
        error = result.stderr.strip()
    raise RuntimeError(f"gh {' '.join(args)}: {error}")


def resolve_repos(names: list[str]) -> list[str]:
    """Turn bare repo names into ``owner/name`` using the current repo's owner."""
    current = _gh(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"])
    current = current.strip()
    if not names:
        return [current]
    owner = current.split("/")[0]
    return [n if "/" in n else f"{owner}/{n}" for n in names]


def list_runs(repo: str, workflow: str, since: date) -> list[Run]:
    """All runs of ``workflow`` created on or after ``since``."""
    fields = "attempt,conclusion,createdAt,databaseId,displayTitle,event,headBranch,headSha,url"
    raw = _gh(
        ["run", "list", "-R", repo, "--workflow", workflow, "--limit", "3000"]
        + ["--created", f">={since.isoformat()}", "--json", fields]
    )
    runs = [
        Run(
            repo=repo,
            run_id=int(r["databaseId"]),
            attempt=int(r.get("attempt") or 1),
            created=datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")),
            branch=r["headBranch"],
            sha=r["headSha"],
            event=r["event"],
            conclusion=r["conclusion"] or "",
            title=r["displayTitle"],
            url=r["url"],
        )
        for r in json.loads(raw)
    ]
    return sorted(runs, key=lambda r: r.created)


def failed_log(run: Run, logdir: Path) -> str:
    """The failed-job log of a run, cached under ``logdir``."""
    path = logdir / run.repo.split("/")[1] / f"{run.run_id}.log"
    if path.exists():
        return path.read_text(encoding="utf-8")
    text = _gh(["run", "view", str(run.run_id), "-R", run.repo, "--log-failed"], 300)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def failed_jobs(run: Run) -> dict[str, str]:
    """Failed job name -> name of its first failed step."""
    raw = _gh(["run", "view", str(run.run_id), "-R", run.repo, "--json", "jobs"])
    jobs: dict[str, str] = {}
    for job in json.loads(raw)["jobs"]:
        if job["conclusion"] not in RED:
            continue
        steps = [s["name"] for s in job.get("steps", []) if s["conclusion"] in RED]
        jobs[job["name"]] = steps[0] if steps else ""
    return jobs


# ------------------------------------------------------------------- analysis


def assign_stages(runs: list[Run]) -> None:
    """Set ``stage`` and ``step`` of every run (runs sorted by creation time)."""
    last_red: dict[tuple[str, str], bool] = {}
    for run in runs:
        key = (run.repo, run.branch)
        m = _IMPLEMENT_STEP.match(run.title)
        run.step = m[1] if m else ""
        label = next((s for s, p in _STAGES if p.match(run.title)), "")
        if run.branch == "main":
            run.stage = "main"
        elif run.branch.startswith("dependabot/") or run.title.startswith("build(deps"):
            run.stage = "dependabot"
        elif label:
            run.stage = label
        elif last_red.get(key):
            run.stage = "after-red"
        else:
            run.stage = "unlabelled"
        if run.event == "push" and run.conclusion:
            last_red[key] = run.red


def build_episodes(runs: list[Run]) -> list[Episode]:
    """Group red push runs in a row per branch (runs sorted by creation time)."""
    by_branch: dict[tuple[str, str], list[Run]] = defaultdict(list)
    for run in runs:
        by_branch[(run.repo, run.branch)].append(run)
    episodes: list[Episode] = []
    for branch_runs in by_branch.values():
        green_shas = {r.sha for r in branch_runs if r.conclusion == "success"}
        current: Episode | None = None
        for run in branch_runs:
            if run.event != "push" or not run.conclusion:
                continue
            if run.red:
                if current is None:
                    current = Episode(len(episodes) + 1, [])
                    current.same_sha_green = run.sha in green_shas
                    episodes.append(current)
                current.runs.append(run)
                run.episode = current.episode_id
            elif current is not None:
                if run.conclusion == "success":
                    current.green = run
                current = None
    return sorted(episodes, key=lambda e: e.first.created)


def split_log(text: str) -> dict[str, list[str]]:
    """Job name -> cleaned lines from a ``--log-failed`` dump."""
    jobs: dict[str, list[str]] = defaultdict(list)
    for raw in text.splitlines():
        m = _LOG_LINE.match(raw)
        if m:
            jobs[m[1]].append(_ANSI.sub("", m[3]).rstrip())
    return jobs


def failed_section(lines: list[str]) -> list[str]:
    """The lines of the step that failed: from its ``Run`` header to the error.

    ``gh`` labels every line "UNKNOWN STEP", so the step is found by position.
    """
    err = next((i for i, ln in enumerate(lines) if _STEP_ERROR.match(ln)), None)
    if err is None:
        return lines
    start = max(
        (i for i in range(err) if _STEP_START.match(lines[i])),
        default=0,
    )
    return lines[start : err + 1]


def _apply(
    parsers: Iterable[Parser], job: str, lines: list[str], failure: JobFailure
) -> None:
    for line in lines:
        for parser in parsers:
            if parser.job and not parser.job.search(job):
                continue
            m = parser.pattern.search(line)
            if m:
                failure.signatures[parser.signature(m)] += 1
                if len(failure.evidence) < 8 and line not in failure.evidence:
                    failure.evidence.append(line[:240])
                break


def classify(run: Run, job: str, step: str, lines: list[str]) -> JobFailure:
    """Signatures and evidence lines of one failed job."""
    failure = JobFailure(run=run, job=job, failed_step=step)
    section = failed_section(lines)
    _apply(PARSERS, job, section, failure)
    if not failure.signatures:
        _apply(FALLBACK, job, section, failure)
    if not failure.evidence:
        tail = [ln for ln in section if ln.strip() and not _NOISE.match(ln)]
        failure.evidence = [ln[:240] for ln in tail[-10:]]
    if not failure.signatures:
        failure.signatures["unclassified"] += 1
    return failure


def analyse_run(run: Run, logdir: Path) -> list[JobFailure]:
    """Classify every failed job of a red run."""
    jobs = failed_jobs(run)
    by_job = split_log(failed_log(run, logdir))
    names = list(jobs) or list(by_job) or ["<no failed job>"]
    return [classify(run, n, jobs.get(n, ""), by_job.get(n, [])) for n in names]


def cross_branch(episodes: list[Episode]) -> dict[str, int]:
    """Signature -> most branches it broke within one day (>= CROSS_BRANCH_MIN)."""
    hits: dict[str, list[Episode]] = defaultdict(list)
    for ep in episodes:
        for sig in ep.signatures:
            hits[sig].append(ep)
    result: dict[str, int] = {}
    for sig, eps in hits.items():
        best = 0
        for ep in eps:
            window = {
                (e.first.repo, e.first.branch)
                for e in eps
                if abs((e.first.created - ep.first.created).total_seconds()) < 86400
            }
            best = max(best, len(window))
        if best >= CROSS_BRANCH_MIN and sig != "unclassified":
            result[sig] = best
    return result


# --------------------------------------------------------------------- output


def _short(repo: str) -> str:
    return repo.split("/")[1]


def _minutes(ep: Episode) -> str:
    return "" if ep.minutes is None else f"{ep.minutes:.0f}"


def write_csvs(
    outdir: Path, runs: list[Run], failures: list[JobFailure], episodes: list[Episode]
) -> None:
    """Write runs.csv, failures.csv and episodes.csv."""
    with (outdir / "runs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["repo", "run_id", "attempt", "created", "branch", "issue", "event"]
            + ["conclusion", "stage", "step", "episode", "title", "sha", "url"]
        )
        for r in runs:
            w.writerow(
                [r.repo, r.run_id, r.attempt, r.created.isoformat(), r.branch]
                + [r.issue, r.event, r.conclusion, r.stage, r.step, r.episode or ""]
                + [r.title, r.sha, r.url]
            )
    with (outdir / "failures.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["repo", "run_id", "created", "branch", "issue", "stage", "step"]
            + ["episode", "title", "job", "failed_step", "kind", "signatures"]
            + ["evidence", "url"]
        )
        for jf in failures:
            r = jf.run
            w.writerow(
                [r.repo, r.run_id, r.created.isoformat(), r.branch, r.issue]
                + [r.stage, r.step, r.episode or "", r.title, jf.job, jf.failed_step]
                + [jf.kind, jf.top(20), " | ".join(jf.evidence), r.url]
            )
    with (outdir / "episodes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["episode", "repo", "branch", "issue", "started", "start_stage"]
            + ["red_runs", "stages_while_red", "failed_jobs", "signatures"]
            + ["green_stage", "minutes_to_green", "same_sha_green", "first_url"]
        )
        for ep in episodes:
            r = ep.first
            w.writerow(
                [ep.episode_id, r.repo, r.branch, r.issue, r.created.isoformat()]
                + [r.label, len(ep.runs), " > ".join(x.label for x in ep.runs)]
                + [", ".join(jf.job for jf in ep.jobs)]
                + ["; ".join(sorted(ep.signatures))]
                + [ep.green.label if ep.green else "", _minutes(ep)]
                + [ep.same_sha_green, r.url]
            )


def _table(header: list[str], rows: Iterable[Iterable[object]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in rows:
        cells = [str(c).replace("|", "\\|").replace("\n", " ") for c in row]
        out.append("| " + " | ".join(cells) + " |")
    return out + [""]


def _pct(part: int, total: int) -> str:
    return f"{100 * part / total:.1f}%" if total else "-"


def _overview(runs: list[Run], episodes: list[Episode], repos: list[str]) -> list[str]:
    rows = []
    for repo in repos:
        rr = [r for r in runs if r.repo == repo]
        red = sum(r.red for r in rr)
        eps = sum(e.first.repo == repo for e in episodes)
        rows.append([_short(repo), len(rr), red, _pct(red, len(rr)), eps])
    note = (
        "An *episode* is a streak of red push runs on one branch; it is "
        "credited to the stage of its first red run."
    )
    return ["## Overview", "", note, ""] + _table(
        ["repo", "runs", "red runs", "red %", "red episodes"], rows
    )


def _by_stage(runs: list[Run], episodes: list[Episode], repos: list[str]) -> list[str]:
    rows = []
    for stage in sorted({r.stage for r in runs}):
        row: list[object] = [stage]
        n_runs = n_eps = 0
        for repo in repos:
            rr = sum(r.repo == repo and r.stage == stage for r in runs)
            ee = sum(e.first.repo == repo and e.first.stage == stage for e in episodes)
            row.append(f"{ee}/{rr}" if rr else "")
            n_runs, n_eps = n_runs + rr, n_eps + ee
        rows.append(row + [f"{n_eps}/{n_runs}", _pct(n_eps, n_runs)])
    rows.sort(key=lambda row: -int(str(row[-2]).split("/")[0]))
    header = (
        ["stage"]
        + [f"{_short(r)} episodes/runs" for r in repos]
        + ["all", "episodes per run"]
    )
    note = (
        "`after-red`: unlabelled commit right after a red run on the branch "
        "(CI-fix loop or manual fix). `unlabelled`: other commits without a "
        "stage label (interactive sessions, manual work)."
    )
    return ["## Red episodes by the stage that started them", "", note, ""] + _table(
        header, rows
    )


def _by_check(episodes: list[Episode], xb: dict[str, int]) -> list[str]:
    groups: dict[str, list[tuple[Episode, JobFailure]]] = defaultdict(list)
    for ep in episodes:
        for jf in ep.jobs:
            groups[jf.job].append((ep, jf))
    rows = []
    for job, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        sigs: Counter[str] = Counter()
        for _, jf in items:
            sigs.update(set(jf.signatures))
        stages = Counter(ep.first.stage for ep, _ in items)
        own = sum(not (ep.signatures & xb.keys()) for ep, _ in items)
        rows.append(
            [
                job,
                len(items),
                own,
                sum(jf.kind == "infra" for _, jf in items),
                ", ".join(f"{k} {v}" for k, v in stages.most_common()),
                "; ".join(f"{s} ({c})" for s, c in sigs.most_common(4)),
            ]
        )
    header = ["check", "episodes", "not cross-branch", "infra", "start stages"]
    return ["## Red episodes by failed check (first red run)", ""] + _table(
        header + ["top signatures"], rows
    )


def _top_signatures(episodes: list[Episode], xb: dict[str, int]) -> list[str]:
    eps_by_sig: dict[str, list[Episode]] = defaultdict(list)
    for ep in episodes:
        for sig in ep.signatures:
            eps_by_sig[sig].append(ep)
    top = sorted(eps_by_sig, key=lambda s: -len(eps_by_sig[s]))[:30]
    rows = []
    for sig in top:
        eps = eps_by_sig[sig]
        stages = Counter(e.first.stage for e in eps)
        repos = Counter(_short(e.first.repo) for e in eps)
        rows.append(
            [
                sig,
                len(eps),
                f"yes ({xb[sig]} branches)" if sig in xb else "",
                ", ".join(f"{k} {v}" for k, v in repos.items()),
                ", ".join(f"{k} {v}" for k, v in stages.most_common()),
            ]
        )
    note = (
        f"*cross-branch*: the signature broke {CROSS_BRANCH_MIN}+ branches "
        "within a day, so main or the environment is the likely cause, not "
        "the branch's change."
    )
    return ["## Top signatures", "", note, ""] + _table(
        ["signature", "episodes", "cross-branch", "repos", "start stages"], rows
    )


def _recovery(episodes: list[Episode]) -> list[str]:
    minutes = [m for e in episodes if (m := e.minutes) is not None]
    lengths = Counter(len(e.runs) for e in episodes)
    greens = Counter(e.green.stage if e.green else "(still red)" for e in episodes)
    flaky = sum(e.same_sha_green for e in episodes)
    lines = ["## Recovery", ""]
    if minutes:
        lines.append(
            f"Minutes from the first red run to green: median "
            f"{statistics.median(minutes):.0f}, max {max(minutes):.0f}."
        )
    lines += [
        f"Episodes whose first red commit was green in another run (rerun, "
        f"i.e. flaky): {flaky} of {len(episodes)}.",
        "",
    ]
    lines += _table(
        ["stage of the commit that turned it green", "episodes"], greens.most_common()
    )
    lines += _table(
        ["red push runs in the episode", "episodes"], sorted(lengths.items())
    )
    return lines


def _episode_list(episodes: list[Episode], xb: dict[str, int]) -> list[str]:
    rows = []
    for ep in sorted(episodes, key=lambda e: e.first.created, reverse=True):
        r = ep.first
        checks = "<br>".join(f"**{jf.job}**: {jf.top(3)}" for jf in ep.jobs)
        flag = " (cross-branch)" if ep.signatures & xb.keys() else ""
        green = (
            f"{ep.green.label} after {_minutes(ep)} min" if ep.green else "still red"
        )
        rows.append(
            [
                r.created.strftime("%m-%d %H:%M"),
                f"[{_short(r.repo)} {r.run_id}]({r.url})",
                r.issue or r.branch[:30],
                r.label,
                len(ep.runs),
                checks + flag,
                green,
            ]
        )
    header = ["started", "first red run", "issue", "stage", "red runs"]
    return ["## Red episodes (newest first)", ""] + _table(
        header + ["failed checks", "green"], rows
    )


def _unclassified(failures: list[JobFailure]) -> list[str]:
    todo = [jf for jf in failures if "unclassified" in jf.signatures]
    if not todo:
        return ["## Unclassified jobs", "", "None.", ""]
    lines = ["## Unclassified jobs", "", "Read these logs by hand:", ""]
    for jf in todo:
        run = jf.run
        lines.append(f"- {_short(run.repo)} {run.run_id} `{jf.job}` ({jf.failed_step})")
        lines += [f"    - `{ln}`" for ln in jf.evidence[-5:]]
    return lines + [""]


def write_report(
    path: Path,
    repos: list[str],
    since: date,
    runs: list[Run],
    failures: list[JobFailure],
    episodes: list[Episode],
) -> None:
    """Write the markdown summary."""
    xb = cross_branch(episodes)
    lines = [
        f"# CI failures since {since.isoformat()}",
        "",
        f"Repos: {', '.join(repos)}. Generated by `tools/ci_failures.py`.",
        "",
    ]
    lines += _overview(runs, episodes, repos)
    lines += _by_stage(runs, episodes, repos)
    lines += _by_check(episodes, xb)
    lines += _top_signatures(episodes, xb)
    lines += _recovery(episodes)
    lines += _episode_list(episodes, xb)
    lines += _unclassified(failures)
    path.write_text("\n".join(lines), encoding="utf-8")


# ----------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", action="append", default=[], help="repeatable")
    parser.add_argument("--days", type=int, default=10)
    parser.add_argument("--workflow", default="ci.yml")
    parser.add_argument("--outdir", type=Path)
    args = parser.parse_args(argv)

    today = datetime.now(UTC).date()
    since = today - timedelta(days=args.days)
    outdir: Path = args.outdir or Path(".scratch") / f"ci_failures_{today:%Y%m%d}"
    outdir.mkdir(parents=True, exist_ok=True)
    repos = resolve_repos(args.repo)

    runs: list[Run] = []
    for repo in repos:
        repo_runs = list_runs(repo, args.workflow, since)
        print(f"{repo}: {len(repo_runs)} runs, {sum(r.red for r in repo_runs)} red")
        runs += repo_runs
    runs.sort(key=lambda r: r.created)
    assign_stages(runs)
    episodes = build_episodes(runs)
    first_runs = {ep.first.run_id: ep for ep in episodes}

    failures: list[JobFailure] = []
    red_runs = [r for r in runs if r.red]
    for i, run in enumerate(red_runs, 1):
        jobs = analyse_run(run, outdir / "logs")
        failures += jobs
        if run.run_id in first_runs:
            first_runs[run.run_id].jobs = jobs
        summary = "; ".join(f"{jf.job}: {jf.top(2)}" for jf in jobs)
        print(
            f"[{i}/{len(red_runs)}] {_short(run.repo)} {run.run_id} {run.label}: {summary}"
        )

    write_csvs(outdir, runs, failures, episodes)
    write_report(outdir / "report.md", repos, since, runs, failures, episodes)
    print(f"Report: {outdir / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
