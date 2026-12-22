"""Offline unit tests for the monitor task's prompt and report classification.

Imports the pure helper module directly from src/, so the repository's root
pytest suite (without the client's dependencies installed) can run it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from worker.monitor_reports import build_prompt, extract_action_urls, is_no_change  # noqa: E402


def test_prompt_names_repository_probe_sets_and_date():
    prompt = build_prompt("2026-12-23")
    assert "DjAgge/garminimport" in prompt
    assert "public,docs" in prompt
    assert "2026-12-23" in prompt


def test_is_no_change():
    assert is_no_change("NO CHANGE: all 10 probes OK")
    assert not is_no_change("Opened https://github.com/DjAgge/garminimport/pull/31")


def test_extract_action_urls_deduplicates_and_ignores_other_repos():
    text = (
        "See https://github.com/DjAgge/garminimport/pull/31 and "
        "https://github.com/DjAgge/garminimport/issues/27 and again "
        "https://github.com/DjAgge/garminimport/pull/31 plus "
        "https://github.com/other/repo/pull/1"
    )
    assert extract_action_urls(text) == [
        "https://github.com/DjAgge/garminimport/pull/31",
        "https://github.com/DjAgge/garminimport/issues/27",
    ]


def test_extract_action_urls_empty():
    assert extract_action_urls("NO CHANGE") == []
