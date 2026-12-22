"""Offline unit tests for the merge boundary in scripts/merge_guard.py."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from merge_guard import ALLOWED_FILES, decide  # noqa: E402


def test_allows_baseline_and_changelog_with_green_checks():
    allowed, reason = decide(
        files=["tools/docs_baseline.json", "CHANGELOG.md"],
        checks=["success", "success", "neutral"],
        draft=False,
        mergeable=True,
    )
    assert allowed, reason


def test_allows_baseline_only():
    allowed, _ = decide(files=["tools/docs_baseline.json"], checks=["success"], draft=False, mergeable=True)
    assert allowed


def test_denies_code_changes():
    allowed, reason = decide(
        files=["tools/docs_baseline.json", "gcexport.py"],
        checks=["success"],
        draft=False,
        mergeable=True,
    )
    assert not allowed
    assert "gcexport.py" in reason


def test_denies_workflow_and_dependency_changes():
    for path in (".github/workflows/api-monitor.yml", "requirements.txt", "studio/agent/main.py"):
        allowed, _ = decide(files=[path], checks=["success"], draft=False, mergeable=True)
        assert not allowed, path


def test_denies_failing_or_pending_checks():
    for conclusion in ("failure", "pending", "cancelled", "timed_out", "action_required"):
        allowed, _ = decide(files=["CHANGELOG.md"], checks=[conclusion], draft=False, mergeable=True)
        assert not allowed, conclusion


def test_denies_without_checks():
    allowed, _ = decide(files=["CHANGELOG.md"], checks=[], draft=False, mergeable=True)
    assert not allowed


def test_denies_draft_and_unmergeable():
    assert not decide(files=["CHANGELOG.md"], checks=["success"], draft=True, mergeable=True)[0]
    assert not decide(files=["CHANGELOG.md"], checks=["success"], draft=False, mergeable=False)[0]


def test_denies_empty_file_list():
    assert not decide(files=[], checks=["success"], draft=False, mergeable=True)[0]


def test_allowed_files_match_the_documented_boundary():
    assert ALLOWED_FILES == frozenset({"tools/docs_baseline.json", "CHANGELOG.md"})


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
