r"""Jenkins permission diagnostics.

python-jenkins converts 401/403/500 responses into ``JenkinsException(msg +
"\n" + response.text)`` and 404 into ``NotFoundException``, discarding the
response object. That means neither the failing endpoint nor the response body
survives in a usable form: the endpoint is unrecoverable and the body arrives
as ~60 lines of HTML.

This module answers both questions after the fact, by issuing its own probe
requests on an injected ``requests.Session``:

- :func:`extract_jenkins_error` reduces a Jenkins error page to its one useful
  sentence.
- :func:`probe` performs a single introspection request that never raises.
- :func:`diagnose_403` / :func:`diagnose_404` return the complete
  operator-facing diagnosis - cause, remedy and the docs pointer. Callers only
  prefix their own context.

The session must be the one python-jenkins itself uses (see
``JenkinsClient.probe_session``): a fresh session inherits neither the retry adapter
nor the TLS/header configuration, and would misreport transport problems as
permission problems.

Security:
    A Jenkins error page contains a live CSRF crumb and the username. Log only
    the extracted sentence, never the raw page above DEBUG.
"""

import html as html_lib
import re
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

from requests import RequestException, Session

DOCS_POINTER = "See docs/repository-setup/jenkins.md"

# session.get() bypasses Jenkins._request, and the library's own timeout lives
# on the Jenkins object rather than on the session, so probes must pass one.
_PROBE_TIMEOUT = 10

# A diagnosis is a log line, not a document: cap whatever we extract.
_MAX_ERROR_LEN = 200

# The useful sentence sits in <p class="error">, but the observed page wraps it
# in an HTML comment and never closes the tag - so stop at whichever of </p>,
# a comment opener, a heading or the end of the body comes first.
_ERROR_PARAGRAPH_RE = re.compile(
    r"<p[^>]*class=[\"']?error[\"']?[^>]*>(.*?)(?:</p>|<!--|<h[1-6]|\Z)",
    re.DOTALL | re.IGNORECASE,
)
_HEADING_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")

# The statuses Jenkins uses to hide or refuse an item. Only these count as a
# probe having answered "not readable"; anything else answered nothing.
_DENIED_STATUSES = (401, 403, 404)


@dataclass(frozen=True)
class ProbeResult:
    """Outcome of a single probe request.

    Attributes:
        status: HTTP status code, or None if the request never completed
            (DNS, TLS, connection refused).
        url: Absolute URL that was probed.
        error_text: Extracted Jenkins error sentence, the transport error when
            status is None, or None when there is nothing to report.
    """

    status: int | None
    url: str
    error_text: str | None


def job_url_path(job_path: str) -> str:
    """Convert a Jenkins job path into the URL path Jenkins serves it under.

    Jenkins nests folders as ``/job/<name>`` segments, so
    "Tests/mcp-coder-test" becomes "/job/Tests/job/mcp-coder-test". Each
    segment is URL-encoded to handle spaces and special characters.

    Args:
        job_path: Slash-separated job path, e.g. "Tests/mcp-coder-test".
            Leading and trailing slashes are tolerated.

    Returns:
        The URL path only (no scheme or host), e.g.
        "/job/Tests/job/mcp-coder-test".
    """
    parts = [part for part in job_path.split("/") if part]
    return "/job/" + "/job/".join(quote(part, safe="") for part in parts)


def job_path_from_build_url(url: str) -> str | None:
    """Recover the job path from a Jenkins build or job URL.

    The inverse of :func:`job_url_path`. Only the ``/job/<name>`` segments are
    read, so the scheme, host and any context path are ignored: Jenkins builds
    these URLs from its own root URL, which need not match the configured one.

    Args:
        url: e.g. "http://localhost:8080/job/Tests/job/my%20job/42/".

    Returns:
        The decoded job path, e.g. "Tests/my job", or None if the URL has no
        ``/job/`` segment.
    """
    path = urlsplit(url).path
    start = path.find("/job/")
    if start == -1:
        return None
    # ["job", "Tests", "job", "my%20job", "42"]: names sit at the odd indices
    segments = path[start:].strip("/").split("/")
    return "/".join(unquote(name) for name in segments[1::2])


