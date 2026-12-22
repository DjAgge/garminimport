"""Deterministic merge gate for the monitor agent's pull requests.

The agent's instructions allow merging only through this script. It fails
closed: any unexpected answer from the GitHub API means "do not merge".

Usage (inside the agent sandbox, where the GitHubBinding injects the token
into api.github.com traffic):

    python3 scripts/merge_guard.py <pr-number>            # print the verdict
    python3 scripts/merge_guard.py <pr-number> --merge    # merge if allowed

The decision itself is the pure function `decide()`, unit-tested in
`tests/test_merge_guard.py` without any network access.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

REPOSITORY = "DjAgge/garminimport"
API_BASE = f"https://api.github.com/repos/{REPOSITORY}"

# The only files an auto-merge may touch (approved merge boundary).
ALLOWED_FILES = frozenset({"tools/docs_baseline.json", "CHANGELOG.md"})

# Check conclusions that count as green. Anything else (failure, pending,
# missing checks) refuses the merge.
GREEN_CONCLUSIONS = frozenset({"success", "neutral", "skipped"})


def decide(files: list[str], checks: list[str], draft: bool, mergeable: bool) -> tuple[bool, str]:
    """Return (allowed, reason) for a pull request with the given facts.

    files: changed file paths; checks: one conclusion per CI check run
    ("success", "failure", "pending", ...); draft/mergeable: PR state.
    """
    if draft:
        return False, "pull request is a draft"
    if not mergeable:
        return False, "pull request is not mergeable"
    if not files:
        return False, "no changed files reported"
    outside = sorted(set(files) - ALLOWED_FILES)
    if outside:
        return False, f"changes files outside the auto-merge boundary: {', '.join(outside)}"
    if not checks:
        return False, "no CI checks reported yet"
    not_green = [c for c in checks if c not in GREEN_CONCLUSIONS]
    if not_green:
        return False, f"CI checks not green: {', '.join(sorted(set(not_green)))}"
    return True, "within the auto-merge boundary and all checks green"


def _api(path: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    """Call the GitHub API; the sandbox proxy injects the auth token.

    Returns (status, parsed body). Raises on network errors so the caller
    fails closed.
    """
    request = urllib.request.Request(
        API_BASE + path,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "garmin-monitor-merge-guard",
        },
        data=json.dumps(payload).encode() if payload is not None else None,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        body = error.read() or b"{}"
        try:
            return error.code, json.loads(body)
        except json.JSONDecodeError:
            return error.code, {"message": body.decode(errors="replace")[:200]}


def main(argv: list[str]) -> int:
    if len(argv) < 2 or not argv[1].isdigit():
        print(__doc__)
        return 2
    number = argv[1]
    merge = "--merge" in argv[2:]

    status, pr = _api(f"/pulls/{number}")
    if status != 200:
        print(f"DENY: cannot read PR #{number} (HTTP {status}): {pr.get('message', '')}")
        return 1
    status, files = _api(f"/pulls/{number}/files?per_page=100")
    if status != 200:
        print(f"DENY: cannot list PR files (HTTP {status})")
        return 1
    status, checks = _api(f"/commits/{pr['head']['sha']}/check-runs?per_page=100")
    if status != 200:
        print(f"DENY: cannot read check runs (HTTP {status})")
        return 1

    changed = [f["filename"] for f in files] if isinstance(files, list) else [f["filename"] for f in files.get("files", [])]
    conclusions = [(run.get("conclusion") or run.get("status") or "pending") for run in checks.get("check_runs", [])]
    allowed, reason = decide(
        files=changed,
        checks=conclusions,
        draft=bool(pr.get("draft")),
        mergeable=bool(pr.get("mergeable")),
    )
    print(f"PR #{number}: {pr.get('title', '')}")
    print(f"  files: {changed}")
    print(f"  checks: {conclusions}")
    print(f"  verdict: {'ALLOW' if allowed else 'DENY'} ({reason})")
    if not allowed:
        return 1
    if not merge:
        return 0

    status, result = _api(f"/pulls/{number}/merge", method="PUT", payload={"merge_method": "squash"})
    if status == 200 and result.get("merged"):
        print(f"MERGED: {result.get('message', '')} (sha {result.get('sha', '')})")
        return 0
    print(f"DENY: merge refused (HTTP {status}): {result.get('message', '')}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
