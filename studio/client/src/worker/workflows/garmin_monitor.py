"""The scheduled Garmin API monitor workflow.

A schedule (daily) starts this workflow; its single activity opens a session
against the deployed `garmin-api-monitor-agent` and runs one monitor job.

The scheduled execution runs as the worker's service account, not as a user.
Following Mistral's reference example, the activity therefore authenticates
with a *user* API key from the workspace secret `SCHEDULED_AGENT_API_KEY`;
Sandbox Proxy then uses that user's GitHub connector for the agent's
GitHubBinding. The key's user must have the GitHub connector configured in
Mistral Studio.
"""

import os
from datetime import timedelta

from pydantic import BaseModel

import mistralai.workflows as workflows
from mistralai import agents

from worker.monitor_reports import AGENT_NAME
from worker.monitor_task import run_monitor_job

SCHEDULED_AGENT_API_KEY_ENV_VAR = "SCHEDULED_AGENT_API_KEY"


class MonitorInput(BaseModel):
    """Input of the workflow; empty for the scheduled run."""

    job: str = ""


@workflows.activity(
    start_to_close_timeout=timedelta(hours=3, minutes=10),
    retry_policy_max_attempts=3,
)
async def run_scheduled_monitor(job: str) -> str:
    """Open a session against the deployed agent and run one monitor job.

    A retry runs the same job: after a worker crash it continues the same
    session and turns (idempotency keys) instead of starting a second run;
    after an error, which ended the session, it fails at once.
    """
    api_key = os.environ.get(SCHEDULED_AGENT_API_KEY_ENV_VAR, "").strip()
    if not api_key:
        raise RuntimeError(
            f"Bind a user API key to {SCHEDULED_AGENT_API_KEY_ENV_VAR} (workspace secret). "
            "The user must have access to the configured GitHub connector."
        )
    deployed_agent = agents.Agent.load_from(agent_name=AGENT_NAME, api_key=api_key)
    return await run_monitor_job(deployed_agent, job)


@workflows.workflow.define(name="garmin-monitor-daily", execution_timeout=timedelta(hours=4))
class GarminMonitorWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, input: MonitorInput) -> str:
        job = input.job or f"garmin-monitor-{workflows.workflow.now().date().isoformat()}"
        return await run_scheduled_monitor(job)