def extract_jenkins_error(body: str) -> str | None:
    """Reduce a Jenkins error page to its single error sentence.

    Deliberately tolerant: Jenkins error pages are not well-formed, and in the
    observed 403 page the sentence sits inside an HTML comment with no closing
    ``</p>``. When no marker is recognised the whole body is used, stripped and
    truncated, rather than returning nothing.

    Args:
        body: Raw response body, usually HTML.

    Returns:
        The error sentence with markup stripped, entities unescaped and
        whitespace collapsed, truncated to 200 characters plus "...". None if
        the body holds no text at all.
    """
    if not body.strip():
        return None

    match = _ERROR_PARAGRAPH_RE.search(body) or _HEADING_RE.search(body)
    raw = match.group(1) if match else body

    text = _TAG_RE.sub(" ", raw)
    text = html_lib.unescape(text)
    text = " ".join(text.split())

    if not text:
        return None
    if len(text) > _MAX_ERROR_LEN:
        return text[:_MAX_ERROR_LEN] + "..."
    return text


def probe(session: Session, base_url: str, path: str) -> ProbeResult:
    """Issue one introspection request, never raising.

    A failing probe must not mask the original error it exists to explain, so
    transport failures are returned as data.

    Args:
        session: python-jenkins' own session (see ``JenkinsClient.probe_session``).
        base_url: Server URL without a trailing slash.
        path: URL path starting with "/".

    Returns:
        ProbeResult describing the outcome.
    """
    url = f"{base_url}{path}"
    try:
        response = session.get(url, timeout=_PROBE_TIMEOUT)
    except RequestException as exc:
        return ProbeResult(status=None, url=url, error_text=str(exc))

    error_text = None if response.ok else extract_jenkins_error(response.text)
    return ProbeResult(status=response.status_code, url=url, error_text=error_text)


def _probe_outcome(result: ProbeResult) -> str:
    """Describe a probe that neither answered 200 nor denied access.

    Used to say what actually happened instead of reading a non-answer as
    evidence for a permission verdict.

    Args:
        result: The probe outcome to describe.

    Returns:
        A verb phrase, e.g. "did not complete (connection refused)".
    """
    if result.status is None:
        detail = f" ({result.error_text})" if result.error_text else ""
        return f"did not complete{detail}"
    detail = f' - "{result.error_text}"' if result.error_text else ""
    return f"returned HTTP {result.status}{detail}"


def diagnose_403(
    session: Session, base_url: str, original_error: str | None = None
) -> str:
    """Diagnose a 403 by probing the endpoints every REST call depends on.

    Probes ``/api/json`` and ``/crumbIssuer/api/json`` in order and reports the
    first one that rejects: a crumb-issuer rejection is invisible in the
    original exception, yet it is what actually fails when Overall/Read is
    missing.

    Only a 200 from *both* probes establishes that Overall/Read is granted;
    that is when the rejection was specific to the failing request (typically
    Job/Build on the executor job), and ``original_error`` - the sentence
    extracted from the failing response - is the only evidence naming the
    cause, so it is surfaced verbatim. Any other outcome (a server error, a
    probe that never completed) proves nothing either way and is reported as
    such rather than dressed up as a permission verdict.

    Args:
        session: python-jenkins' own session (see ``JenkinsClient.probe_session``).
        base_url: Server URL without a trailing slash.
        original_error: Error sentence already extracted from the body of the
            failure being diagnosed, if any.

    Returns:
        Complete operator-facing diagnosis including remedy and docs pointer.
    """
    outcomes: list[tuple[str, ProbeResult]] = []
    for path in ("/api/json", "/crumbIssuer/api/json"):
        result = probe(session, base_url, path)
        outcomes.append((path, result))
        detail = f' - "{result.error_text}"' if result.error_text else ""

        if result.status == 401:
            return (
                f"401 Unauthorized on {path}{detail}. Authentication failed - "
                f"check username and API token. {DOCS_POINTER}"
            )
        if result.status == 403:
            return (
                f"403 Forbidden on {path}{detail}. The API user is authenticated "
                "but not authorized; Jenkins requires Overall/Read for any REST "
                "call. Grant it in the global authorization matrix (it cannot be "
                f"granted per-job). {DOCS_POINTER}"
            )

    inconclusive = next(
        ((path, result) for path, result in outcomes if result.status != 200), None
    )
    if inconclusive is not None:
        path, result = inconclusive
        original_detail = f' - "{original_error}"' if original_error else ""
        return (
            f"403 Forbidden{original_detail}. Whether Overall/Read is missing "
            f"could not be determined: the diagnostic probe of {path} "
            f"{_probe_outcome(result)}. Check the server itself before changing "
            f"any permissions. {DOCS_POINTER}"
        )

    if original_error:
        return (
            f'403 Forbidden - "{original_error}". Overall/Read is granted (both '
            "/api/json and /crumbIssuer/api/json succeeded), so the missing "
            "permission is specific to the request that failed - typically "
            f"Job/Build on the executor job. {DOCS_POINTER}"
        )
    return (
        "403 Forbidden, but /api/json and /crumbIssuer/api/json both succeeded, "
        "and the response carried no error text. Overall/Read is granted; the "
        "missing permission is specific to the failing request - check Job/Build "
        f"on the executor job. {DOCS_POINTER}"
    )


