"""Run one monitor job manually against the deployed agent (local testing).

Usage:
    export MISTRAL_API_KEY=...          # your user key, with the GitHub connector configured
    uv run python run_monitor.py [--job my-test-job]

For the scheduled run the workflow uses the workspace secret
SCHEDULED_AGENT_API_KEY instead; see workflows/garmin_monitor.py.
"""

import argparse
import asyncio
import os

from mistralai import agents

from worker.monitor_reports import AGENT_NAME
from worker.monitor_task import run_monitor_job


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", default=f"manual-{os.getpid()}", help="idempotency key of this run")
    args = parser.parse_args()

    api_key = os.environ.get("MISTRAL_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Set MISTRAL_API_KEY (a user key whose user has the GitHub connector).")
    agent = agents.Agent.load_from(agent_name=AGENT_NAME, api_key=api_key)
    report = await run_monitor_job(agent, args.job)
    print(report)


if __name__ == "__main__":
    asyncio.run(main())
