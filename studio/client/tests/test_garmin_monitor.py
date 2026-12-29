"""Regression tests for scheduled workflow input handling."""

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest.importorskip("mistralai.agents")
pytest.importorskip("mistralai.workflows")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import mistralai.workflows as workflows  # noqa: E402
from worker.workflows import garmin_monitor  # noqa: E402


def test_empty_job_uses_deterministic_workflow_time(monkeypatch):
    class ForbiddenDate:
        @classmethod
        def today(cls):
            raise AssertionError("date.today() is not allowed in workflow code")

    monkeypatch.setattr(garmin_monitor, "date", ForbiddenDate, raising=False)
    monkeypatch.setattr(
        workflows.workflow,
        "now",
        lambda: datetime(2026, 12, 30, 6, tzinfo=timezone.utc),
    )

    async def fake_run_scheduled_monitor(job):
        assert job == "garmin-monitor-2026-12-30"
        return job

    monkeypatch.setattr(garmin_monitor, "run_scheduled_monitor", fake_run_scheduled_monitor)

    run = garmin_monitor.GarminMonitorWorkflow.run.__wrapped__
    result = asyncio.run(run(garmin_monitor.GarminMonitorWorkflow(), garmin_monitor.MonitorInput()))

    assert result == "garmin-monitor-2026-12-30"
