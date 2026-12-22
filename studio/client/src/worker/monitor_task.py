"""The monitor job: session loop against the deployed agent.

Adapted from Mistral's "private repository cleanup agent" example
(https://docs.mistral.ai/studio/agents/examples/private-repository-cleanup-agent):
one scheduled run is one job, the session start and every turn carry an
idempotency key derived from the job id, so a retry after a worker crash
continues the same session instead of starting a second monitor run.
"""

from __future__ import annotations

from mistralai import agents

from worker.monitor_reports import (
    CONTINUE_PROMPT,
    MAX_TURNS,
    TURN_TIMEOUT_SECONDS,
    build_prompt,
    extract_action_urls,
    is_no_change,
)

__all__ = ["run_monitor_job"]


async def run_monitor_job(agent: agents.Agent, job: str, today: str | None = None) -> str:
    """Run one monitor job in a fresh session and return the agent's final report.

    Raises RuntimeError when the run cannot produce a result (timeout, the
    agent waits for a person, a failed turn, or too many turns without a
    report). The session is always ended, which also stops a running turn.
    """
    session = await agent.start_session(idempotency_key=job)
    try:
        prompt = build_prompt(today)
        replies: list[str] = []
        for step in range(MAX_TURNS):
            result = await session.run(
                prompt,
                idempotency_key=f"{job}:{step}",
                timeout=TURN_TIMEOUT_SECONDS,
            )
            if isinstance(result, agents.Completed):
                reply = result.text or ""
                replies.append(reply)
                if is_no_change(reply) or extract_action_urls(reply):
                    return reply
                prompt = CONTINUE_PROMPT
            elif isinstance(result, agents.Running):
                raise RuntimeError(f"A turn ran for more than {TURN_TIMEOUT_SECONDS // 60} minutes.")
            elif isinstance(result, agents.Blocked):
                raise RuntimeError("The agent waits for a person; the monitor must run unattended.")
            elif isinstance(result, agents.Failed):
                message = getattr(result.error, "message", str(result.error))
                raise RuntimeError(f"The agent turn failed: {message}")
            else:
                raise RuntimeError(f"The agent turn did not complete: {result!r}")
        raise RuntimeError(f"The agent used {MAX_TURNS} turns without a report. Its replies were:\n" + "\n".join(replies))
    finally:
        await session.cancel()