def diagnose_404(session: Session, base_url: str, job_path: str) -> str:
    """Diagnose a 404 by finding the deepest readable ancestor of the job path.

    Naming that ancestor narrows the search to a single path segment. The
    wording stays deliberately non-committal: Jenkins hides unreadable jobs
    from their parent's listing, so a wrong name and a missing Job/Read are
    indistinguishable from outside. Each message claims only what was actually
    probed - a top-level job has no ancestor to probe, so nothing beyond the
    leaf's own 404 is asserted about it; an ancestor that was never reached
    (transport failure, server error) is reported as undetermined rather than
    counted as unreadable; and a segment is called unreadable only when its own
    probe returned 401/403/404, not merely because the folder above it answered.

    Args:
        session: python-jenkins' own session (see ``JenkinsClient.probe_session``).
        base_url: Server URL without a trailing slash.
        job_path: Job path that returned 404, e.g. "Windows-Agents/Executor".

    Returns:
        Complete operator-facing diagnosis including remedy and docs pointer.
    """
    parts = [part for part in job_path.split("/") if part]

    if len(parts) < 2:
        # A top-level job has no ancestor: there is nothing to probe and
        # therefore nothing to narrow down. Say only what the 404 established.
        return (
            f"404 on '{job_path}' - it is a top-level job, so there is no parent "
            "folder to narrow this down with. Either the name is wrong or the API "
            f"user lacks Job/Read on it. Check both. {DOCS_POINTER}"
        )

    # Skip the leaf - it already 404'd - and walk ancestors deepest-first, so
    # the probe of each segment is the one from the previous iteration (None on
    # the first, where the segment is the leaf and its own 404 is the premise).
    unreached: tuple[str, ProbeResult] | None = None
    child: ProbeResult | None = None
    for depth in range(len(parts) - 1, 0, -1):
        ancestor = "/".join(parts[:depth])
        result = probe(session, base_url, job_url_path(ancestor) + "/api/json")
        if result.status == 200:
            segment = parts[depth]
            if child is not None and child.status not in _DENIED_STATUSES:
                # The ancestor answered, but the segment below it never did -
                # calling it unreadable would send the operator to the
                # authorization matrix for a question no probe asked.
                return (
                    f"404 on '{job_path}' - the folder '{ancestor}' is readable, "
                    f"but whether '{segment}' under it is could not be "
                    f"determined: the probe of '{ancestor}/{segment}' "
                    f"{_probe_outcome(child)}. Check the server itself before "
                    f"changing any permissions. {DOCS_POINTER}"
                )
            return (
                f"404 on '{job_path}' - the folder '{ancestor}' is readable; "
                f"'{segment}' under it is not. Either the name is wrong or "
                f"the API user lacks Job/Read on it. Check both. {DOCS_POINTER}"
            )
        if unreached is None and result.status not in _DENIED_STATUSES:
            unreached = (ancestor, result)
        child = result

    if unreached is not None:
        ancestor, result = unreached
        return (
            f"404 on '{job_path}' - which part of that path is readable could "
            f"not be determined: the probe of '{ancestor}' "
            f"{_probe_outcome(result)}. Check the server itself before changing "
            f"any permissions. {DOCS_POINTER}"
        )

    return (
        f"404 on '{job_path}' - no folder in that path is readable either. Either "
        "the path is wrong or the API user lacks Job/Read (and possibly "
        f"Overall/Read). Check both. {DOCS_POINTER}"
    )


def diagnose_build_404(
    session: Session, base_url: str, job_path: str, build_number: int
) -> str:
    """Diagnose a 404 raised while fetching build info.

    ``get_build_info`` returns 404 both when the build record is gone (log
    rotation, a deleted build) and when the job itself is unreadable, and the
    two need opposite remedies. Probe the job before choosing: if it answers,
    Job/Read is granted and only the build is missing, so pointing the operator
    at the permission matrix would be the wrong turn. Otherwise the job path is
    the problem and the ancestor walk applies.

    Args:
        session: python-jenkins' own session (see ``JenkinsClient.probe_session``).
        base_url: Server URL without a trailing slash.
        job_path: Job the build belongs to, e.g. "Windows-Agents/Executor".
        build_number: Build that was requested.

    Returns:
        Complete operator-facing diagnosis.
    """
    result = probe(session, base_url, job_url_path(job_path) + "/api/json")
    if result.status == 200:
        return (
            f"404 - build #{build_number} of '{job_path}' was not found, but the "
            "job itself is readable, so this is the build record and not a "
            "permission problem (builds are discarded by log rotation)"
        )
    return diagnose_404(session, base_url, job_path)


def diagnose_artifact_404(
    session: Session,
    base_url: str,
    job_path: str,
    build_number: int,
    relative_path: str,
) -> str:
    """Diagnose a 404 raised while downloading a build artifact.

    An artifact 404 covers a wrong path, an artifact discarded by retention, a
    missing build and an unreadable job alike. Probe the build first: if it
    answers, Job/Read is granted and the build exists, which rules out a
    permission problem and leaves only the artifact itself. If the build is
    refused, the build diagnosis applies. Any other outcome establishes nothing
    and is reported as such.

    Args:
        session: python-jenkins' own session (see ``JenkinsClient.probe_session``).
        base_url: Server URL without a trailing slash.
        job_path: Job the build belongs to, e.g. "Windows-Agents/Executor".
        build_number: Build the artifact was requested from.
        relative_path: Artifact path relative to the build's artifact root.

    Returns:
        Complete operator-facing diagnosis.
    """
    result = probe(
        session, base_url, job_url_path(job_path) + f"/{build_number}/api/json"
    )
    if result.status == 200:
        return (
            f"404 - artifact '{relative_path}' of '{job_path}' #{build_number} was "
            "not found, but the build is readable: the path is wrong or the "
            "artifact was discarded by artifact retention (not a permission problem)"
        )
    if result.status in _DENIED_STATUSES:
        return diagnose_build_404(session, base_url, job_path, build_number)
    return (
        f"404 on artifact '{relative_path}' of '{job_path}' #{build_number} - "
        "whether the build is readable could not be determined: the probe of "
        f"build #{build_number} {_probe_outcome(result)}. Check the server itself "
        f"before changing any permissions. {DOCS_POINTER}"
    )


# The literal message python-jenkins builds in jenkins_request() for 401/403/500
# before it discards the response object: it captures the status and the reason
# but labels all three "Possibly authentication failed".
AUTH_FAIL_RE = re.compile(r"Possibly authentication failed \[(\d+)\](?::[ \t]*(.*))?")


def clean_jenkins_message(text: str) -> str:
    """Reduce a python-jenkins message to one accurate line plus any error sentence.

    Two things need removing. python-jenkins appends the whole response body -
    typically a ~60-line Jenkins HTML error page - to its own one-line message,
    and that message guesses "Possibly authentication failed" for every one of
    401, 403 and 500. The guess is wrong for all three: 403 is authorization
    and 500 is a server fault. Keep the status and the reason, drop the guess.

    Args:
        text: The exception message, i.e. str(JenkinsException).

    Returns:
        A single line - "<status> <reason>" for the messages python-jenkins
        builds from a response, the original first line otherwise - with the
        error sentence extracted from the body appended in quotes when there
        is one.
    """
    head, _sep, body = text.partition("\n")
    if match := AUTH_FAIL_RE.search(head):
        reason = (match.group(2) or "").strip()
        head = f"{match.group(1)} {reason}".strip()
    extracted = extract_jenkins_error(body) if body else None
    return f'{head} - "{extracted}"' if extracted else head


def http_error_hint(status_code: int) -> str:
    """Return a human-readable hint for known HTTP status codes.

    Args:
        status_code: HTTP status code from the response.

    Returns:
        Hint string with leading space and parens, or empty string if unknown.
    """
    hints = {409: " (job may be disabled, already queued, or running)"}
    return hints.get(status_code, "")
